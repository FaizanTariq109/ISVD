"""Fine-tune a research adapter on audited pair labels using CUDA."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from safetensors.torch import save_file
import torch
from torch import nn
import torch.nn.functional as F
from torch.utils.data import DataLoader

from isvd.source import _COMMENTS_AND_LITERALS, function_nodes, parse
from training.acquire_v2 import digest
from training.checkpoint_store import mirror, seal
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import MODELS, collate, encode_fold, measures, pool_logits, pretrained_encoder
from training.juliet_pairs import load_split
from training.research_v2_data import normalized_hash, raw_rows
from training.research_v3_data import CloneIndex, PROTOCOL
from training.research_v3_objectives import calculate, fit_calibration, operating_point
from training.research_v4_pairs import load_review_splits


def contrastive_loss(hidden, labels):
    normalized = F.normalize(hidden.float(), dim=1)
    similarity = normalized @ normalized.T / .15
    diagonal = torch.eye(len(labels), dtype=torch.bool, device=labels.device)
    same = (labels[:, None] == labels[None, :]) & ~diagonal
    log_probs = similarity - torch.logsumexp(similarity.masked_fill(diagonal, -torch.inf), dim=1, keepdim=True)
    return -(log_probs * same).sum() / same.sum().clamp(min=1)


def paired_loss(logits, mode, categories=None, labels=None, hidden=None):
    labels_binary = torch.arange(len(logits), device=logits.device) % 2 == 0
    loss = F.cross_entropy(logits, labels_binary.long())
    if mode in ("pairwise", "pairwise-cwe"):
        margin = logits[:, 1] - logits[:, 0]
        loss = loss + .3 * F.softplus(margin[1::2] - margin[::2]).mean()
    if mode == "pairwise-cwe":
        loss = loss + .2 * F.cross_entropy(categories, labels, reduction="sum") / (labels != -100).sum().clamp(min=1)
    if mode == "contrastive":
        loss = loss + .1 * contrastive_loss(hidden, labels_binary)
    return loss


def paired_metrics(scores, categories, threshold=.5):
    flagged_before = scores[::2] >= threshold
    flagged_after = scores[1::2] >= threshold
    order = scores[::2] > scores[1::2]
    both = flagged_before & ~flagged_after
    counts = {"pairs": len(order), "correct_order": int(order.sum()), "both_correct": int(both.sum()),
              "tied": int((scores[::2] == scores[1::2]).sum()),
              "median_margin": float(np.median(scores[::2] - scores[1::2]))}
    cwes = Counter(categories)
    return {**counts, "ordered_fraction": float(order.mean()), "both_correct_fraction": float(both.mean()),
            "per_cwe": {str(cwe): {"support": size, "ordered": int(order[np.asarray(categories) == cwe].sum()),
                                   "both_correct": int(both[np.asarray(categories) == cwe].sum())} for cwe, size in cwes.items()}}


def pairs_to_examples(rows, tokenizer, args):
    def view(text):
        if args.view == "function":
            return text
        fn, = function_nodes(parse(text).root_node)
        body = fn.child_by_field_name("body").text.decode()
        return _COMMENTS_AND_LITERALS.sub(lambda m: " " if m[0].startswith(("//", "/*")) else m[0], body)

    labelled = [(view(value), label) for row in rows for value, label in ((row.before, 1), (row.comparison, 0))]
    encoded, coverage = encode_fold(labelled, tokenizer, args)
    return [(encoded[2 * i], encoded[2 * i + 1], row.cwe) for i, row in enumerate(rows)], coverage


def exclude_real_evaluation(train, directory, index):
    manifest = json.loads(index.read_bytes())
    if manifest.get("protocol") != PROTOCOL or manifest.get("dataset") != "diversevul":
        raise ValueError("Supply the V3 development index for a synthetic-to-real warm start.")
    wanted = {(shard, offset) for split in ("calibration", "validation") for shard, offset, _ in manifest[split]}
    reference = []
    for shard, offset, row in raw_rows(directory, "diversevul"):
        if (shard, offset) in wanted:
            wanted.remove((shard, offset))
            reference.append(row["func"])
    if wanted:
        raise ValueError("The real evaluation reference rows are missing.")
    exact = {normalized_hash(code) for code in reference}
    near = CloneIndex(reference)
    return [row for row in train if not any(normalized_hash(code) in exact or near.contains(code)
                                          for code in (row.before, row.comparison))]


def forward(model, auxiliary, batch, lookup, mode, dtype):
    ids, mask, parts, _, cwes = batch
    with torch.autocast("cuda", dtype=dtype):
        hidden_needed = auxiliary is not None or (mode == "contrastive" and model.training)
        output = model(input_ids=ids.cuda(), attention_mask=mask.cuda(), output_hidden_states=hidden_needed)
        logits = pool_logits(output.logits, parts)
        hidden = pool_logits(output.hidden_states[-1][:, 0], parts) if hidden_needed else None
        targets = None
        categories = None
        if auxiliary is not None:
            categories = auxiliary(hidden[::2]).float()
            targets = torch.tensor([lookup.get(cwe, -100) for cwe in cwes], device="cuda")
        loss = paired_loss(logits, mode, categories, targets, hidden) if model.training else None
    return logits, categories, loss


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--real-development-index", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint-store", type=Path)
    parser.add_argument("--encoder", choices=tuple(MODELS), default="unixcoder")
    parser.add_argument("--mode", choices=("binary", "pairwise", "pairwise-cwe", "contrastive"), default="pairwise-cwe")
    parser.add_argument("--view", choices=("function", "body_without_comments"), default="function")
    parser.add_argument("--primevul-source", type=Path)
    parser.add_argument("--megavul-source", type=Path)
    parser.add_argument("--pair-audit", type=Path)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--train-pair-limit", type=int, default=0)
    parser.add_argument("--batch-pairs", type=int, default=4)
    parser.add_argument("--accumulation", type=int, default=4)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--context", type=int, choices=(256, 512), default=256)
    parser.add_argument("--max-windows", type=int, default=6)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        parser.error("A CUDA runtime is required for the paired experiment.")
    if min(args.epochs, args.batch_pairs, args.accumulation, args.max_windows) < 1 or args.train_pair_limit < 0:
        parser.error("Training geometry must be positive.")
    args.window_policy = "chunks"
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.glob("epoch-*")):
        parser.error("Use a fresh synthetic run directory.")
    protocol = json.loads(args.manifest.read_bytes())["protocol"]
    if args.primevul_source:
        if args.real_development_index is None or args.pair_audit is None:
            parser.error("The real pair manifest requires its aggregate audit and original development index.")
        if digest(args.manifest) != json.loads(args.pair_audit.read_bytes()).get("manifest_sha256"):
            parser.error("The real pair manifest does not match its audit.")
        folds = load_review_splits(args.primevul_source, args.manifest, args.real_development_index, args.megavul_source)
        train, calibration, validation = (folds[name] for name in ("train", "calibration", "validation"))
    else:
        train, validation = (load_split(args.directory, args.manifest, split) for split in ("train", "validation"))
        calibration = None
    started = perf_counter()
    torch.manual_seed(args.seed)
    model, tokenizer = pretrained_encoder(args.encoder, "lora")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.cuda()
    unscreened = len(train)
    if args.real_development_index and not args.primevul_source:
        train = exclude_real_evaluation(train, args.directory, args.real_development_index)
    real_exclusions = unscreened - len(train)
    if args.train_pair_limit:
        candidates = np.random.default_rng(args.seed).permutation(len(train))[:args.train_pair_limit]
        train = [train[i] for i in candidates]
    if not train or not validation or (calibration is not None and not calibration):
        parser.error("The grouped partitions require paired support.")
    cwe_lookup = {value: idx for idx, value in enumerate(sorted({row.cwe for row in train if row.cwe}))}
    if args.mode == "pairwise-cwe" and not cwe_lookup:
        parser.error("The auxiliary head requires audited CWE categories.")
    auxiliary = nn.Linear(model.config.hidden_size, len(cwe_lookup)).cuda() if args.mode == "pairwise-cwe" else None
    params = [p for p in model.parameters() if p.requires_grad] + (list(auxiliary.parameters()) if auxiliary is not None else [])
    optimizer = torch.optim.AdamW(params, lr=2e-4)
    dtype = torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 and torch.cuda.is_bf16_supported() else torch.float16
    scaler = torch.amp.GradScaler("cuda", enabled=dtype == torch.float16)
    train_rows, train_coverage = pairs_to_examples(train, tokenizer, args)
    valid_rows, valid_coverage = pairs_to_examples(validation, tokenizer, args)

    def batch(pairs):
        return (*collate([side for before, after, _ in pairs for side in (before, after)], tokenizer.pad_token_id),
                [cwe for _, _, cwe in pairs])

    valid_loader = DataLoader(valid_rows, batch_size=args.batch_pairs, collate_fn=batch)
    cal_loader = None
    if calibration:
        cal_rows, _ = pairs_to_examples(calibration, tokenizer, args)
        cal_loader = DataLoader(cal_rows, batch_size=args.batch_pairs, collate_fn=batch)
    runs = []
    experiment = {"encoder": args.encoder, "mode": args.mode, "archive_manifest_sha256": digest(args.manifest),
                  "pair_protocol": protocol, "view": args.view,
                  "seed": args.seed, "train_pairs": len(train), "validation_pairs": len(validation),
                  "batch_pairs": args.batch_pairs, "accumulation": args.accumulation, "context": args.context,
                  "max_windows": args.max_windows, "precision": str(dtype),
                  "partition": "real_development_pairs" if args.primevul_source else "synthetic_only"}
    if args.primevul_source:
        experiment.update({"real_development_sha256": digest(args.real_development_index),
                           "real_source_sha256": digest(args.primevul_source), "calibration_pairs": len(calibration)})
    else:
        experiment["synthetic_protocol"] = protocol
    if args.real_development_index and not args.primevul_source:
        experiment.update({"screened_real_development_sha256": digest(args.real_development_index),
                           "real_evaluation_clone_exclusions": real_exclusions})
    print(json.dumps(experiment), flush=True)
    for epoch in range(1, args.epochs + 1):
        loader = DataLoader(train_rows, batch_size=args.batch_pairs, collate_fn=batch, shuffle=True,
                            generator=torch.Generator().manual_seed(args.seed + epoch))
        model.train()
        if auxiliary is not None:
            auxiliary.train()
        optimizer.zero_grad(set_to_none=True)
        updates = 0
        for step, values in enumerate(loader, 1):
            _, _, loss = forward(model, auxiliary, values, cwe_lookup, args.mode, dtype)
            tail = len(loader) % args.accumulation
            divisor = tail if tail and step > len(loader) - tail else args.accumulation
            scaler.scale(loss / divisor).backward()
            if step % args.accumulation == 0 or step == len(loader):
                scaler.unscale_(optimizer)
                nn.utils.clip_grad_norm_(params, 1.)
                previous = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                updates += int(scaler.get_scale() >= previous)
                optimizer.zero_grad(set_to_none=True)
        if updates == 0:
            raise RuntimeError("No finite CUDA update was recorded.")
        model.eval()
        if auxiliary is not None:
            auxiliary.eval()
        scores = []
        categories, hits = 0, 0
        with torch.inference_mode():
            for values in valid_loader:
                logits, cwe_scores, _ = forward(model, auxiliary, values, cwe_lookup, args.mode, dtype)
                scores.extend(logits.softmax(-1)[:, 1].tolist())
                if cwe_scores is not None:
                    paired = zip(cwe_scores.argmax(-1).tolist(), values[-1], strict=True)
                    for predicted, actual in paired:
                        hits += predicted == cwe_lookup.get(actual)
                        categories += 1
        scores = np.asarray(scores)
        raw_pairs = paired_metrics(scores, [row.cwe for row in validation])
        threshold = .5
        if cal_loader is not None:
            with torch.inference_mode():
                cal_scores = np.concatenate([forward(model, auxiliary, values, cwe_lookup, args.mode, dtype)[0]
                                             .softmax(-1)[:, 1].cpu().numpy() for values in cal_loader])
            cal_labels = np.tile([1, 0], len(calibration))
            scale = fit_calibration(cal_labels, cal_scores)
            threshold = operating_point(cal_labels, calculate(cal_scores, scale))
            scores = calculate(scores, scale)
        metrics = {"epoch": epoch, "updates": updates, "threshold": threshold,
                   "binary_validation": measures(np.tile([1, 0], len(validation)), scores, threshold),
                   "paired_validation": paired_metrics(scores, [row.cwe for row in validation], threshold),
                   "raw_pair_ordering": {key: raw_pairs[key] for key in ("correct_order", "tied", "median_margin")},
                   "auxiliary_cwe_accuracy": hits / categories if categories else None}
        runs.append(metrics)
        checkpoint = args.output / f"epoch-{epoch:03d}"
        stage = checkpoint.with_suffix(".pending")
        model.save_pretrained(stage / "model", safe_serialization=True)
        if auxiliary is not None:
            save_file({name: value.cpu() for name, value in auxiliary.state_dict().items()}, stage / "cwe-head.safetensors")
        torch.save({"optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(), "epoch": epoch,
                    "experiment": experiment, "cwe_lookup": cwe_lookup}, stage / "training-state.pt")
        seal(stage)
        stage.replace(checkpoint)
        if args.checkpoint_store:
            mirror(checkpoint, args.checkpoint_store / checkpoint.name)
        report = {"experiment": experiment, "gpu": torch.cuda.get_device_name(), "epochs": runs,
                  "coverage": {"train": train_coverage, "validation": valid_coverage},
                  "elapsed_seconds": round(perf_counter() - started, 1),
                  "peak_allocated_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1)}
        write_json(args.output / "training.json", report)
        if args.checkpoint_store:
            write_json(args.checkpoint_store / "training.json", report)
        print(json.dumps(metrics), flush=True)


if __name__ == "__main__":
    main()
