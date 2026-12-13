"""Probe frozen CodeBERT representations on a bounded train/validation sample."""

import argparse
from hashlib import file_digest, sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from sklearn.linear_model import LogisticRegression
import torch

from evaluation.run import metrics
from isvd.source import isolated_source
from training.data import ROOT, load_records, write_json
from training.train import choose_threshold, load_selection

REVISION = "3b0952feddeffad0063f274080e3c23d75e7eb39"
WEIGHT_HASH = "28b61fd8fa069f6bc966f4cb9572a4026ab2a784fca8fb224020d91b744e32d6"
SEED = 2026
TOKEN_LIMIT = 128


def embeddings(model, tokenizer, rows):
    vectors = []
    truncated = 0
    for offset in range(0, len(rows), 8):
        source = [isolated_source(row.code) for row in rows[offset:offset + 8]]
        tokens = tokenizer(source, verbose=False)["input_ids"]
        truncated += sum(len(example) > TOKEN_LIMIT for example in tokens)
        padded = tokenizer.pad({"input_ids": [example[:TOKEN_LIMIT] for example in tokens]}, return_tensors="pt")
        with torch.inference_mode():
            hidden = model(**padded).last_hidden_state
            mask = padded["attention_mask"].unsqueeze(-1)
            vectors.append((hidden * mask).sum(1).div(mask.sum(1)).cpu().numpy())
    return np.vstack(vectors), truncated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    from transformers import AutoTokenizer, RobertaConfig, RobertaModel

    started = perf_counter()
    torch.set_num_threads(4)
    checkpoint = args.weights / "pytorch_model.bin"
    with checkpoint.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != WEIGHT_HASH:
            raise ValueError("CodeBERT checkpoint SHA-256 mismatch")
    config = RobertaConfig.from_pretrained(args.weights, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(args.weights, local_files_only=True, trust_remote_code=False)
    model = RobertaModel(config, add_pooling_layer=False).eval()
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    expected = model.state_dict()
    weights = {name.removeprefix("roberta."): tensor for name, tensor in state.items()
               if name.removeprefix("roberta.") in expected}
    model.load_state_dict(weights, strict=True)
    del state, expected, weights

    manifest, selection = load_selection(ROOT / "data" / "split.json", ROOT / "data" / "selection.json")
    data, _, _ = load_records(ROOT / "data")
    by_id = {row.id: row for row in data}

    def select(partition, count):
        available = [key for key in selection["available"] if manifest["rows"][str(key)]["split"] == partition]
        ranked = sorted(available, key=lambda key: sha256(f"codebert-v1:{SEED}:{key}".encode()).digest())[:count]
        return [by_id[key] for key in ranked]

    train, validation = select("train", 384), select("validation", 192)
    train_x, train_truncated = embeddings(model, tokenizer, train)
    valid_x, valid_truncated = embeddings(model, tokenizer, validation)
    target = np.asarray([row.target for row in validation])
    classifier = LogisticRegression(class_weight="balanced", max_iter=400, random_state=SEED)
    classifier.fit(train_x, [row.target for row in train])
    scores = classifier.predict_proba(valid_x)[:, 1]
    threshold, _, _ = choose_threshold(target, scores)
    write_json(args.output, {"partition": "validation", "revision": REVISION, "weight_sha256": WEIGHT_HASH,
                             "manifest_sha256": selection["manifest_sha256"], "seed": SEED, "token_limit": TOKEN_LIMIT,
                             "train_count": len(train), "validation_count": len(validation),
                             "truncated": {"train": train_truncated, "validation": valid_truncated},
                             "seconds": round(perf_counter() - started, 3),
                             "process_rss_mib": round(psutil.Process().memory_info().rss / 2**20, 1),
                             "threshold": threshold, "metrics": metrics(target, scores >= threshold, scores)})


if __name__ == "__main__":
    main()
