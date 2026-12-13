"""Probe frozen code representations on a bounded train/validation sample."""

import argparse
from hashlib import file_digest, sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
import torch

from evaluation.dependency_probe import projection
from evaluation.run import metrics
from isvd.source import isolated_source
from training.data import ROOT, graph_path, load_records, read_graph, write_json
from training.train import choose_threshold, load_selection

REVISION = "3b0952feddeffad0063f274080e3c23d75e7eb39"
WEIGHT_HASH = "28b61fd8fa069f6bc966f4cb9572a4026ab2a784fca8fb224020d91b744e32d6"
ENCODERS = {
    "codebert": (REVISION, WEIGHT_HASH),
    "unixcoder-nine": ("5f0dc256eb0904af496d427451da5d7f90261676",
                       "e28385bb916434983692dfdd57f5c78c64f92d4a26614965d1e9d150b4a37145"),
}
SEED = 2026
TOKEN_LIMIT = 128


def embeddings(model, tokenizer, rows, *, unixcoder=False):
    vectors = []
    truncated = 0
    for offset in range(0, len(rows), 8):
        source = [isolated_source(row.code) for row in rows[offset:offset + 8]]
        tokens = tokenizer(source, verbose=False, add_special_tokens=not unixcoder)["input_ids"]
        if unixcoder:
            marker = tokenizer.convert_tokens_to_ids("<encoder-only>")
            if marker == tokenizer.unk_token_id:
                raise ValueError("The UniXcoder mode token is missing.")
            length = TOKEN_LIMIT - 4
            prefix = [tokenizer.bos_token_id, marker, tokenizer.eos_token_id]
            encoded = [prefix + example[:length] + [tokenizer.eos_token_id] for example in tokens]
        else:
            length = TOKEN_LIMIT
            encoded = [example[:length] for example in tokens]
        truncated += sum(len(example) > length for example in tokens)
        padded = tokenizer.pad({"input_ids": encoded}, return_tensors="pt")
        with torch.inference_mode():
            hidden = model(**padded).last_hidden_state
            mask = padded["attention_mask"].unsqueeze(-1)
            vectors.append((hidden * mask).sum(1).div(mask.sum(1)).cpu().numpy())
    return np.vstack(vectors), truncated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--encoder", choices=tuple(ENCODERS), default="codebert")
    parser.add_argument("--with-graph", action="store_true", help="Compare graph motifs and a combined feature vector.")
    args = parser.parse_args()
    from transformers import AutoTokenizer, RobertaConfig, RobertaModel

    started = perf_counter()
    torch.set_num_threads(4)
    revision, digest = ENCODERS[args.encoder]
    unixcoder = args.encoder == "unixcoder-nine"
    checkpoint = args.weights / "pytorch_model.bin"
    with checkpoint.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Frozen encoder checkpoint SHA-256 mismatch.")
    config = RobertaConfig.from_pretrained(args.weights, local_files_only=True)
    if unixcoder:
        config.is_decoder = False
    tokenizer = AutoTokenizer.from_pretrained(args.weights, local_files_only=True, trust_remote_code=False)
    model = RobertaModel(config, add_pooling_layer=False).eval()
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    expected = model.state_dict()
    weights = {name.removeprefix("roberta."): tensor for name, tensor in state.items()
               if name.removeprefix("roberta.") in expected}
    model.load_state_dict(weights, strict=True)
    del state, expected, weights

    manifest, selection = load_selection(ROOT / "data" / "split.json", ROOT / "data" / "selection.json")
    data, _, hashes = load_records(ROOT / "data")
    if hashes != manifest["input_hashes"]:
        raise ValueError("The data do not match the audited split.")
    by_id = {row.id: row for row in data}

    def select(partition, count):
        available = [key for key in selection["available"] if manifest["rows"][str(key)]["split"] == partition]
        ranked = sorted(available, key=lambda key: sha256(f"codebert-v1:{SEED}:{key}".encode()).digest())[:count]
        return [by_id[key] for key in ranked]

    train, validation = select("train", 384), select("validation", 192)
    train_x, train_truncated = embeddings(model, tokenizer, train, unixcoder=unixcoder)
    print(f"Encoded {len(train)} training inputs.", flush=True)
    valid_x, valid_truncated = embeddings(model, tokenizer, validation, unixcoder=unixcoder)
    print(f"Encoded {len(validation)} validation inputs.", flush=True)
    target = np.asarray([row.target for row in validation])

    def fit(training, validating):
        classifier = LogisticRegression(class_weight="balanced", max_iter=400, random_state=SEED)
        classifier.fit(training, [row.target for row in train])
        scores = classifier.predict_proba(validating)[:, 1]
        threshold, _, _ = choose_threshold(target, scores)
        return {"threshold": threshold, "metrics": metrics(target, scores >= threshold, scores)}

    result = fit(train_x, valid_x)
    comparisons = {}
    if args.with_graph:
        hasher = FeatureHasher(n_features=2**16, alternate_sign=False)

        def graph_matrix(rows):
            graphs = [(row.target, read_graph(graph_path(Path(selection["cache"]), row.id))) for row in rows]
            return projection(graphs, hasher, False)

        train_graph, valid_graph = graph_matrix(train), graph_matrix(validation)
        comparisons["ast_cfg"] = fit(train_graph, valid_graph)
        comparisons["encoder_ast_cfg"] = fit(hstack((csr_matrix(normalize(train_x)), train_graph), format="csr"),
                                             hstack((csr_matrix(normalize(valid_x)), valid_graph), format="csr"))
    write_json(args.output, {"partition": "validation", "encoder": args.encoder, "revision": revision, "weight_sha256": digest,
                             "manifest_sha256": selection["manifest_sha256"], "seed": SEED, "token_limit": TOKEN_LIMIT,
                             "train_count": len(train), "validation_count": len(validation),
                             "truncated": {"train": train_truncated, "validation": valid_truncated},
                             "seconds": round(perf_counter() - started, 3),
                             "process_rss_mib": round(psutil.Process().memory_info().rss / 2**20, 1),
                             **result, **({"comparisons": comparisons} if comparisons else {})})


if __name__ == "__main__":
    main()
