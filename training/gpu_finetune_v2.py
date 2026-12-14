"""Fine-tune pinned code encoders on a grouped development index using CUDA."""

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import random
from time import perf_counter

import numpy as np
import torch
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, WeightedRandomSampler

from isvd.source import isolated_source, validate
from training.acquire_v2 import digest as path_digest
from training.checkpoint_store import MANIFEST, mirror, seal, verify
from training.data import ROOT, write_json
from training.research_v2_data import PROTOCOL, raw_rows
from training.research_v3_data import PROTOCOL as V3_PROTOCOL
from training.research_v3_objectives import (calculate, calibration_metrics, fit_calibration, objective,
                                             operating_point, prevalence_scenarios)

MODELS = {
    "unixcoder": ("microsoft/unixcoder-base-nine", "5f0dc256eb0904af496d427451da5d7f90261676",
                  "e28385bb916434983692dfdd57f5c78c64f92d4a26614965d1e9d150b4a37145"),
    "codebert": ("microsoft/codebert-base", "3b0952feddeffad0063f274080e3c23d75e7eb39",
                 "28b61fd8fa069f6bc966f4cb9572a4026ab2a784fca8fb224020d91b744e32d6"),
}


@dataclass(frozen=True)
class Windows:
    parts: tuple[tuple[int, ...], ...]
    original: int
    covered: int


def windows(tokens, *, context, prefix, suffix, mode, maximum):
    room = context - len(prefix) - len(suffix)
    if room < 2 or maximum < 1 or mode not in ("prefix", "chunks"):
        raise ValueError("Invalid window geometry.")
    last = max(0, len(tokens) - room)
    if mode == "prefix" or not last or maximum == 1:
        starts = [0]
    else:
        stride = max(1, 3 * room // 4)
        count = math.ceil(last / stride) + 1
        if count > maximum:
            starts = [i * last // (maximum - 1) for i in range(maximum)]
        else:
            starts = sorted({min(i * stride, last) for i in range(count)})
    covered = 0
    end = 0
    parts = []
    for start in starts:
        stop = min(start + room, len(tokens))
        covered += max(0, stop - max(start, end))
        end = stop
        parts.append(tuple(prefix) + tuple(tokens[start:stop]) + tuple(suffix))
    return Windows(tuple(parts), len(tokens), covered)


def load_development(directory, path, train_limit, validation_limit, seed, *, train_cohort="train"):
    manifest = json.loads(path.read_bytes())
    mode = manifest.get("protocol")
    if mode not in (PROTOCOL, V3_PROTOCOL) or manifest.get("dataset") != "diversevul":
        raise ValueError("Supply the frozen development-only DiverseVul index.")
    if mode == PROTOCOL and train_cohort != "train":
        raise ValueError("The training control cohort requires the V3 index.")
    partitions = {}
    wanted = {}
    splits = {"train": train_limit, "validation": validation_limit}
    if mode == V3_PROTOCOL:
        splits["calibration"] = 0
    for split, limit in splits.items():
        source = train_cohort if split == "train" else split
        entries = sorted(manifest[source], key=lambda row: sha256(f"{seed}:{row[0]}:{row[1]}".encode()).digest())
        partitions[split] = []
        for shard, offset, label in entries[:limit or None]:
            key = (shard, offset)
            if key in wanted or label not in (0, 1):
                raise ValueError("Duplicate or invalid development locator.")
            wanted[key] = (split, label)
    for shard, offset, row in raw_rows(directory, "diversevul"):
        desired = wanted.pop((shard, offset), None)
        if desired is None:
            continue
        split, label = desired
        if row["target"] != label:
            raise ValueError("Public input label differs from the frozen manifest.")
        partitions[split].append((validate(row["func"].encode()).text, label))
    if wanted or any({label for _, label in fold} != {0, 1} for fold in partitions.values()):
        raise ValueError("Missing data or class support in a development partition.")
    return partitions


def encode_fold(rows, tokenizer, args):
    prefix = [tokenizer.bos_token_id]
    suffix = [tokenizer.eos_token_id]
    if args.encoder == "unixcoder":
        selector = tokenizer.convert_tokens_to_ids("<encoder-only>")
        if selector == tokenizer.unk_token_id:
            raise ValueError("UniXcoder encoder-only token is unavailable.")
        prefix += [selector, tokenizer.eos_token_id]
    encoded = []
    counter = defaultdict(Counter)
    for start in range(0, len(rows), 128):
        sample = rows[start:start + 128]
        tokenized = tokenizer([isolated_source(text) for text, _ in sample], add_special_tokens=False,
                              verbose=False)["input_ids"]
        for ids, (_, label) in zip(tokenized, sample, strict=True):
            packed = windows(ids, context=args.context, prefix=prefix, suffix=suffix,
                             mode=args.window_policy, maximum=args.max_windows)
            encoded.append((packed.parts, label))
            tally = counter[str(label)]
            tally["functions"] += 1
            tally["tokens"] += packed.original
            tally["covered_tokens"] += packed.covered
            tally["incomplete_functions"] += packed.covered < packed.original
            tally["windows"] += len(packed.parts)
    return encoded, {key: dict(value) for key, value in counter.items()}


def collate(rows, pad_id):
    parts = [part for windows_, _ in rows for part in windows_]
    width = math.ceil(max(map(len, parts)) / 8) * 8
    padded = torch.full((len(parts), width), pad_id, dtype=torch.long)
    mask = torch.zeros_like(padded)
    for index, part in enumerate(parts):
        padded[index, :len(part)] = torch.tensor(part)
        mask[index, :len(part)] = 1
    return padded, mask, [len(parts_) for parts_, _ in rows], torch.tensor([label for _, label in rows])


def pool_logits(logits, lengths, mode="mean"):
    parts = logits.float().split(lengths)
    if mode == "mean":
        return torch.stack([item.mean(dim=0) for item in parts])
    if mode == "max-margin":
        margins = torch.stack([(item[:, 1] - item[:, 0]).max() for item in parts])
        return torch.stack((-margins / 2, margins / 2), dim=1)
    raise ValueError("Unknown window pooling.")


def measures(targets, scores, threshold):
    predicted = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(targets, predicted, labels=[0, 1]).ravel()
    return {"count": len(targets), "positive": int(tp + fn), "negative": int(tn + fp),
            "accuracy": float((tn + tp) / len(targets)),
            "precision": float(tp / max(tp + fp, 1)), "recall": float(tp / (tp + fn)),
            "f1": float(f1_score(targets, predicted, zero_division=0)), "fpr": float(fp / (tn + fp)),
            "fnr": float(fn / (tp + fn)), "roc_auc": float(roc_auc_score(targets, scores)),
            "average_precision": float(average_precision_score(targets, scores)),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def select_threshold(targets, scores):
    # The sentinel just above 1 permits an all-negative operating point even at float saturation.
    thresholds = [step / 100 for step in range(1, 101)] + [float(np.nextafter(1., np.inf))]
    best = (-1., 0., 0.)
    for threshold in thresholds:
        flagged = scores >= threshold
        fp = int(flagged[targets == 0].sum())
        fpr = fp / int((targets == 0).sum())
        if fpr <= .25:
            key = (float(f1_score(targets, flagged, zero_division=0)), -fpr, threshold)
            best = max(best, key)
    return best[2]


def infer(net, loader, dtype, device="cuda", *, pooling="mean"):
    truth, score = [], []
    net.eval()
    with torch.inference_mode():
        for ids, mask, sizes, labels in loader:
            with torch.autocast("cuda", dtype=dtype) if device == "cuda" else nullcontext():
                logits = net(input_ids=ids.to(device), attention_mask=mask.to(device)).logits
            truth.extend(labels.tolist())
            score.extend(pool_logits(logits, sizes, pooling).softmax(-1)[:, 1].tolist())
    return np.asarray(truth), np.asarray(score, dtype=np.float64)


def pretrained_encoder(encoder, fine_tune, checkpoint=None, *, inference=False, lora_rank=8, lora_layers="qv"):
    from huggingface_hub import hf_hub_download
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model
    from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer

    model_id, revision, expected = MODELS[encoder]
    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision, trust_remote_code=False)
    if checkpoint and fine_tune == "full":
        network = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True,
                                                                    use_safetensors=True)
        return network, tokenizer
    weights = hf_hub_download(model_id, "pytorch_model.bin", revision=revision)
    with open(weights, "rb") as reader:
        if file_digest(reader, "sha256").hexdigest() != expected:
            raise ValueError("The model weight digest differs from the pinned checkpoint.")
    config = AutoConfig.from_pretrained(model_id, revision=revision, num_labels=2, trust_remote_code=False)
    config.is_decoder = False
    network = AutoModelForSequenceClassification.from_pretrained(model_id, revision=revision, config=config,
                                                                 use_safetensors=False, trust_remote_code=False)
    if checkpoint:
        network = PeftModel.from_pretrained(network, checkpoint, is_trainable=not inference)
    elif fine_tune == "lora":
        targets = (["query", "value"] if lora_layers == "qv" else
                   r"roberta\.encoder\.layer\.\d+\.(attention\.(self\.(query|key|value)|output\.dense)|intermediate\.dense|output\.dense)")
        network = get_peft_model(network, LoraConfig(task_type=TaskType.SEQ_CLS, r=lora_rank, lora_alpha=2 * lora_rank,
                                                     target_modules=targets, lora_dropout=.05))
    return network, tokenizer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--encoder", choices=tuple(MODELS), default="unixcoder")
    parser.add_argument("--fine-tune", choices=("lora", "full"), default="lora")
    parser.add_argument("--context", choices=(256, 512), type=int, default=256)
    parser.add_argument("--window-policy", choices=("prefix", "chunks"), default="chunks")
    parser.add_argument("--max-windows", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--accumulation", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--patience", type=int, default=2)
    parser.add_argument("--train-limit", type=int, default=0)
    parser.add_argument("--validation-limit", type=int, default=0)
    parser.add_argument("--train-cohort", choices=("train", "baseline_train"), default="train")
    parser.add_argument("--objective", choices=("legacy-weighted", "ce", "weighted", "focal"), default="legacy-weighted")
    parser.add_argument("--sampling", choices=("natural", "balanced"), default="natural")
    parser.add_argument("--pooling", choices=("mean", "max-margin"), default="mean")
    parser.add_argument("--lora-rank", type=int, choices=(4, 8, 16, 32), default=8)
    parser.add_argument("--lora-layers", choices=("qv", "attention-mlp"), default="qv")
    parser.add_argument("--checkpoint-store", type=Path)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--warm-start", type=Path, help="Use a verified synthetic LoRA epoch with a fresh optimizer.")
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.patience, args.accumulation, args.max_windows) < 1:
        parser.error("Epoch, batch, patience, accumulation and window counts must be positive.")
    if min(args.train_limit, args.validation_limit) < 0 or not math.isfinite(args.lr) or args.lr <= 0:
        parser.error("Limits must be nonnegative and learning rate must be positive.")
    if args.warm_start and (args.resume or args.fine_tune != "lora" or args.lora_rank != 8 or args.lora_layers != "qv"):
        parser.error("Synthetic warm starts use the existing rank-8 query/value adapter and a fresh optimizer.")
    if not torch.cuda.is_available():
        raise SystemExit("A CUDA GPU is required for this training run.")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.resume is None and (args.output / "training.json").exists():
        raise ValueError("Use a new output directory or resume its trusted checkpoint.")
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    started = perf_counter()
    _, revision, expected = MODELS[args.encoder]
    if args.resume and (args.resume / MANIFEST).is_file():
        verify(args.resume)
    seed_checkpoint = args.resume or args.warm_start
    warm_hash = None
    if args.warm_start:
        verify(args.warm_start)
        synthetic = torch.load(args.warm_start / "training-state.pt", weights_only=True, map_location="cpu")["experiment"]
        if (synthetic.get("partition") != "synthetic_only" or synthetic.get("encoder") != args.encoder
                or synthetic.get("screened_real_development_sha256") != path_digest(args.index)):
            raise ValueError("Use a synthetic adapter screened against this real development index.")
        warm_hash = path_digest(args.warm_start / "model" / "adapter_model.safetensors")
    net, tokenizer = pretrained_encoder(args.encoder, args.fine_tune, seed_checkpoint / "model" if seed_checkpoint else None,
                                        lora_rank=args.lora_rank, lora_layers=args.lora_layers)
    net.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    net.cuda()
    params = [parameter for parameter in net.parameters() if parameter.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=args.lr)
    dtype = torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 and torch.cuda.is_bf16_supported() else torch.float16
    scaler = torch.amp.GradScaler("cuda", enabled=dtype == torch.float16)
    excluded = {"directory", "index", "output", "resume", "epochs", "checkpoint_store", "warm_start"}
    experiment = {key: value for key, value in vars(args).items() if key not in excluded}
    experiment.update({"development_index_sha256": sha256(args.index.read_bytes()).hexdigest(),
                       "model_revision": revision, "base_weights_sha256": expected})
    if warm_hash is not None:
        experiment["synthetic_warm_start_sha256"] = warm_hash
    history, first_epoch, best, stale = [], 1, (-1., -1.), 0
    if args.resume:
        state = torch.load(args.resume / "training-state.pt", weights_only=True, map_location="cpu")
        settings = {key: parser.get_default(key) for key in ("train_cohort", "objective", "sampling", "pooling", "lora_rank", "lora_layers")}
        if "synthetic_warm_start_sha256" in state["experiment"]:
            experiment["synthetic_warm_start_sha256"] = state["experiment"]["synthetic_warm_start_sha256"]
        if {**settings, **state["experiment"]} != experiment:
            raise ValueError("Resume requires identical model, input manifest and settings.")
        optimizer.load_state_dict(state["optimizer"])
        scaler.load_state_dict(state["scaler"])
        torch.set_rng_state(state["cpu_rng"])
        torch.cuda.set_rng_state(state["cuda_rng"])
        history, first_epoch, best, stale = state["history"], state["epoch"] + 1, tuple(state["best"]), state["stale"]

    rows = load_development(args.directory, args.index, args.train_limit, args.validation_limit, args.seed,
                            train_cohort=args.train_cohort)
    train, train_coverage = encode_fold(rows["train"], tokenizer, args)
    valid, valid_coverage = encode_fold(rows["validation"], tokenizer, args)
    coverage = {"train": train_coverage, "validation": valid_coverage}
    calibration = None
    if "calibration" in rows:
        calibration, coverage["calibration"] = encode_fold(rows["calibration"], tokenizer, args)
    print(json.dumps({"gpu": torch.cuda.get_device_name(), "precision": str(dtype), "train": len(train),
                      "validation": len(valid), "coverage": coverage}), flush=True)

    def batch(values):
        return collate(values, tokenizer.pad_token_id)

    valid_loader = DataLoader(valid, batch_size=args.batch_size, collate_fn=batch)
    cal_loader = DataLoader(calibration, batch_size=args.batch_size, collate_fn=batch) if calibration else None
    n_positive = sum(label for _, label in train)
    loss_fn = objective(args.objective, n_positive, len(train), "cuda")
    class_counts = [len(train) - n_positive, n_positive]
    for epoch in range(first_epoch, args.epochs + 1):
        if stale >= args.patience:
            break
        generator = torch.Generator().manual_seed(args.seed + epoch)
        sampler = None
        if args.sampling == "balanced":
            sampler = WeightedRandomSampler([1 / class_counts[label] for _, label in train], len(train), generator=generator)
        loader = DataLoader(train, batch_size=args.batch_size, shuffle=sampler is None, sampler=sampler,
                            collate_fn=batch, generator=generator)
        net.train()
        optimizer.zero_grad(set_to_none=True)
        updates, total_loss, update_loss = 0, 0., 0.
        for step, (ids, mask, sizes, labels) in enumerate(loader, 1):
            with torch.autocast("cuda", dtype=dtype):
                logits = net(input_ids=ids.cuda(), attention_mask=mask.cuda()).logits
                loss = loss_fn(pool_logits(logits, sizes, args.pooling), labels.cuda())
            tail = len(loader) % args.accumulation
            accumulation = tail if tail and step > len(loader) - tail else args.accumulation
            scaler.scale(loss / accumulation).backward()
            update_loss += loss.detach().item()
            if step % args.accumulation == 0 or step == len(loader):
                scaler.unscale_(optimizer)
                nn.utils.clip_grad_norm_(params, 1.)
                previous_scale = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                updates += scaler.get_scale() >= previous_scale
                optimizer.zero_grad(set_to_none=True)
                total_loss += update_loss
                update_loss = 0.
                if updates and updates % 50 == 0:
                    print(f"Epoch {epoch}, CUDA updates: {updates}", flush=True)
        if updates == 0:
            raise RuntimeError("No finite GPU optimizer update was recorded.")
        targets, scores = infer(net, valid_loader, dtype, pooling=args.pooling)
        calibration_stats = {}
        if cal_loader is not None:
            cal_truth, cal_scores = infer(net, cal_loader, dtype, pooling=args.pooling)
            scaling = fit_calibration(cal_truth, cal_scores)
            cal_probabilities = calculate(cal_scores, scaling)
            threshold = operating_point(cal_truth, cal_probabilities)
            probabilities = calculate(scores, scaling)
            stats = measures(targets, probabilities, threshold)
            key = (stats["fpr"] <= .25, stats["f1"], -stats["fpr"])
            calibration_stats = {"calibration_transform": scaling, "calibration": measures(cal_truth, cal_probabilities, threshold),
                                 "validation_calibration": calibration_metrics(targets, scores, probabilities),
                                 "prevalence_scenarios": prevalence_scenarios(stats["recall"], stats["fpr"])}
        else:
            threshold = select_threshold(targets, scores)
            stats = measures(targets, scores, threshold)
            key = (stats["f1"], -stats["fpr"])
        improved = key > best
        if improved:
            best, stale = key, 0
        else:
            stale += 1
        checkpoint = args.output / f"epoch-{epoch:03d}"
        staging = checkpoint.with_suffix(".pending")
        checkpoint_row = {"epoch": epoch, "validation": stats, "threshold": threshold, "updates": updates,
                          "mean_batch_loss": total_loss / len(loader), "best": improved, "checkpoint": checkpoint.name,
                          **calibration_stats}
        history.append(checkpoint_row)
        net.save_pretrained(staging / "model", safe_serialization=True)
        torch.save({"optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(), "epoch": epoch,
                    "history": history, "best": best, "stale": stale, "experiment": experiment,
                    "cpu_rng": torch.get_rng_state(), "cuda_rng": torch.cuda.get_rng_state()}, staging / "training-state.pt")
        seal(staging)
        staging.replace(checkpoint)
        metadata = {"experiment": experiment, "gpu": torch.cuda.get_device_name(), "precision": str(dtype),
                    "trainable_parameters": sum(parameter.numel() for parameter in params),
                    "gpu_peak_allocated_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
                    "coverage": coverage, "epochs": history,
                    "best_checkpoint": next(row["checkpoint"] for row in reversed(history) if row["best"]),
                    "elapsed_seconds_this_invocation": round(perf_counter() - started, 1)}
        write_json(args.output / "training.json", metadata)
        if args.checkpoint_store:
            mirror(checkpoint, args.checkpoint_store / checkpoint.name)
            write_json(args.checkpoint_store / "training.json", metadata)
        print(json.dumps(checkpoint_row), flush=True)


if __name__ == "__main__":
    main()
