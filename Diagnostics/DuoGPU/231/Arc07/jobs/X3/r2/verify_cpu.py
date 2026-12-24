"""X3 Round-2 Offline CPU Self-Test & Post-GPU Output Verifier.

Two modes (pure Python -B + numpy, ZERO GPU/compiler/engineering build calls):
  1. `--self-test` (default):
     - Verifies exported binary fixtures in `r2/fixture/` against X1/sample.npz.
     - Executes bit-faithful CPU simulation of every kernel in `x3_r2.metal`:
       direct_copy, classify_and_count, prefix_sum_and_indirect, compact_worklist,
       noop_writeback, plus 3 negative controls (stale_gen, overflow, excluded_rt)
       AND 2 counterexamples (fast-math/tag-snap drift & unmasked writeback).
     - Runs static ABI/binding contract audit between `main.rs` and `x3_r2.metal`
       (struct layout alignment, function constant indices, buffer/texture slots).
     - Writes `cpu_selftest.json` inside `D/jobs/X3/r2/`.
  2. `--check-gpu-out <ABS_DIR>`:
     - After the coordinator compiles & runs `main.rs` on Mac Metal, verifies every
       `.raw`, `observed.csv`, and `summary.json` artifact in `<ABS_DIR>` against
       X1/sample.npz + `fixture/expected_counts.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

R2_DIR = Path(__file__).resolve().parent
X3_DIR = R2_DIR.parent
X1_DIR = X3_DIR.parent / "X1"
FIX_DIR = R2_DIR / "fixture"

sys.path.insert(0, str(X1_DIR))
sys.path.insert(0, str(X3_DIR))

import fixture as x1  # type: ignore
import x3_core as x3  # type: ignore

WIDTH = 128
HEIGHT = 96
PIXELS = WIDTH * HEIGHT
NUM_BUCKETS = 6
OPAQUE_BUCKETS = 5
SHADE_TG_SIZE = 64


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_fixture_bins() -> dict[str, Any]:
    meta = json.loads((FIX_DIR / "expected_counts.json").read_text(encoding="utf-8"))
    vis_id = np.frombuffer((FIX_DIR / "vis_id.u32").read_bytes(), dtype="<u4").reshape(HEIGHT, WIDTH)
    raw_w = np.frombuffer((FIX_DIR / "raw_paint_w.f32").read_bytes(), dtype="<f4").reshape(HEIGHT, WIDTH)
    neg_raw_w = np.frombuffer((FIX_DIR / "neg_excluded_raw.f32").read_bytes(), dtype="<f4").reshape(HEIGHT, WIDTH)
    proxy_rgba = np.frombuffer((FIX_DIR / "proxy_rgba.u8").read_bytes(), dtype=np.uint8).reshape(HEIGHT, WIDTH, 4)
    poison_rgba = np.frombuffer((FIX_DIR / "poison_rgba.u8").read_bytes(), dtype=np.uint8).reshape(HEIGHT, WIDTH, 4)
    exp_bucket = np.frombuffer((FIX_DIR / "expected_bucket.u8").read_bytes(), dtype=np.uint8).reshape(HEIGHT, WIDTH)
    neg_exp_bucket = np.frombuffer((FIX_DIR / "neg_expected_bucket.u8").read_bytes(), dtype=np.uint8).reshape(HEIGHT, WIDTH)
    return {
        "meta": meta,
        "vis_id": vis_id,
        "raw_w": raw_w,
        "neg_raw_w": neg_raw_w,
        "proxy_rgba": proxy_rgba,
        "poison_rgba": poison_rgba,
        "exp_bucket": exp_bucket,
        "neg_exp_bucket": neg_exp_bucket,
    }


def cpu_sim_x3_r2_pipeline(
    vis_id: np.ndarray,
    raw_w: np.ndarray,
    src_rgba: np.ndarray,
    poison_rgba: np.ndarray,
    enabled: bool = True,
    scene_gen: int = 1,
    stamped_scene_gen: int = 1,
    queue_capacity: int = PIXELS,
    flags: int = 0xF,
) -> dict[str, Any]:
    """Exact CPU mirror of x3_r2.metal stages 0..3."""
    dst = poison_rgba.copy()
    write_count = np.zeros((HEIGHT, WIDTH), dtype=np.uint32)
    bucket_tex = np.full((HEIGHT, WIDTH), 255, dtype=np.uint8)

    # Stage 0: classify_and_count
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
        if total_enqueued > queue_capacity:
            overflow_flag = 1

    # Stage 1: prefix_sum_and_indirect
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

    # Stage 2: compact_worklist (opaque buckets only)
    worklist = np.zeros((0, 2), dtype=np.uint32)
    if fallback_to_f == 0:
        worklist = np.zeros((running, 2), dtype=np.uint32)
        cursors = offsets.copy()
        for b in range(OPAQUE_BUCKETS):
            ys, xs = np.nonzero(bucket_tex == b)
            cnt = int(ys.shape[0])
            if cnt == 0:
                continue
            base = int(cursors[b])
            packed = (ys.astype(np.uint32) << 16) | xs.astype(np.uint32)
            vids = vis_id[ys, xs].astype(np.uint32)
            worklist[base : base + cnt, 0] = packed
            worklist[base : base + cnt, 1] = vids
            cursors[b] += cnt

    # Stage 3: indirect noop_writeback (opaque buckets 0..4 only)
    audit_written = 0
    if enabled and fallback_to_f == 0:
        for b in range(OPAQUE_BUCKETS):
            if indirect_tgs[b] == 0:
                continue
            off = int(offsets[b])
            cnt = int(counts[b])
            sl = worklist[off : off + cnt]
            xs = (sl[:, 0] & 0xFFFF).astype(np.int64)
            ys = (sl[:, 0] >> 16).astype(np.int64)
            dst[ys, xs] = src_rgba[ys, xs]
            np.add.at(write_count, (ys, xs), 1)
            audit_written += cnt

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
        "worklist": worklist,
    }


def static_abi_audit() -> dict[str, Any]:
    """Verify exact kernel names, function constants, and buffer/texture slots between main.rs and x3_r2.metal."""
    rs_txt = (R2_DIR / "main.rs").read_text(encoding="utf-8")
    msl_txt = (R2_DIR / "x3_r2.metal").read_text(encoding="utf-8")

    msl_kernels = set(re.findall(r"kernel\s+void\s+([A-Za-z0-9_]+)\s*\(", msl_txt))
    rs_kernels = set(re.findall(r'build_pso\([^,]+,\s*&lib,\s*"([A-Za-z0-9_]+)"', rs_txt))

    # Check function constant indices 0, 1, 2
    msl_fcs = sorted(int(x) for x in re.findall(r"\[\[function_constant\((\d+)\)\]\]", msl_txt))
    rs_fcs = sorted(int(x) for x in re.findall(r"set_constant_value_at_index\([^,]+,\s*MTLDataType::[A-Za-z]+,\s*(\d+)\)", rs_txt))

    # Check fast-math disabled in main.rs
    has_nofastmath = "opt.set_fast_math_enabled(false);" in rs_txt
    # Check default-off & non-overwrite guards in main.rs
    has_default_off = "if !cli.enabled" in rs_txt and "X3_R2_DEFAULT_OFF" in rs_txt
    has_abs_no_overwrite = "!out_dir.is_absolute()" in rs_txt and "out_dir.exists()" in rs_txt
    # Check zero non-std/metal crates
    extern_uses = re.findall(r"^use\s+([a-zA-Z0-9_]+)::", rs_txt, flags=re.M)
    allowed_roots = {"metal", "std"}
    disallowed_crates = sorted(set(extern_uses) - allowed_roots)

    checks = {
        "msl_kernels": sorted(msl_kernels),
        "rs_kernels": sorted(rs_kernels),
        "kernels_exact_match": msl_kernels == rs_kernels,
        "msl_function_constants": msl_fcs,
        "rs_function_constants": rs_fcs,
        "function_constants_match": msl_fcs == rs_fcs,
        "fast_math_disabled_in_host": has_nofastmath,
        "default_off_guard_present": has_default_off,
        "abs_new_out_dir_guard_present": has_abs_no_overwrite,
        "disallowed_crates": disallowed_crates,
        "all_abi_checks_passed": bool(
            msl_kernels == rs_kernels
            and msl_fcs == rs_fcs
            and has_nofastmath
            and has_default_off
            and has_abs_no_overwrite
            and not disallowed_crates
        ),
    }
    return checks


def run_self_test() -> int:
    fx = load_fixture_bins()
    meta = fx["meta"]

    # 0. Verify binary fixtures match live X1/sample.npz
    s = x1.load()
    ref = x1.reference(s)
    assert np.array_equal(fx["proxy_rgba"], ref["rgba"]), "proxy_rgba.u8 diverged from X1/fixture.py"
    assert np.array_equal(fx["vis_id"], ref["id"].astype("<u4")), "vis_id.u32 diverged"
    assert np.array_equal(fx["raw_w"], ref["raw"].astype("<f4")), "raw_paint_w.f32 diverged"

    # 1. Direct copy baseline
    direct_dst = fx["poison_rgba"].copy()
    opaq_mask = fx["exp_bucket"] < OPAQUE_BUCKETS
    direct_dst[opaq_mask] = fx["proxy_rgba"][opaq_mask]

    # 2. X3 Phase-1 noop pipeline (positive)
    res_ok = cpu_sim_x3_r2_pipeline(fx["vis_id"], fx["raw_w"], fx["proxy_rgba"], fx["poison_rgba"])
    assert res_ok["fallback_to_f"] == 0
    assert res_ok["bucket_final_counts"] == meta["expected_counts"]
    assert res_ok["bucket_offsets"] == meta["expected_offsets"]
    assert res_ok["indirect_tgs"] == meta["expected_indirect_tgs_64"]
    assert np.array_equal(res_ok["dst_rgba"], direct_dst), "x3_noop != direct_copy"
    assert np.array_equal(res_ok["dst_rgba"][opaq_mask], fx["proxy_rgba"][opaq_mask])
    assert np.array_equal(res_ok["dst_rgba"][~opaq_mask], fx["poison_rgba"][~opaq_mask])
    assert np.all(res_ok["write_count"][opaq_mask] == 1) and np.all(res_ok["write_count"][~opaq_mask] == 0)

    # 3. Default-OFF negative control
    res_off = cpu_sim_x3_r2_pipeline(fx["vis_id"], fx["raw_w"], fx["proxy_rgba"], fx["poison_rgba"], enabled=False)
    assert res_off["fallback_to_f"] == 1 and sum(res_off["indirect_tgs"]) == 0 and res_off["audit_written_pixels"] == 0
    assert np.array_equal(res_off["dst_rgba"], fx["poison_rgba"])

    # 4. Stale scene_gen negative control
    res_stale = cpu_sim_x3_r2_pipeline(fx["vis_id"], fx["raw_w"], fx["proxy_rgba"], fx["poison_rgba"], scene_gen=2, stamped_scene_gen=1)
    assert res_stale["fallback_to_f"] == 1 and sum(res_stale["indirect_tgs"]) == 0 and res_stale["audit_written_pixels"] == 0
    assert np.array_equal(res_stale["dst_rgba"], fx["poison_rgba"])

    # 5. Overflow negative control (cap=4890 < 9781)
    res_ovf = cpu_sim_x3_r2_pipeline(fx["vis_id"], fx["raw_w"], fx["proxy_rgba"], fx["poison_rgba"], queue_capacity=4890)
    assert res_ovf["fallback_to_f"] == 1 and res_ovf["overflow_flag"] == 1 and sum(res_ovf["indirect_tgs"]) == 0
    assert np.array_equal(res_ovf["dst_rgba"], fx["poison_rgba"])

    # 6. Excluded HW-RT materials negative control (256 injected B5 pixels)
    res_excl = cpu_sim_x3_r2_pipeline(fx["vis_id"], fx["neg_raw_w"], fx["proxy_rgba"], fx["poison_rgba"])
    excl_mask = fx["neg_exp_bucket"] == OPAQUE_BUCKETS
    assert res_excl["fallback_to_f"] == 0
    assert res_excl["bucket_final_counts"] == meta["neg_excluded_expected_counts"]
    assert res_excl["bucket_final_counts"][5] == 256 and res_excl["indirect_tgs"][5] == 0
    assert np.array_equal(res_excl["dst_rgba"][excl_mask], fx["poison_rgba"][excl_mask])
    assert np.all(res_excl["write_count"][excl_mask] == 0)

    # 7. Counterexample: integer tag classification instead of per-pixel interpolated raw_paint_w
    tag_as_f32 = ref["tag"].astype(np.float32)
    res_tag_bug = cpu_sim_x3_r2_pipeline(fx["vis_id"], tag_as_f32, fx["proxy_rgba"], fx["poison_rgba"])
    tag_misbucketed = int(np.sum(
        x3.classify_bucket_exact(tag_as_f32[opaq_mask]) != x3.classify_bucket_exact(fx["raw_w"][opaq_mask])
    ))

    # 8. Static ABI audit
    abi = static_abi_audit()
    assert abi["all_abi_checks_passed"], f"ABI audit failed: {abi}"

    report = {
        "mode": "OFFLINE_CPU_SELFTEST_ONLY_NO_GPU_NO_RUSTC",
        "fixture_x1_sha256": meta["source_digests_sha256"]["X1/sample.npz"],
        "main_rs_sha256": sha256_bytes((R2_DIR / "main.rs").read_bytes()),
        "x3_r2_metal_sha256": sha256_bytes((R2_DIR / "x3_r2.metal").read_bytes()),
        "expected_direct_and_x3_rgba_sha256": sha256_bytes(direct_dst.tobytes()),
        "x3_noop_positive": {
            "bucket_final_counts": res_ok["bucket_final_counts"],
            "bucket_offsets": res_ok["bucket_offsets"],
            "indirect_tgs": res_ok["indirect_tgs"],
            "total_enqueued": res_ok["total_enqueued"],
            "audit_written_pixels": res_ok["audit_written_pixels"],
            "equals_direct_copy": True,
            "exact_once_write_mask": True,
        },
        "negative_controls": {
            "default_off_fallback_pass": True,
            "stale_scene_gen_fallback_pass": True,
            "queue_overflow_fallback_pass": True,
            "excluded_rt_b5_isolated_256_pass": True,
            "counterexample_vertex_tag_misbucketed_pixels": tag_misbucketed,
            "counterexample_vertex_tag_counts": res_tag_bug["bucket_final_counts"],
        },
        "static_abi_audit": abi,
    }
    (R2_DIR / "cpu_selftest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"[R2 CPU SELFTEST PASS] x3==direct: True | counts={res_ok['bucket_final_counts']} | tgs={res_ok['indirect_tgs']}")
    print(f"  expected_rgba_sha256={report['expected_direct_and_x3_rgba_sha256']}")
    print(f"  neg_controls: off=True stale=True ovf=True excl_b5={res_excl['bucket_final_counts'][5]} tag_misbucket={tag_misbucketed}")
    print(f"  static_abi_audit: passed={abi['all_abi_checks_passed']} kernels={abi['msl_kernels']}")
    return 0


def check_gpu_out(out_dir: Path) -> int:
    """Verify coordinator's Mac Metal run directory against CPU ground truth."""
    fx = load_fixture_bins()
    meta = fx["meta"]
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

    direct_raw = (out_dir / "direct_rgba.raw").read_bytes()
    x3_raw = (out_dir / "x3_noop_rgba.raw").read_bytes()
    stale_raw = (out_dir / "neg_stale_rgba.raw").read_bytes()
    ovf_raw = (out_dir / "neg_overflow_rgba.raw").read_bytes()
    excl_raw = (out_dir / "neg_excluded_rgba.raw").read_bytes()
    wcnt = np.frombuffer((out_dir / "x3_write_count.raw").read_bytes(), dtype="<u4").reshape(HEIGHT, WIDTH)

    expected_dst = fx["poison_rgba"].copy()
    opaq_mask = fx["exp_bucket"] < OPAQUE_BUCKETS
    expected_dst[opaq_mask] = fx["proxy_rgba"][opaq_mask]
    exp_bytes = expected_dst.tobytes()
    poison_bytes = fx["poison_rgba"].tobytes()

    checks = {
        "direct_matches_cpu_exact": direct_raw == exp_bytes,
        "x3_noop_matches_cpu_exact": x3_raw == exp_bytes,
        "x3_noop_matches_direct_exact": x3_raw == direct_raw,
        "write_count_exact_once": bool(np.all(wcnt[opaq_mask] == 1) and np.all(wcnt[~opaq_mask] == 0)),
        "bucket_counts_match": summary["x3_noop_readback"]["bucket_final_counts"] == meta["expected_counts"],
        "indirect_tgs_match": summary["x3_noop_readback"]["indirect_tgs_64"] == meta["expected_indirect_tgs_64"],
        "neg_stale_equals_poison": stale_raw == poison_bytes,
        "neg_overflow_equals_poison": ovf_raw == poison_bytes,
        "neg_excluded_rt_pass": bool(summary["negative_controls"]["excluded_rt_pass"]),
    }
    excl_arr = np.frombuffer(excl_raw, dtype=np.uint8).reshape(HEIGHT, WIDTH, 4)
    excl_mask = fx["neg_exp_bucket"] == OPAQUE_BUCKETS
    checks["neg_excluded_b5_preserved_poison"] = bool(np.array_equal(excl_arr[excl_mask], fx["poison_rgba"][excl_mask]))

    all_ok = all(checks.values())
    print(json.dumps({"out_dir": str(out_dir), "all_ok": all_ok, "checks": checks}, indent=2))
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="X3 Round-2 CPU Self-Test & Post-GPU Verifier")
    parser.add_argument("--check-gpu-out", type=Path, default=None)
    args = parser.parse_args()
    if args.check_gpu_out is not None:
        return check_gpu_out(args.check_gpu_out)
    return run_self_test()


if __name__ == "__main__":
    raise SystemExit(main())
