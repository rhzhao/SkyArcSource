"""Identify static casters over a level receiver in the daytime scene.

Usage from repository root: python3 graphics/tools/shadow_owner.py 1970 23 -3160
Coordinates are game world metres, Y up. Prints the caster(s) for four
bilinear visibility taps before distance fade, not the final pixel colour.
"""
import argparse
import csv
import math
import struct
import zlib
from collections import defaultdict
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
WIDTH, SIDE, PAGE, HEADER, PITCH = 4096, 1536, 32, 576, 34


def plane(name):
    packed = (ASSETS / name).read_bytes()
    magic, rows = struct.unpack_from("<8sI", packed)
    if magic != b"SKYDAY01":
        raise ValueError(f"Unknown atlas format in {name}")
    pixels = zlib.decompress(packed[12:])
    if len(pixels) != rows * WIDTH * 2:
        raise ValueError(f"Wrong atlas size in {name}")
    return lambda at: struct.unpack_from("<H", pixels, at * 2)[0]


def contributors(x, y, z):
    depth = plane("day-shadows.bin")
    owner = plane("day-owners.bin")
    u = x - y * .63 / .92 + 24576 - .5
    v = z - y * .42 / .92 + 24576 - .5
    result = defaultdict(float)
    for ix in (math.floor(u), math.floor(u) + 1):
        for iz in (math.floor(v), math.floor(v) + 1):
            if not (0 <= ix < SIDE * PAGE and 0 <= iz < SIDE * PAGE):
                continue
            slot = depth(iz // PAGE * SIDE + ix // PAGE) - 1
            if slot < 0:
                continue
            row, col = divmod(slot, WIDTH // PITCH)
            at = ((HEADER + row * PITCH + 1 + iz % PAGE) * WIDTH
                  + col * PITCH + 1 + ix % PAGE)
            weight = (1 - abs(ix - u)) * (1 - abs(iz - v))
            if weight > 0 and depth(at) > (y + 128.47) * 16:
                result[owner(at)] += weight
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for axis in "xyz":
        parser.add_argument(axis, type=float)
    args = parser.parse_args()
    with (ASSETS / "day-owners.csv").open(newline="") as data:
        sites = {int(row["id"]): row for row in csv.DictReader(data)}
    weights = contributors(args.x, args.y, args.z)
    for key, weight in sorted(weights.items(), key=lambda item: -item[1]):
        print(f"#{key} {sites[key]['building']} {weight:.1%}")
    if not weights:
        print("No baked occluder at this point")


if __name__ == "__main__":
    main()
