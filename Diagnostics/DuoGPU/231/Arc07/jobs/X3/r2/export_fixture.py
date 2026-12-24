"""Export deterministic binary fixtures for X3 Round-2 Metal host from X1/sample.npz.

Scope: CPU-only offline data export using Python -B + numpy.
Reads D/jobs/X1/sample.npz and D/jobs/X1/fixture.py (read-only).
Writes ONLY into D/jobs/X3/r2/fixture/.

NOTE on three strictly separated baselines (per maclab/round2.md):
  1. CPU proxy reference (`proxy_rgba.u8` from X1/fixture.py): verifies distortion/plumbing only.
  2. Frozen F original shader (`O/work/f230/.../daylight.metal`): NOT executed here.
  3. Full main scene (`Arc07` 1536x1081): NOT represented by this 128x96 Phase-1 fixed-cost microbench.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

R2_DIR = Path(__file__).resolve().parent
X3_DIR = R2_DIR.parent
X1_DIR = X3_DIR.parent / "X1"
FIX_DIR = R2_DIR / "fixture"

sys.path.insert(0, str(X1_DIR))
sys.path.insert(0, str(X3_DIR))

import fixture as x1  # type: ignore
import x3_core as x3  # type: ignore

SHADE_TG_SIZE = 64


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

    vis = r["vis"]           # (96, 128) int64; -1 uncovered
    live = vis >= 0
    vis_id = r["id"].astype("<u4")             # 0 uncovered, >=1 triangle id
    raw_w = r["raw"].astype("<f4")             # exact perspective-interpolated paint.w
    proxy_rgba = r["rgba"].astype(np.uint8)    # CPU proxy colors (NOT real F hardware pixels!)

    # Poison canvas: inverted RGB + distinct alpha=77 so any missed write or stray write is obvious
    poison_rgba = np.empty((h, w, 4), dtype=np.uint8)
    poison_rgba[:, :, :3] = (255 - proxy_rgba[:, :, :3]).astype(np.uint8)
    poison_rgba[:, :, 3] = 77

    # Exact CPU ground-truth X3 bucket map: 0..4 opaque, 5 excluded, 255 background
    expected_bucket = np.full((h, w), 255, dtype=np.uint8)
    expected_bucket[live] = x3.classify_bucket_exact(raw_w[live]).astype(np.uint8)

    counts = [int(np.sum(expected_bucket == b)) for b in range(x3.NUM_BUCKETS)]
    offsets = []
    running = 0
    for c in counts:
        offsets.append(running)
        running += c
    indirect_tgs = [
        int(math.ceil(c / SHADE_TG_SIZE)) if b < x3.BUCKET_FALLBACK_F else 0
        for b, c in enumerate(counts)
    ]

    # Negative-control fixture: inject excluded HW-RT materials (32 glass, 60 kovik, 31 water)
    # on 256 deterministic visible pixels so host Metal can verify B5 isolation on GPU readback!
    neg_excluded_raw = raw_w.copy()
    ys_live, xs_live = np.nonzero(live)
    n_inject = min(256, int(ys_live.shape[0]))
    inject_mats = np.array([32.0, 60.0, 31.0, 37.0], dtype=np.float32)
    # Evenly spaced across live pixels
    step = max(1, int(ys_live.shape[0]) // n_inject)
    sel = np.arange(0, n_inject * step, step)[:n_inject]
    neg_excluded_raw[ys_live[sel], xs_live[sel]] = inject_mats[np.arange(n_inject) % 4]

    neg_expected_bucket = np.full((h, w), 255, dtype=np.uint8)
    neg_expected_bucket[live] = x3.classify_bucket_exact(neg_excluded_raw[live]).astype(np.uint8)
    neg_counts = [int(np.sum(neg_expected_bucket == b)) for b in range(x3.NUM_BUCKETS)]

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
        "width": w,
        "height": h,
        "baseline_classification": "CPU_PROXY_FROM_X1_SAMPLE_NPZ_NOT_REAL_F_OR_FULL_SCENE",
        "source_digests_sha256": {
            "X1/api.md": sha256_file(X1_DIR / "api.md"),
            "X1/fixture.py": sha256_file(X1_DIR / "fixture.py"),
            "X1/sample.npz": sha256_file(X1_DIR / "sample.npz"),
            "maclab/round2.md": sha256_file(X3_DIR.parent.parent / "maclab" / "round2.md"),
        },
        "visible_pixels": int(np.sum(live)),
        "uncovered_background_pixels": int(np.sum(~live)),
        "bucket_names": x3.BUCKET_NAMES,
        "expected_counts": counts,
        "expected_offsets": offsets,
        "expected_indirect_tgs_64": indirect_tgs,
        "expected_total_enqueued_opaque": int(sum(counts[: x3.BUCKET_FALLBACK_F])),
        "neg_excluded_injected_pixels": int(n_inject),
        "neg_excluded_expected_counts": neg_counts,
        "files": files,
    }

    (FIX_DIR / "expected_counts.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[EXPORT PASS] {w}x{h} visible={meta['visible_pixels']} bg={meta['uncovered_background_pixels']}")
    print(f"  expected_counts={counts} indirect_tgs={indirect_tgs}")
    print(f"  neg_excluded_counts={neg_counts} (B5={neg_counts[5]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
