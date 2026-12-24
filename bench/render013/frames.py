"""Export Duo BGRA8 readbacks to lossless RGBA PNGs and verify every byte.

python3 frames.py INPUTDIR OUTPUTDIR [1,6,7,21,35,41,49]
Each selected ID includes all its timestamps. manifest.csv lists this run's
files in ID/time order, with hashes of the original capture and verified PNG.
"""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re

from PIL import Image


SIZE = (1536, 1081)
FRAME_BYTES = SIZE[0] * SIZE[1] * 4


def select_frames(folder, ids):
    selected = {int(part) for part in ids.split(",")} if ids is not None else None
    frames = {}
    for path in folder.glob("*.bgra"):
        if not re.fullmatch(r"[0-9]{2,}-[0-9]{4,}", path.stem):
            raise ValueError(f"{path}: expected NN-MMMM.bgra")
        key = tuple(map(int, path.stem.split("-")))
        if selected is not None and key[0] not in selected:
            continue
        if key in frames:
            raise ValueError(f"{path}: duplicate ID and timestamp")
        if path.stat().st_size != FRAME_BYTES:
            raise ValueError(f"{path}: expected {FRAME_BYTES} bytes")
        frames[key] = path
    if selected is not None:
        missing = selected - {number for number, ms in frames}
        if missing:
            raise ValueError(f"missing frame IDs: {sorted(missing)}")
    if not frames:
        raise ValueError(f"{folder}: no BGRA frames")

    profile = folder / "profile.csv"
    if profile.exists():
        with profile.open(newline="", encoding="utf-8-sig") as stream:
            expected = [(int(row["id"]), int(row["ms"])) for row in csv.DictReader(stream)
                        if selected is None or int(row["id"]) in selected]
        if sorted(expected) != sorted(frames):
            raise ValueError(f"{profile}: ID/time mismatch or duplicate entry")
    return [frames[key] for key in sorted(frames)]


def export(source, target):
    raw = source.read_bytes()
    if len(raw) != FRAME_BYTES:
        raise ValueError(f"{source}: expected {FRAME_BYTES} bytes")
    image = Image.frombytes("RGBA", SIZE, raw, "raw", "BGRA")
    image.save(target, compress_level=2)
    with Image.open(target, formats=["PNG"]) as png:
        if png.size != SIZE or png.mode != "RGBA" or png.tobytes("raw", "BGRA") != raw:
            raise ValueError(f"{target}: BGRA round trip failed")
    return (*source.stem.split("-"), source, target, sha256(raw).hexdigest(),
            sha256(target.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputdir", type=Path)
    parser.add_argument("outputdir", type=Path)
    parser.add_argument("ids", nargs="?", help="comma-separated frame IDs")
    args = parser.parse_args()
    try:
        inputs = select_frames(args.inputdir.resolve(), args.ids)
        output = args.outputdir.resolve()
        if output == args.inputdir.resolve():
            raise ValueError("keep PNG exports separate from original readbacks")
        output.mkdir(parents=True, exist_ok=True)
        rows = [export(path, output / path.with_suffix(".png").name) for path in inputs]
        manifest = output / "manifest.csv"
        with manifest.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("id", "ms", "source", "png", "bgra_sha256", "png_sha256"))
            writer.writerows(rows)
        print(f"Verified {len(rows)} PNGs: {manifest}")
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
