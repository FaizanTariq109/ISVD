"""Export aligned development validation scores for a frozen research checkpoint."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from torch.utils.data import DataLoader

from evaluation.research_v2_final import frozen_spec
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import collate, encode_fold, infer, load_development, measures, pretrained_encoder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v2-development.json")
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    args = parser.parse_args()
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("The chosen runtime does not have CUDA.")
    plan = frozen_spec(args.training, args.checkpoint, args.index)
    report = json.loads(args.training.read_bytes())
    recipe = SimpleNamespace(**report["experiment"])
    data = load_development(args.directory, args.index, 0, recipe.validation_limit, recipe.seed)["validation"]
    model, tokenizer = pretrained_encoder(recipe.encoder, recipe.fine_tune, args.checkpoint / "model", inference=True)
    model.to(args.device)
    encoded, _ = encode_fold(data, tokenizer, recipe)
    batches = DataLoader(encoded, batch_size=recipe.batch_size,
                         collate_fn=lambda items: collate(items, tokenizer.pad_token_id))
    dtype = torch.bfloat16 if report["precision"] == "torch.bfloat16" else torch.float16
    targets, scores = infer(model, batches, dtype, args.device)
    if not np.isfinite(scores).all():
        raise ValueError("The checkpoint returned nonfinite validation scores.")
    write_json(args.output, {"index_sha256": recipe.development_index_sha256, "partition": "validation",
                             "model": f"{args.training.parent.name}/{args.checkpoint.name}",
                             "checkpoint_digests": plan["checkpoint_digests"], "scores": scores.tolist(),
                             "score_recheck": measures(targets, scores, plan["threshold"])})


if __name__ == "__main__":
    main()
