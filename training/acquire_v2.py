"""Acquire pinned public research corpora into the ignored local data directory."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess

from training.data import ROOT

CONFIG = ROOT / "configs/research-v2-datasets.json"
PART_SIZE = 16 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def acquire(url, destination, size, expected):
    if destination.is_file() and destination.stat().st_size == size and digest(destination) == expected:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    workspace = destination.with_suffix(destination.suffix + ".parts")
    workspace.mkdir(exist_ok=True)

    def download(start):
        end = min(size, start + PART_SIZE) - 1
        chunk = workspace / f"{start}.part"
        incoming = workspace / f"{start}.incoming"
        headers = workspace / f"{start}.headers"
        for attempt in range(4):
            have = chunk.stat().st_size if chunk.exists() else 0
            offset = start + have
            if offset == end + 1:
                return chunk
            if offset > end:
                raise RuntimeError(f"Unexpected cached range size for {destination.name}")
            if incoming.exists():
                incoming.unlink()
            if headers.exists():
                headers.unlink()
            subprocess.run(["curl", "-fsSL", "--max-time", "105", "--max-filesize", str(end - offset + 1),
                            "--range", f"{offset}-{end}", "--dump-header", str(headers),
                            "--output", str(incoming), f"{url}?isvd-range={offset}-{attempt}"], check=False)
            expected_header = f"content-range: bytes {offset}-{end}/{size}"
            if headers.exists() and incoming.exists() and incoming.stat().st_size <= end - offset + 1:
                if expected_header in headers.read_text(errors="replace").lower().splitlines():
                    with incoming.open("rb") as reader, chunk.open("ab") as output:
                        shutil.copyfileobj(reader, output)
        if chunk.exists() and chunk.stat().st_size == end - start + 1:
            return chunk
        raise RuntimeError(f"Incomplete public archive range in {destination.name} at byte {start}")

    with ThreadPoolExecutor(max_workers=3) as pool:
        parts = list(pool.map(download, range(0, size, PART_SIZE)))
    packed = destination.with_suffix(destination.suffix + ".checked")
    with packed.open("wb") as output:
        for part in parts:
            with part.open("rb") as reader:
                shutil.copyfileobj(reader, output)
    if packed.stat().st_size != size or digest(packed) != expected:
        raise RuntimeError(f"Archive verification failed for {destination.name}")
    packed.replace(destination)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=tuple(config))
    parser.add_argument("--out", type=Path, default=ROOT / "data/research-v2")
    args = parser.parse_args()
    source = config[args.dataset]
    for asset, size, expected in source["files"]:
        base = source.get("url") or f"https://huggingface.co/datasets/{source['repository']}/resolve/{source['revision']}/{asset}"
        destination = args.out / args.dataset / Path(asset).name
        acquire(base, destination, size, expected)
        print(f"Verified {args.dataset}/{destination.name} ({size} bytes)", flush=True)


if __name__ == "__main__":
    main()
