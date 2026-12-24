#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="$(cd "$(dirname "$0")" && pwd)"
X3_DIR="$(dirname "$OUT_DIR")"
mkdir -p "$OUT_DIR/tmp" "$OUT_DIR/logs" "$OUT_DIR/air" "$OUT_DIR/metallib" "$OUT_DIR/ll"
export TMPDIR="$OUT_DIR/tmp"
export PYTHONDONTWRITEBYTECODE=1

SDK_PATH="$(xcrun --sdk iphoneos --show-sdk-path)"
SDK_VER="$(xcrun --sdk iphoneos --show-sdk-version)"
SDK_BUILD="$(xcrun --sdk iphoneos --show-sdk-build-version)"
METAL_VER="$(xcrun --sdk iphoneos metal --version | tr '\n' ' ')"
METAL_BIN_DIR="$(dirname "$(xcrun --sdk iphoneos --find metal)")"

echo "SDK=$SDK_VER ($SDK_BUILD) | $METAL_VER"

run_case() {
    local id="$1"
    local src="$2"
    local ios_ver="$3"
    local extra_flags="$4"
    local expect_ok="$5"

    local tag="${id}_ios${ios_ver}"
    local air="$OUT_DIR/air/${tag}.air"
    local lib="$OUT_DIR/metallib/${tag}.metallib"
    local ll="$OUT_DIR/ll/${tag}.ll"
    local log="$OUT_DIR/logs/${tag}.log"
    local nm_log="$OUT_DIR/logs/${tag}.nm.txt"
    local val_log="$OUT_DIR/logs/${tag}.validate.txt"

    rm -f "$air" "$lib" "$ll" "$log" "$nm_log" "$val_log"

    local rc=0
    # Compile to AIR
    # shellcheck disable=SC2086
    xcrun --sdk iphoneos metal -c -mios-version-min="$ios_ver" -O2 $extra_flags "$src" -o "$air" >"$log" 2>&1 || rc=$?

    local lib_rc=-1
    local val_rc=-1
    local ll_rc=-1
    if [[ $rc -eq 0 ]]; then
        # Emit readable pre-specialization L2 LLVM/AIR text
        # shellcheck disable=SC2086
        xcrun --sdk iphoneos metal -S -emit-llvm -mios-version-min="$ios_ver" -O2 $extra_flags "$src" -o "$ll" >/dev/null 2>&1 || ll_rc=$?
        [[ $ll_rc -eq -1 ]] && ll_rc=0

        # Link metallib
        lib_rc=0
        xcrun --sdk iphoneos metallib "$air" -o "$lib" >>"$log" 2>&1 || lib_rc=$?

        # Readback symbol table & validate metallib
        "$METAL_BIN_DIR/metal-nm" "$air" >"$nm_log" 2>&1 || true
        val_rc=0
        "$METAL_BIN_DIR/metal-validate" "$lib" >"$val_log" 2>&1 || val_rc=$?
    fi

    echo "CASE $tag expect_ok=$expect_ok compile_rc=$rc lib_rc=$lib_rc ll_rc=$ll_rc val_rc=$val_rc"
}

for ver in 17.0 "$SDK_VER"; do
    # 1. Untouched original prototype (default Metal fast-math)
    run_case "orig_x3_v1" "$X3_DIR/x3_prototype.metal" "$ver" "" 1
    # 2a. Fixed v2 prototype (default Metal fast-math, strict -Wall -Werror)
    run_case "fixed_x3_v2_fastmath" "$OUT_DIR/x3_prototype_v2.metal" "$ver" "-Wall -Werror" 1
    # 2b. Fixed v2 prototype (IEEE-strict -fno-fast-math to prevent bc/w -> bc*rcp(w) ULP drift!)
    run_case "fixed_x3_v2_nofastmath" "$OUT_DIR/x3_prototype_v2.metal" "$ver" "-fno-fast-math -Wall -Werror" 1
    # 3. Negative controls
    run_case "neg01_dfdx_compute" "$OUT_DIR/neg_01_compute_dfdx_illegal.metal" "$ver" "-Wall" 0
    run_case "neg02_simd_shuffle" "$OUT_DIR/neg_02_compacted_simd_shuffle_grad.metal" "$ver" "-Wall -Werror" 1
    run_case "neg03a_const_atomic_load" "$OUT_DIR/neg_03a_illegal_const_atomic.metal" "$ver" "-Wall" 1
    run_case "neg03b_unguarded_wb" "$OUT_DIR/neg_03b_unguarded_writeback.metal" "$ver" "-Wall -Werror" 1
    run_case "neg03c_readonly_tex_write" "$OUT_DIR/neg_03c_readonly_texture_write.metal" "$ver" "-Wall" 0
done

# Summarize all compile outputs into compile_matrix.json
python3 -B - "$OUT_DIR" "$SDK_PATH" "$SDK_VER" "$SDK_BUILD" "$METAL_VER" <<'PY'
import hashlib, json, re, sys
from pathlib import Path

out_dir, sdk_path, sdk_ver, sdk_build, metal_ver = sys.argv[1:6]
out_dir = Path(out_dir)

def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None

cases = [
    ("orig_x3_v1", out_dir.parent / "x3_prototype.metal", True, ""),
    ("fixed_x3_v2_fastmath", out_dir / "x3_prototype_v2.metal", True, "-Wall -Werror"),
    ("fixed_x3_v2_nofastmath", out_dir / "x3_prototype_v2.metal", True, "-fno-fast-math -Wall -Werror"),
    ("neg01_dfdx_compute", out_dir / "neg_01_compute_dfdx_illegal.metal", False, "-Wall"),
    ("neg02_simd_shuffle", out_dir / "neg_02_compacted_simd_shuffle_grad.metal", True, "-Wall -Werror"),
    ("neg03a_const_atomic_load", out_dir / "neg_03a_illegal_const_atomic.metal", True, "-Wall"),
    ("neg03b_unguarded_wb", out_dir / "neg_03b_unguarded_writeback.metal", True, "-Wall -Werror"),
    ("neg03c_readonly_tex_write", out_dir / "neg_03c_readonly_texture_write.metal", False, "-Wall"),
]

rows = []
for cid, src, expect_ok, flags in cases:
    for ver in ("17.0", sdk_ver):
        tag = f"{cid}_ios{ver}"
        air = out_dir / "air" / f"{tag}.air"
        lib = out_dir / "metallib" / f"{tag}.metallib"
        ll = out_dir / "ll" / f"{tag}.ll"
        log = out_dir / "logs" / f"{tag}.log"
        nm = out_dir / "logs" / f"{tag}.nm.txt"
        val = out_dir / "logs" / f"{tag}.validate.txt"

        log_txt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        nm_txt = nm.read_text(encoding="utf-8", errors="replace") if nm.exists() else ""
        ll_txt = ll.read_text(encoding="utf-8", errors="replace") if ll.exists() else ""

        warnings = len(re.findall(r"warning:", log_txt))
        errors = len(re.findall(r"error:", log_txt))
        kernels = re.findall(r"define void @([A-Za-z0-9_]+)\(", ll_txt)
        fconsts = re.findall(r'!"air\.function_constant"\s*,\s*i32\s+(\d+)', ll_txt)
        compiled = air.exists() and lib.exists()

        rows.append({
            "tag": tag,
            "case_id": cid,
            "ios_min": ver,
            "flags": f"-mios-version-min={ver} -O2 {flags}".strip(),
            "source_file": str(src),
            "source_sha256": sha(src),
            "expected_compile_ok": expect_ok,
            "compiled_and_linked": compiled,
            "matches_expectation": (compiled == expect_ok),
            "warnings": warnings,
            "errors": errors,
            "air_bytes": air.stat().st_size if air.exists() else 0,
            "metallib_bytes": lib.stat().st_size if lib.exists() else 0,
            "metallib_sha256": sha(lib),
            "ll_lines": len(ll_txt.splitlines()) if ll.exists() else 0,
            "exported_kernels_ll": kernels,
            "nm_symbols": [ln.strip() for ln in nm_txt.splitlines() if ln.strip()],
            "validate_output": val.read_text(encoding="utf-8", errors="replace").strip() if val.exists() else "",
            "first_diagnostic": next((ln.strip() for ln in log_txt.splitlines() if "error:" in ln or "warning:" in ln), ""),
        })

summary = {
    "toolchain": {
        "sdk_path": sdk_path,
        "sdk_version": sdk_ver,
        "sdk_build": sdk_build,
        "metal_version": metal_ver.strip(),
        "evidence_level": "L1_source_and_L2_pre_specialization_AIR_only",
        "l3_target_isa_and_l4_gpu_runtime": "UNMEASURED_OFFLINE_NO_DEVICE_NO_GPU",
    },
    "all_expectations_matched": all(r["matches_expectation"] for r in rows),
    "cases": rows,
}
(out_dir / "compile_matrix.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"[COMPILE MATRIX] all_expectations_matched={summary['all_expectations_matched']} total_cases={len(rows)}")
for r in rows:
    print(f"  {r['tag']}: ok={r['compiled_and_linked']} warn={r['warnings']} err={r['errors']} lib={r['metallib_bytes']}B kernels={len(r['exported_kernels_ll'])} diag='{r['first_diagnostic'][:90]}'")
PY
