"""Minimal, strictly SHA-256-gated experimental patch generator for T1 / N02 (C1 v4).

Baseline: frozen B (f230) bench219/F daylight.metal & clear_dusk.metal.
Arms:
  - "N02_NULL": Same-logic null control (byte-identical wall_finish_n02 copy wired ONLY
                at f1_forward:5018; landscape:6296 stays on original wall_finish).
  - "N02":      Single-variable candidate (identical to N02_NULL except moving the single
                statement `float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);`
                to immediately after the `k_2 == 42.0` early-return block and before
                `if (k_2 == 39.0)`).

AC-4 safety (v4):
  - Shared `validate_safe_out_dir()` rejects overwrites, non-empty directories, nested
    self-writes, symlinks, and APFS case-insensitive aliases BEFORE creating any
    directory or writing any byte.
  - Shared `write_text_exclusive()` uses POSIX exclusive creation (`mode="x"`), making
    file overwrite impossible even under APFS case collisions.
  - Zero destructive removal operations anywhere in the toolset.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
F_SHADERS = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F"
)

# Immutable production directories that --out-dir / --probe-cli / --test-safety may never target
IMMUTABLE_PRODUCTION_ROOTS = (
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1"),
)

FROZEN_SHA256 = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}

PASSTHROUGH_LIBS = {"hardware", "night", "nocturnal"}
VALID_ARMS = {"N02_NULL", "N02"}


# ---------- AC-4 Hardened Output Path Guard (shared across all C1 v4 scripts) ----------
def _casefold_parts(p: pathlib.Path) -> tuple[str, ...]:
    return tuple(part.casefold() for part in p.parts)


def _is_same_or_nested_casefold(cand_path: pathlib.Path, prot_path: pathlib.Path) -> bool:
    cp = _casefold_parts(cand_path)
    pp = _casefold_parts(prot_path)
    return len(cp) >= len(pp) and cp[: len(pp)] == pp


def _existing_ancestors(p: pathlib.Path) -> list[pathlib.Path]:
    """Return all existing paths from deepest existing ancestor up to filesystem root."""
    cur = p
    chain: list[pathlib.Path] = []
    # First walk up to deepest existing path
    while not os.path.lexists(cur):
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    # Then collect all existing ancestors up to root
    while True:
        if os.path.lexists(cur):
            chain.append(cur)
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return chain


def validate_safe_out_dir(
    out_dir: pathlib.Path,
    protected_roots: list[pathlib.Path] | tuple[pathlib.Path, ...] = (),
    flag_name: str = "--out-dir",
) -> pathlib.Path:
    """Validate that `out_dir` is a safe, non-aliased, new or strictly empty directory
    outside all protected roots (defeating self-write, nested self-write, symlinks,
    and APFS case-insensitive aliases) BEFORE any mkdir or file write.

    Raises ValueError on any violation without creating or modifying anything on disk.
    """
    raw = pathlib.Path(os.path.abspath(os.fspath(out_dir)))

    # 1. Never allow a symlink directly at the target path (even dangling or pointing to empty dir)
    if os.path.islink(raw):
        raise ValueError(f"{flag_name} must not be a symlink: {out_dir}")

    # 2. Check existing ancestors for broken symlinks or non-directory components
    ancestors = _existing_ancestors(raw)
    if not ancestors:
        raise ValueError(f"{flag_name} has no existing ancestor: {out_dir}")
    deepest = ancestors[0]
    if deepest != raw:
        if os.path.islink(deepest) and not os.path.exists(deepest):
            raise ValueError(f"{flag_name} traverses broken symlink: {deepest}")
        if not os.path.isdir(deepest):
            raise ValueError(f"{flag_name} ancestor is not a directory: {deepest}")

    # 3. Canonicalize deepest existing ancestor + non-existent tail via realpath
    tail_rel = raw.relative_to(deepest)
    real_deepest = pathlib.Path(os.path.realpath(deepest))
    real_target = real_deepest / tail_rel

    # Build full protected root list (script dir + caller protected dirs + immutable production roots)
    all_protected: list[pathlib.Path] = [HERE, *protected_roots, *IMMUTABLE_PRODUCTION_ROOTS]
    seen_prot: set[tuple[str, ...]] = set()
    uniq_protected: list[pathlib.Path] = []
    for pr in all_protected:
        if pr is None:
            continue
        rp = pathlib.Path(os.path.realpath(os.path.abspath(os.fspath(pr))))
        key = _casefold_parts(rp)
        if key not in seen_prot:
            seen_prot.add(key)
            uniq_protected.append(rp)

    # 4. Containment & alias checks (OS kernel inode samefile + casefolded realpath prefix)
    for prot in uniq_protected:
        # 4a. Case-insensitive realpath prefix check (catches APFS case aliases & resolved symlinks)
        if _is_same_or_nested_casefold(real_target, prot):
            raise ValueError(
                f"{flag_name} must be OUTSIDE protected directory {prot} (rejected before mkdir): {out_dir}"
            )
        # 4b. Kernel inode check across EVERY existing ancestor of raw (catches APFS case-alias
        #     prefixes and directory symlinks pointing to/into prot even when realpath retains case)
        if os.path.exists(prot):
            for anc in ancestors:
                if os.path.exists(anc):
                    try:
                        if os.path.samefile(anc, prot):
                            raise ValueError(
                                f"{flag_name} resolves inside protected directory {prot} via alias {anc} "
                                f"(rejected before mkdir): {out_dir}"
                            )
                    except OSError:
                        pass

    # 5. Refuse overwrite or non-empty target directory
    if os.path.lexists(raw) or os.path.lexists(real_target):
        check_p = real_target if os.path.lexists(real_target) else raw
        if os.path.islink(check_p) or not os.path.isdir(check_p):
            raise ValueError(f"{flag_name} already exists and is not a directory: {out_dir}")
        with os.scandir(check_p) as it:
            first_entry = next(it, None)
            if first_entry is not None:
                raise ValueError(
                    f"{flag_name} must be EMPTY (refusing overwrite; found {first_entry.name!r}): {out_dir}"
                )

    return real_target


def ensure_empty_out_dir(validated_dir: pathlib.Path) -> pathlib.Path:
    """Create validated_dir only if absent (exist_ok=False when creating) and confirm empty."""
    if not os.path.exists(validated_dir):
        os.makedirs(validated_dir, exist_ok=False)
    else:
        with os.scandir(validated_dir) as it:
            if next(it, None) is not None:
                raise ValueError(f"Output directory became non-empty before write: {validated_dir}")
    return validated_dir


def write_text_exclusive(path: pathlib.Path, content: str) -> None:
    """Write UTF-8 text using exclusive creation (O_CREAT | O_EXCL); never overwrites."""
    with open(path, "x", encoding="utf-8") as fp:
        fp.write(content)


WALL_FINISH_ORIG = """metal::float3 wall_finish(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::float2(1.44, 0.68);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71) ? p_43.xz : metal::float2(horizontal, p_43.y);
    if ((k_2 == 43.0) || (k_2 == 44.0)) {
        metal::float2 wood = (k_2 == 44.0) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0) ? 0.208 : 0.169;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5);
        float fade_2 = 1.0 - metal::smoothstep(0.17, 0.87, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405, 0.495, offset_3);
        float bevel = 1.0 - metal::smoothstep(0.013, 0.061, metal::abs(offset_3 - 0.376));
        float _e62 = noise(wood * metal::float2(45.0, 1.73), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5;
        float _e72 = noise(metal::float2(metal::floor(row) * 7.1, wood.y * 0.2), noise_tex, repeat_samp);
        float board = _e72 - 0.5;
        float _e79 = noise(wood * metal::float2(0.94, 0.27), noise_tex, repeat_samp);
        float wear = _e79 - 0.5;
        return colour * ((1.0 + (0.094 * wear)) + (fade_2 * ((((0.15 * board) - (0.36 * gap_4)) + (0.124 * bevel)) + (0.13 * fibre))));
    }
    if (k_2 == 45.0) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999) ? ((metal::abs(n_13.x) > 0.001) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515) - 0.5);
        float fold = 1.0 - metal::smoothstep(0.01, 0.054, rib);
        float gleam = 1.0 - metal::smoothstep(0.01, 0.044, metal::abs(rib - 0.057));
        float _e136 = noise(p_43.xz * 0.13, noise_tex, repeat_samp);
        float _e143 = noise(metal::float2(metal::floor(p_43.y * 0.27), 0.32), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::float3(0.135, 0.147, 0.143), 0.24 + (0.38 * _e143));
        float _e160 = noise(p_43.xz * 0.4, noise_tex, repeat_samp);
        return patina * (((0.79 + (0.21 * _e136)) + (0.14 * _e160)) + (((0.28 * gleam) - (0.52 * fold)) * (1.0 - metal::smoothstep(0.04, 0.275, fp_7))));
    }
    if (k_2 == 42.0) {
        float fins = metal::cos(q_18.y * 29.4) * (1.0 - metal::smoothstep(0.04, 0.21, fp_7));
        return colour * (0.78 + (0.46 * fins));
    }
    if (k_2 == 39.0) {
        span_1 = metal::float2(2.7, 1.65);
    }
    if (k_2 == 40.0) {
        span_1 = metal::float2(0.356, 0.132);
    }
    if (k_2 == 41.0) {
        span_1 = metal::float2(0.84, 1.21);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0) || (k_2 == 40.0)) ? ((0.5 * metal::fract(metal::floor(y_5) * 0.5)) * 2.0) : 0.0;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::float2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::float2(0.5));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5 - local_4.x) * _e247, (0.5 - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);
    float _e269 = curb_line(seam_1, (k_2 == 40.0) ? 0.008 : 0.019, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0) ? 0.44 : -0.39;
    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);
    float variation_2 = (1.0 + (((0.31 * (_e275 - 0.5)) + (0.084 * (_e290 - 0.5))) * clarity)) + (0.12 * (_e287 - 0.5));
    return colour * (variation_2 + (lime * joint_2));
}"""

F1_FORWARD_CALL_ANCHOR = """        if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);"""

F1_FORWARD_CALL_REPL = """        if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish_n02((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);"""

LANDSCAPE_CALL_ANCHOR = """                                    if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {
                                        metal::float3 _e2387 = c_23;
                                        metal::float3 _e2388 = n_27;
                                        metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);"""


def _build_wall_finish_n02(hoist_e290: bool) -> str:
    copy = WALL_FINISH_ORIG.replace("metal::float3 wall_finish(", "metal::float3 wall_finish_n02(", 1)
    if not hoist_e290:
        return "// duo231 C1 N02_NULL (same-logic copy for f1_forward only)\n" + copy

    e290_stmt = "    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n"
    anchor_after_42 = (
        "    if (k_2 == 42.0) {\n"
        "        float fins = metal::cos(q_18.y * 29.4) * (1.0 - metal::smoothstep(0.04, 0.21, fp_7));\n"
        "        return colour * (0.78 + (0.46 * fins));\n"
        "    }\n"
        "    if (k_2 == 39.0) {\n"
    )
    anchor_after_42_hoisted = (
        "    if (k_2 == 42.0) {\n"
        "        float fins = metal::cos(q_18.y * 29.4) * (1.0 - metal::smoothstep(0.04, 0.21, fp_7));\n"
        "        return colour * (0.78 + (0.46 * fins));\n"
        "    }\n"
        + e290_stmt
        + "    if (k_2 == 39.0) {\n"
    )
    assert copy.count(e290_stmt) == 1
    assert copy.count(anchor_after_42) == 1
    hoisted = copy.replace(e290_stmt, "", 1).replace(anchor_after_42, anchor_after_42_hoisted, 1)
    return "// duo231 C1 N02 (single-variable hoist of _e290 for f1_forward only)\n" + hoisted


def transform(src: str, lib: str, arm: str = "N02") -> str:
    if not isinstance(src, str) or not src:
        raise ValueError("src must be a non-empty string")
    if not isinstance(lib, str) or not lib or "." in lib:
        raise ValueError(f"invalid library name (must be bare name without extension): {lib!r}")
    if arm not in VALID_ARMS:
        raise ValueError(f"unknown arm: {arm!r}; expected one of {sorted(VALID_ARMS)}")

    if lib in PASSTHROUGH_LIBS:
        return src
    if lib not in FROZEN_SHA256:
        raise ValueError(f"unsupported library: {lib!r}")

    digest = hashlib.sha256(src.encode("utf-8")).hexdigest()
    expected = FROZEN_SHA256[lib]
    if digest != expected:
        raise ValueError(
            f"SHA-256 mismatch for lib={lib!r}: got {digest}, expected frozen B F {expected}"
        )

    if "wall_finish_n02" in src:
        raise ValueError("input already contains wall_finish_n02 (double apply refused)")

    if src.count(WALL_FINISH_ORIG) != 1:
        raise ValueError("unique WALL_FINISH_ORIG anchor not found")
    if src.count(F1_FORWARD_CALL_ANCHOR) != 1:
        raise ValueError("unique F1_FORWARD_CALL_ANCHOR not found")
    if src.count(LANDSCAPE_CALL_ANCHOR) != 1:
        raise ValueError("unique LANDSCAPE_CALL_ANCHOR not found")

    helper = _build_wall_finish_n02(hoist_e290=(arm == "N02"))
    out = src.replace(WALL_FINISH_ORIG, WALL_FINISH_ORIG + "\n\n" + helper, 1)
    out = out.replace(F1_FORWARD_CALL_ANCHOR, F1_FORWARD_CALL_REPL, 1)

    assert out.count(LANDSCAPE_CALL_ANCHOR) == 1
    assert out.count(WALL_FINISH_ORIG) == 1
    return out


def compute_artifacts_in_memory() -> tuple[dict, dict[str, str], dict[str, str]]:
    """Pure read-only computation of all 4 transformed shaders, diffs, and hash catalog."""
    meta: dict = {"inputs": {}, "outputs": {}}
    metals: dict[str, str] = {}
    diffs: dict[str, str] = {}
    for lib in ("daylight", "clear_dusk"):
        src = (F_SHADERS / f"{lib}.metal").read_text()
        meta["inputs"][lib] = hashlib.sha256(src.encode("utf-8")).hexdigest()
        for arm in ("N02_NULL", "N02"):
            out = transform(src, lib, arm)
            tag = arm.lower()
            key = f"{tag}-{lib}"
            diff_lines = list(
                difflib.unified_diff(
                    src.splitlines(keepends=True),
                    out.splitlines(keepends=True),
                    fromfile=f"bench219/F/{lib}.metal",
                    tofile=f"C1/{tag}/{lib}.metal",
                    n=3,
                )
            )
            diff_text = "".join(diff_lines)
            metals[key] = out
            diffs[f"{key}.diff"] = diff_text
            meta["outputs"][key] = {
                "metal_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
                "diff_file": f"{key}.diff",
                "diff_sha256": hashlib.sha256(diff_text.encode("utf-8")).hexdigest(),
                "added_lines": sum(
                    1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++")
                ),
                "removed_lines": sum(
                    1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---")
                ),
            }

    for tag in ("n02_null", "n02"):
        sub = (
            metals[f"{tag}-daylight"]
            .replace("g.sun.w", "0.24f")
            .replace("g.climate.x", "0.0f")
            .replace("g.atmosphere.x", "0.0f")
        )
        assert sub == metals[f"{tag}-clear_dusk"], f"3-constant substitution mismatch for {tag}"

    return meta, metals, diffs


def emit_artifacts(
    out_dir: pathlib.Path,
    protected_roots: list[pathlib.Path] | tuple[pathlib.Path, ...] = (),
) -> dict:
    """Safely write diffs, tmp/*.metal, and n02_hashes.json into a validated empty out_dir."""
    safe_dir = validate_safe_out_dir(out_dir, protected_roots=protected_roots, flag_name="--out-dir")
    meta, metals, diffs = compute_artifacts_in_memory()

    ensure_empty_out_dir(safe_dir)
    tmp_dir = safe_dir / "tmp"
    os.makedirs(tmp_dir, exist_ok=False)

    for key, text in metals.items():
        write_text_exclusive(tmp_dir / f"{key}.metal", text)
    for fname, dtext in diffs.items():
        write_text_exclusive(safe_dir / fname, dtext)
    write_text_exclusive(safe_dir / "n02_hashes.json", json.dumps(meta, indent=2) + "\n")
    return meta


def main():
    ap = argparse.ArgumentParser(description="Emit N02_NULL / N02 shader diffs to a validated empty external directory.")
    ap.add_argument("--out-dir", type=pathlib.Path, required=True, help="New or strictly empty external output directory")
    args = ap.parse_args()
    try:
        info = emit_artifacts(args.out_dir)
    except (ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
    print("N02_EMIT_OK")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
