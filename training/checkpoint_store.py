"""Verify and copy research checkpoints into a user-selected private directory."""

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from training.acquire_v2 import digest
from training.data import write_json

MANIFEST = "checkpoint-sha256.json"


def inventory(directory):
    paths = sorted(directory.rglob("*"))
    if any(path.is_symlink() for path in paths):
        raise ValueError("A checkpoint cannot contain symlinks.")
    files = {path.relative_to(directory).as_posix(): digest(path) for path in paths
             if path.is_file() and path != directory / MANIFEST}
    if not files or "training-state.pt" not in files or not any(name.endswith(".safetensors") for name in files):
        raise ValueError("The checkpoint is missing model weights or training state.")
    return files


def seal(directory):
    write_json(directory / MANIFEST, {"sha256": inventory(directory)})


def verify(directory):
    expected = json.loads((directory / MANIFEST).read_bytes())["sha256"]
    if expected != inventory(directory):
        raise ValueError("The checkpoint does not match its SHA-256 manifest.")
    return expected


def mirror(directory, destination):
    expected = verify(directory)
    if destination.exists():
        if verify(destination) != expected:
            raise ValueError("An existing checkpoint has different content.")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".checkpoint-", dir=destination.parent) as scratch:
        pending = Path(scratch) / destination.name
        shutil.copytree(directory, pending)
        if verify(pending) != expected:
            raise ValueError("The checkpoint copy failed verification.")
        pending.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--copy-to", type=Path)
    args = parser.parse_args()
    files = verify(args.checkpoint)
    if args.copy_to:
        mirror(args.checkpoint, args.copy_to)
    print(json.dumps({"verified": len(files), "checkpoint": args.checkpoint.name}), flush=True)


if __name__ == "__main__":
    main()
