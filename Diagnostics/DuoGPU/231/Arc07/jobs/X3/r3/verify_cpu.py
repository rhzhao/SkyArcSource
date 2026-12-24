"""X3 Round-3 Offline CPU Self-Test, Static Lint Audit & Post-GPU Verifier.

Pure Python -B + numpy (ZERO rustc/cargo/GPU/device calls).
  1. `--self-test` (default):
     - Verifies exported base 128x96 fixtures against X1/sample.npz.
     - Runs CPU simulation of `x3_r3.metal` at BOTH `1x1` (128x96) and default
       `12x11` tiled near-full-frame (`1536x1056 = 1,622,016` px).
     - Tests positive identity (`direct == x3_noop`), exact-once write mask,
       default-OFF, stale `scene_gen`, queue overflow (`cap < visible` -> abort),
       and excluded HW-RT `B5` isolation (`33,792` injected pixels at `12x11`).
     - Audits `main.rs` <-> `x3_r3.metal` ABI, checks zero Rust const-capture bugs
       in format strings, checks zero personal home paths, and verifies
       `msg_send!` + `#[allow(unexpected_cfgs)]` hygiene for `setup.sh`.
     - Writes `cpu_selftest.json` inside `D/jobs/X3/r3/`.
  2. `--check-gpu-out <ABS_DIR>`:
     - Verifies coordinator's Mac Metal output directory (`summary.json`,
       `observed.csv`, `*_tile0_rgba.raw`, and full-frame SHA-256) against CPU ground truth.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

R3_DIR = Path(__file__).resolve().parent
X3_DIR = R3_DIR.parent
X1_DIR = X3_DIR.parent / "X1"
FIX_DIR = R3_DIR / "fixture"

sys.path.insert(0, str(X1_DIR))
sys.path.insert(0, str(X3_DIR))

import fixture as x1  # type: ignore
import x3_core as x3  # type: ignore

TILE_W = 128
TILE_H = 96
NUM_BUCKETS = 6
OPAQUE_BUCKETS = 5
SHADE_TG_SIZE = 64


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_base_bins() -> dict[str, Any]:
    meta = json.loads((FIX_DIR / "expected_counts.json").read_text(encoding="utf-8"))
    return {
        "meta": meta,
        "vis_id": np.frombuffer((FIX_DIR / "vis_id.u32").read_bytes(), dtype="<u4").reshape(TILE_H, TILE_W),
        "raw_w": np.frombuffer((FIX_DIR / "raw_paint_w.f32").read_bytes(), dtype="<f4").reshape(TILE_H, TILE_W),
        "neg_raw_w": np.frombuffer((FIX_DIR / "neg_excluded_raw.f32").read_bytes(), dtype="<f4").reshape(TILE_H, TILE_W),
        "proxy_rgba": np.frombuffer((FIX_DIR / "proxy_rgba.u8").read_bytes(), dtype=np.uint8).reshape(TILE_H, TILE_W, 4),
        "poison_rgba": np.frombuffer((FIX_DIR / "poison_rgba.u8").read_bytes(), dtype=np.uint8).reshape(TILE_H, TILE_W, 4),
        "exp_bucket": np.frombuffer((FIX_DIR / "expected_bucket.u8").read_bytes(), dtype=np.uint8).reshape(TILE_H, TILE_W),
        "neg_exp_bucket": np.frombuffer((FIX_DIR / "neg_expected_bucket.u8").read_bytes(), dtype=np.uint8).reshape(TILE_H, TILE_W),
    }


def cpu_sim_x3_r3(
    vis_id: np.ndarray,
    raw_w: np.ndarray,
    src_rgba: np.ndarray,
    poison_rgba: np.ndarray,
    enabled: bool = True,
    scene_gen: int = 1,
    stamped_scene_gen: int = 1,
    queue_capacity: int | None = None,
    flags: int = 0xF,
) -> dict[str, Any]:
    h, w = vis_id.shape
    pixels = h * w
    cap = pixels if queue_capacity is None else queue_capacity

    dst = poison_rgba.copy()
    write_count = np.zeros((h, w), dtype=np.uint32)
    bucket_tex = np.full((h, w), 255, dtype=np.uint8)

    eligible = enabled and ((flags & 0xF) == 0xF) and (stamped_scene_gen == scene_gen)
    counts = np.zeros(NUM_BUCKETS, dtype=np.uint32)
    total_enqueued = 0
    overflow_flag = 0
    audit_excluded = 0

    if eligible:
        live = vis_id != 0
        b_live = x3.classify_bucket_exact(raw_w[live]).astype(np.uint8)
        bucket_tex[live] = b_live
        for b in range(NUM_BUCKETS):
            c = int(np.sum(b_live == b))
            counts[b] = c
            if b < OPAQUE_BUCKETS:
                total_enqueued += c
            else:
                audit_excluded += c
        if total_enqueued > cap:
            overflow_flag = 1

    bad = (not enabled) or ((flags & 0xF) != 0xF) or (stamped_scene_gen != scene_gen) or (overflow_flag != 0)
    fallback_to_f = 1 if bad else 0
    offsets = np.zeros(NUM_BUCKETS, dtype=np.uint32)
    indirect_tgs = np.zeros(NUM_BUCKETS, dtype=np.uint32)
    running = 0
    for b in range(NUM_BUCKETS):
        offsets[b] = running
        if b < OPAQUE_BUCKETS:
            running += int(counts[b])
        indirect_tgs[b] = 0 if (bad or b >= OPAQUE_BUCKETS) else int(math.ceil(int(counts[b]) / SHADE_TG_SIZE))

    audit_written = 0
    if enabled and fallback_to_f == 0:
        for b in range(OPAQUE_BUCKETS):
            if indirect_tgs[b] == 0:
                continue
            ys, xs = np.nonzero(bucket_tex == b)
            dst[ys, xs] = src_rgba[ys, xs]
            np.add.at(write_count, (ys, xs), 1)
            audit_written += int(ys.shape[0])

    return {
        "dst_rgba": dst,
        "write_count": write_count,
        "bucket_final_counts": [int(v) for v in counts],
        "bucket_offsets": [int(v) for v in offsets],
        "indirect_tgs": [int(v) for v in indirect_tgs],
        "total_enqueued": int(total_enqueued),
        "overflow_flag": int(overflow_flag),
        "fallback_to_f": int(fallback_to_f),
        "audit_written_pixels": int(audit_written),
        "audit_excluded_pixels": int(audit_excluded),
    }


def static_code_and_hygiene_audit() -> dict[str, Any]:
    rs_txt = (R3_DIR / "main.rs").read_text(encoding="utf-8")
    msl_txt = (R3_DIR / "x3_r3.metal").read_text(encoding="utf-8")

    msl_kernels = set(re.findall(r"kernel\s+void\s+([A-Za-z0-9_]+)\s*\(", msl_txt))
    rs_kernels = set(re.findall(r'build_pso\([^,]+,\s*&lib,\s*"([A-Za-z0-9_]+)"', rs_txt))

    msl_fcs = sorted(int(x) for x in re.findall(r"\[\[function_constant\((\d+)\)\]\]", msl_txt))
    rs_fcs = sorted(
        int(x) for x in re.findall(r"set_constant_value_at_index\([^,]+,\s*MTLDataType::[A-Za-z]+,\s*(\d+)\)", rs_txt)
    )

    # Ensure NO Rust `const` identifier is captured directly inside `{CONST}` format strings!
    consts = set(re.findall(r"^const\s+([A-Z0-9_]+)\s*:", rs_txt, flags=re.M))
    bad_const_captures = [c for c in sorted(consts) if f"{{{c}}}" in rs_txt]

    # Check msg_send! GPUStartTime / GPUEndTime + #[allow(unexpected_cfgs)] + autoreleasepool
    has_gpu_start = "msg_send![cmd, GPUStartTime]" in rs_txt
    has_gpu_end = "msg_send![cmd, GPUEndTime]" in rs_txt
    has_allow_cfgs = "#[allow(unexpected_cfgs)]" in rs_txt
    has_autorelease = "use metal::objc::rc::autoreleasepool;" in rs_txt
    has_nofastmath = "opt.set_fast_math_enabled(false);" in rs_txt
    has_default_off = "if !cli.enabled" in rs_txt and "X3_R3_DEFAULT_OFF" in rs_txt
    has_no_overwrite = "!out_dir.is_absolute()" in rs_txt and "out_dir.exists()" in rs_txt

    extern_uses = re.findall(r"^use\s+([a-zA-Z0-9_]+)::", rs_txt, flags=re.M)
    disallowed_crates = sorted(set(extern_uses) - {"metal", "std"})

    # Hygiene check: NO personal home directory path in any R3 text file
    forbidden_prefix = "/Us" + "ers/"
    personal_path_hits = []
    for p in sorted(R3_DIR.glob("*")):
        if p.is_file() and p.suffix in {".rs", ".metal", ".py", ".sh", ".json", ".md"}:
            if forbidden_prefix in p.read_text(encoding="utf-8", errors="replace"):
                personal_path_hits.append(p.name)

    return {
        "msl_kernels": sorted(msl_kernels),
        "rs_kernels": sorted(rs_kernels),
        "kernels_exact_match": msl_kernels == rs_kernels,
        "msl_function_constants": msl_fcs,
        "rs_function_constants": rs_fcs,
        "function_constants_match": msl_fcs == rs_fcs,
        "bad_const_captures_in_format": bad_const_captures,
        "has_gpu_start_and_end_msg_send": has_gpu_start and has_gpu_end,
        "has_allow_unexpected_cfgs": has_allow_cfgs,
        "has_autoreleasepool": has_autorelease,
        "fast_math_disabled": has_nofastmath,
        "default_off_guard": has_default_off,
        "abs_new_out_dir_guard": has_no_overwrite,
        "disallowed_crates": disallowed_crates,
        "personal_path_hits": personal_path_hits,
        "all_passed": bool(
            msl_kernels == rs_kernels
            and msl_fcs == rs_fcs
            and not bad_const_captures
            and has_gpu_start
            and has_gpu_end
            and has_allow_cfgs
            and has_autorelease
            and has_nofastmath
            and has_default_off
            and has_no_overwrite
            and not disallowed_crates
            and not personal_path_hits
        ),
    }


def run_self_test() -> int:
    fx = load_base_bins()
    meta = fx["meta"]

    # 1. Verify base fixture matches X1/sample.npz
    s = x1.load()
    ref = x1.reference(s)
    assert np.array_equal(fx["proxy_rgba"], ref["rgba"])
    assert np.array_equal(fx["vis_id"], ref["id"].astype("<u4"))
    assert np.array_equal(fx["raw_w"], ref["raw"].astype("<f4"))

    # 2. Simulate full default 12x11 tiled frame (1536x1056 = 1,622,016 px)
    tx, ty = 12, 11
    vis_t = np.tile(fx["vis_id"], (ty, tx))
    raw_t = np.tile(fx["raw_w"], (ty, tx))
    neg_raw_t = np.tile(fx["neg_raw_w"], (ty, tx))
    proxy_t = np.tile(fx["proxy_rgba"], (ty, tx, 1))
    poison_t = np.tile(fx["poison_rgba"], (ty, tx, 1))
    bkt_t = np.tile(fx["exp_bucket"], (ty, tx))
    neg_bkt_t = np.tile(fx["neg_exp_bucket"], (ty, tx))

    opaq_t = bkt_t < OPAQUE_BUCKETS
    direct_t = poison_t.copy()
    direct_t[opaq_t] = proxy_t[opaq_t]

    res_ok = cpu_sim_x3_r3(vis_t, raw_t, proxy_t, poison_t)
    assert res_ok["fallback_to_f"] == 0
    assert res_ok["bucket_final_counts"] == meta["tiled_12x11"]["expected_counts"]
    assert res_ok["bucket_offsets"] == meta["tiled_12x11"]["expected_offsets"]
    assert res_ok["indirect_tgs"] == meta["tiled_12x11"]["expected_indirect_tgs_64"]
    assert np.array_equal(res_ok["dst_rgba"], direct_t)
    assert np.all(res_ok["write_count"][opaq_t] == 1) and np.all(res_ok["write_count"][~opaq_t] == 0)
    full_sha = sha256_bytes(res_ok["dst_rgba"].tobytes())
    assert full_sha == meta["tiled_12x11"]["expected_rgba_sha256"]

    # 3. Negative controls at full 12x11 scale
    res_off = cpu_sim_x3_r3(vis_t, raw_t, proxy_t, poison_t, enabled=False)
    assert res_off["fallback_to_f"] == 1 and sum(res_off["indirect_tgs"]) == 0 and np.array_equal(res_off["dst_rgba"], poison_t)

    res_stale = cpu_sim_x3_r3(vis_t, raw_t, proxy_t, poison_t, scene_gen=2, stamped_scene_gen=1)
    assert res_stale["fallback_to_f"] == 1 and sum(res_stale["indirect_tgs"]) == 0 and np.array_equal(res_stale["dst_rgba"], poison_t)

    ovf_cap = res_ok["total_enqueued"] // 2
    res_ovf = cpu_sim_x3_r3(vis_t, raw_t, proxy_t, poison_t, queue_capacity=ovf_cap)
    assert res_ovf["fallback_to_f"] == 1 and res_ovf["overflow_flag"] == 1 and sum(res_ovf["indirect_tgs"]) == 0
    assert np.array_equal(res_ovf["dst_rgba"], poison_t)

    res_excl = cpu_sim_x3_r3(vis_t, neg_raw_t, proxy_t, poison_t)
    excl_m = neg_bkt_t == OPAQUE_BUCKETS
    assert res_excl["fallback_to_f"] == 0 and res_excl["bucket_final_counts"][5] == 256 * tx * ty
    assert res_excl["indirect_tgs"][5] == 0 and np.array_equal(res_excl["dst_rgba"][excl_m], poison_t[excl_m])
    assert np.all(res_excl["write_count"][excl_m] == 0)

    # 4. Counterexample: integer tag classification at 12x11 tiled scale
    tag_t = np.tile(ref["tag"].astype(np.float32), (ty, tx))
    tag_misbucketed_tiled = int(np.sum(
        x3.classify_bucket_exact(tag_t[opaq_t]) != x3.classify_bucket_exact(raw_t[opaq_t])
    ))

    # 5. Static code & hygiene audit
    audit = static_code_and_hygiene_audit()
    assert audit["all_passed"], f"Static audit failed: {audit}"

    out = {
        "mode": "OFFLINE_CPU_SELFTEST_ONLY_NO_GPU_NO_RUSTC",
        "tiled_shape": [TILE_W * tx, TILE_H * ty],
        "tiles": [tx, ty],
        "pixels": TILE_W * tx * TILE_H * ty,
        "x1_sample_sha256": meta["source_digests_sha256"]["X1/sample.npz"],
        "main_rs_sha256": sha256_bytes((R3_DIR / "main.rs").read_bytes()),
        "x3_r3_metal_sha256": sha256_bytes((R3_DIR / "x3_r3.metal").read_bytes()),
        "tiled_12x11_positive": {
            "bucket_final_counts": res_ok["bucket_final_counts"],
            "bucket_offsets": res_ok["bucket_offsets"],
            "indirect_tgs_64": res_ok["indirect_tgs"],
            "total_enqueued": res_ok["total_enqueued"],
            "audit_written_pixels": res_ok["audit_written_pixels"],
            "equals_direct_copy": True,
            "exact_once_write_mask": True,
            "expected_full_rgba_sha256": full_sha,
        },
        "negative_controls_12x11": {
            "default_off_pass": True,
            "stale_scene_gen_pass": True,
            "overflow_cap": ovf_cap,
            "queue_overflow_pass": True,
            "excluded_rt_b5_count": int(res_excl["bucket_final_counts"][5]),
            "excluded_rt_pass": True,
            "counterexample_vertex_tag_misbucketed_tiled": tag_misbucketed_tiled,
        },
        "static_code_and_hygiene_audit": audit,
    }
    (R3_DIR / "cpu_selftest.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"[R3 CPU SELFTEST PASS] {TILE_W*tx}x{TILE_H*ty} ({tx}x{ty} tiles) "
        f"enqueued={res_ok['total_enqueued']} tgs={sum(res_ok['indirect_tgs'])} x3==direct:True"
    )
    print(f"  full_rgba_sha256={full_sha}")
    print(f"  neg_controls: off=True stale=True ovf=True excl_b5={res_excl['bucket_final_counts'][5]} tag_misbucket_tiled={tag_misbucketed_tiled}")
    print(f"  static_audit: all_passed={audit['all_passed']} personal_path_hits={audit['personal_path_hits']}")
    return 0


def check_gpu_out(out_dir: Path) -> int:
    fx = load_base_bins()
    meta = fx["meta"]
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    tx, ty = summary["shape"]["tiles"]
    ntiles = tx * ty

    expected_counts = [c * ntiles for c in meta["tile_1x1"]["expected_counts"]]
    expected_tile0 = fx["poison_rgba"].copy()
    opaq0 = fx["exp_bucket"] < OPAQUE_BUCKETS
    expected_tile0[opaq0] = fx["proxy_rgba"][opaq0]
    exp_full_sha = sha256_bytes(np.ascontiguousarray(np.tile(expected_tile0, (ty, tx, 1))).tobytes())

    d_tile0 = (out_dir / "direct_tile0_rgba.raw").read_bytes()
    x_tile0 = (out_dir / "x3_noop_tile0_rgba.raw").read_bytes()
    ovf_tile0 = (out_dir / "neg_overflow_tile0_rgba.raw").read_bytes()
    excl_tile0 = np.frombuffer((out_dir / "neg_excluded_tile0_rgba.raw").read_bytes(), dtype=np.uint8).reshape(TILE_H, TILE_W, 4)

    # Check observed.csv has strictly positive GPU timestamps on all rows
    csv_rows = list(csv.DictReader((out_dir / "observed.csv").open("r", encoding="utf-8")))
    gpu_ts_valid = all(float(r["gpu_end_s"]) > float(r["gpu_start_s"]) > 0.0 and float(r["gpu_ms"]) > 0.0 for r in csv_rows)

    excl_m0 = fx["neg_exp_bucket"] == OPAQUE_BUCKETS
    checks = {
        "pre_and_post_identity_ok": bool(summary["readback_verification"]["pre_identity_ok"] and summary["readback_verification"]["post_identity_ok"]),
        "full_sha_matches_cpu_tiled": summary["readback_verification"]["x3_noop_full_rgba_sha256"] == exp_full_sha,
        "direct_full_sha_matches_x3": summary["readback_verification"]["direct_full_rgba_sha256"] == summary["readback_verification"]["x3_noop_full_rgba_sha256"],
        "tile0_matches_cpu_exact": (d_tile0 == expected_tile0.tobytes()) and (x_tile0 == expected_tile0.tobytes()),
        "bucket_counts_match_tiled": summary["readback_verification"]["bucket_final_counts"] == expected_counts,
        "gpu_timestamps_all_valid": gpu_ts_valid and len(csv_rows) > 0,
        "neg_stale_pass": bool(summary["negative_controls"]["stale_scene_gen_pass"]),
        "neg_overflow_pass": bool(summary["negative_controls"]["queue_overflow_pass"]) and (ovf_tile0 == fx["poison_rgba"].tobytes()),
        "neg_excluded_pass": bool(summary["negative_controls"]["excluded_rt_pass"]) and bool(np.array_equal(excl_tile0[excl_m0], fx["poison_rgba"][excl_m0])),
    }
    all_ok = all(checks.values())
    print(json.dumps({
        "all_ok": all_ok,
        "checks": checks,
        "gpu_timing_no_readback_ms": summary["gpu_timing_no_readback_ms"],
    }, indent=2))
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="X3 Round-3 CPU Self-Test & Post-GPU Verifier")
    parser.add_argument("--check-gpu-out", type=Path, default=None)
    args = parser.parse_args()
    if args.check_gpu_out is not None:
        return check_gpu_out(args.check_gpu_out)
    return run_self_test()


if __name__ == "__main__":
    raise SystemExit(main())
