#!/usr/bin/env python3
"""M06 sky, atmosphere, volumetric cloud and fog transmittance (Materials 211).

apply(root) rewrites three segments of root/graphics/shaders/common.wgsl:
  s2_sky     twilight bands/sheets, skyBase, sky_from        (Build 210 lines 126-243)
  s3_fog     fog() transmittance and twilight veil           (Build 210 lines 268-305)
  s4_clouds  wind field, density, cloud lighting, march, cloud_fs, aerial
             clouds and sky_fs                                (Build 210 lines 312-513)
No other file is touched. Every public function keeps its name and signature;
phase, sample placement, step counts, jitter and integration are unchanged.
Each original segment must match its Build 210 hash exactly once; a second
application, or any drift in a segment, aborts without writing.
Standalone: python3 -B patch.py ROOT
"""
import hashlib
import pathlib
import sys

MARKER = "// M06 sky chain."
TARGET = pathlib.Path("graphics/shaders/common.wgsl")

#@SEGMENTS@


def _locate(text, name, start, end):
    if text.count(start) != 1:
        raise SystemExit(f"M06 {name}: start anchor found {text.count(start)}x: {start!r}")
    i = text.index(start)
    if end is None:
        return i, len(text)
    if text.count(end) != 1:
        raise SystemExit(f"M06 {name}: end anchor found {text.count(end)}x: {end!r}")
    j = text.index(end)
    if j <= i:
        raise SystemExit(f"M06 {name}: end anchor precedes start")
    return i, j


def apply(root):
    root = pathlib.Path(root)
    path = root / TARGET
    text = path.read_text()
    if MARKER in text:
        raise SystemExit("M06 already applied: refusing to patch twice")
    spans = []
    for name, start, end, digest, length, new in SEGMENTS:
        i, j = _locate(text, name, start, end)
        old = text[i:j]
        got = hashlib.sha256(old.encode()).hexdigest()
        if len(old) != length or got != digest:
            raise SystemExit(f"M06 {name}: segment differs from Build 210 ({len(old)} B, {got[:12]})")
        spans.append((i, j, new))
    spans.sort()
    for (a, b, _), (c, _d, _n) in zip(spans, spans[1:]):
        if c < b:
            raise SystemExit("M06: segments overlap")
    for i, j, new in reversed(spans):
        text = text[:i] + new + text[j:]
    if text.count(MARKER) != 1:
        raise SystemExit("M06: marker check failed")
    path.write_text(text)
    return [str(TARGET)]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    for changed in apply(sys.argv[1]):
        print("M06 patched", changed)
