"""Export standalone 128x96 base binary fixtures for X3 Round-3 from X1/sample.npz.

Offline CPU-only export (`python3 -B` + `numpy`).
Reads read-only `D/jobs/X1/sample.npz` and `D/jobs/X1/fixture.py`.
Writes ONLY into `D/jobs/X3/r3/fixture/`.
Contains NO personal paths or device-unique identifiers.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

R3_DIR = Path(__file__).resolve().parent
X3_DIR = R3_DIR.parent
X1_DIR = X3_DIR.parent / "X1"
FIX_DIR = R3_DIR / "fixture"

sys.path.insert(0, str(X1_DIR))
sys.path.insert(0, str(X3_DIR))

import fixture as x1  # type: ignore
import x3_core as x3  # type: ignore

SHADE_TG_SIZE = 64
DEFAULT_TILES_X = 12
DEFAULT_TILES_Y = 11


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_bin(path: Path, arr: np.ndarray) -> dict[str, object]:
    raw = np.ascontiguousarray(arr).tobytes()
    path.write_bytes(raw)
    return {
        "file": path.name,
        "dtype": str(arr.dtype),
        "shape": list(arr.shape),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main() -> int:
    FIX_DIR.mkdir(parents=True, exist_ok=True)

    s = x1.load()
    r = x1.reference(s)
    h, w = int(x1.H), int(x1.W)
    assert (h, w) == (96, 128)

    vis = r["vis"]
    live = vis >= 0
    vis_id = r["id"].astype("<u4")
    raw_w = r["raw"].astype("<f4")
    proxy_rgba = r["rgba"].astype(np.uint8)

    poison_rgba = np.empty((h, w, 4), dtype=np.uint8)
    poison_rgba[:, :, :3] = (255 - proxy_rgba[:, :, :3]).astype(np.uint8)
    poison_rgba[:, :, 3] = 77

    expected_bucket = np.full((h, w), 255, dtype=np.uint8)
    expected_bucket[live] = x3.classify_bucket_exact(raw_w[live]).astype(np.uint8)

    counts_1x1 = [int(np.sum(expected_bucket == b)) for b in range(x3.NUM_BUCKETS)]
    ntiles = DEFAULT_TILES_X * DEFAULT_TILES_Y
    counts_tiled = [c * ntiles for c in counts_1x1]
    offsets_tiled = []
    running = 0
    for c in counts_tiled:
        offsets_tiled.append(running)
        running += c
    tgs_tiled = [
        int(math.ceil(c / SHADE_TG_SIZE)) if b < x3.BUCKET_FALLBACK_F else 0
        for b, c in enumerate(counts_tiled)
    ]

    # Negative-control base tile: 256 deterministic visible pixels set to excluded HW-RT materials
    neg_excluded_raw = raw_w.copy()
    ys_live, xs_live = np.nonzero(live)
    n_inject = min(256, int(ys_live.shape[0]))
    inject_mats = np.array([32.0, 60.0, 31.0, 37.0], dtype=np.float32)
    step = max(1, int(ys_live.shape[0]) // n_inject)
    sel = np.arange(0, n_inject * step, step)[:n_inject]
    neg_excluded_raw[ys_live[sel], xs_live[sel]] = inject_mats[np.arange(n_inject) % 4]

    neg_expected_bucket = np.full((h, w), 255, dtype=np.uint8)
    neg_expected_bucket[live] = x3.classify_bucket_exact(neg_excluded_raw[live]).astype(np.uint8)
    neg_counts_1x1 = [int(np.sum(neg_expected_bucket == b)) for b in range(x3.NUM_BUCKETS)]
    neg_counts_tiled = [c * ntiles for c in neg_counts_1x1]

    # Precompute expected tiled full-frame RGBA SHA-256 (1536x1056) and tile0 RGBA SHA-256 (128x96)
    expected_tile0 = poison_rgba.copy()
    opaq_1x1 = expected_bucket < x3.BUCKET_FALLBACK_F
    expected_tile0[opaq_1x1] = proxy_rgba[opaq_1x1]
    expected_tiled = np.tile(expected_tile0, (DEFAULT_TILES_Y, DEFAULT_TILES_X, 1))
    expected_tile0_sha = hashlib.sha256(np.ascontiguousarray(expected_tile0).tobytes()).hexdigest()
    expected_tiled_sha = hashlib.sha256(np.ascontiguousarray(expected_tiled).tobytes()).hexdigest()
    poison_tiled_sha = hashlib.sha256(
        np.ascontiguousarray(np.tile(poison_rgba, (DEFAULT_TILES_Y, DEFAULT_TILES_X, 1))).tobytes()
    ).hexdigest()

    files = {
        "vis_id": write_bin(FIX_DIR / "vis_id.u32", vis_id),
        "raw_paint_w": write_bin(FIX_DIR / "raw_paint_w.f32", raw_w),
        "proxy_rgba": write_bin(FIX_DIR / "proxy_rgba.u8", proxy_rgba),
        "poison_rgba": write_bin(FIX_DIR / "poison_rgba.u8", poison_rgba),
        "expected_bucket": write_bin(FIX_DIR / "expected_bucket.u8", expected_bucket),
        "neg_excluded_raw": write_bin(FIX_DIR / "neg_excluded_raw.f32", neg_excluded_raw),
        "neg_expected_bucket": write_bin(FIX_DIR / "neg_expected_bucket.u8", neg_expected_bucket),
    }

    meta = {
        "base_tile": {"width": w, "height": h, "pixels": w * h},
        "default_tiling": {
            "tiles_x": DEFAULT_TILES_X,
            "tiles_y": DEFAULT_TILES_Y,
            "total_tiles": ntiles,
            "width": w * DEFAULT_TILES_X,
            "height": h * DEFAULT_TILES_Y,
            "pixels": w * DEFAULT_TILES_X * h * DEFAULT_TILES_Y,
            "arc07_balanced_pixels": 1536 * 1081,
            "area_ratio_to_arc07_balanced": round((w * DEFAULT_TILES_X * h * DEFAULT_TILES_Y) / (1536 * 1081), 6),
        },
        "baseline_classification": "TILED_X1_325_PROXY_FIXED_COST_MICROBENCH_NOT_FULL_F_OR_IPHONE",
        "source_digests_sha256": {
            "X1/api.md": sha256_file(X1_DIR / "api.md"),
            "X1/fixture.py": sha256_file(X1_DIR / "fixture.py"),
            "X1/sample.npz": sha256_file(X1_DIR / "sample.npz"),
            "maclab/round3.md": sha256_file(X3_DIR.parent.parent / "maclab" / "round3.md"),
        },
        "bucket_names": x3.BUCKET_NAMES,
        "tile_1x1": {
            "visible_pixels": int(np.sum(live)),
            "uncovered_background_pixels": int(np.sum(~live)),
            "expected_counts": counts_1x1,
            "neg_excluded_expected_counts": neg_counts_1x1,
            "expected_rgba_sha256": expected_tile0_sha,
        },
        "tiled_12x11": {
            "visible_pixels": int(np.sum(live)) * ntiles,
            "uncovered_background_pixels": int(np.sum(~live)) * ntiles,
            "expected_counts": counts_tiled,
            "expected_offsets": offsets_tiled,
            "expected_indirect_tgs_64": tgs_tiled,
            "expected_total_tgs_opaque": int(sum(tgs_tiled)),
            "neg_excluded_expected_counts": neg_counts_tiled,
            "expected_rgba_sha256": expected_tiled_sha,
            "poison_rgba_sha256": poison_tiled_sha,
        },
        "files": files,
    }

    (FIX_DIR / "expected_counts.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"[R3 EXPORT PASS] base={w}x{h} -> default tiled {w*DEFAULT_TILES_X}x{h*DEFAULT_TILES_Y} "
        f"({meta['default_tiling']['pixels']} px, {meta['default_tiling']['area_ratio_to_arc07_balanced']*100:.2f}% of 1536x1081)"
    )
    print(f"  tiled_12x11 counts={counts_tiled} total_tgs={sum(tgs_tiled)}")
    print(f"  tiled_12x11 expected_rgba_sha256={expected_tiled_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
