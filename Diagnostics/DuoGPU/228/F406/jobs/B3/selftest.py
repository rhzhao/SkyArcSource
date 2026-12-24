"""Standalone verification, negative controls, mslcheck pre-check, and diff generator for B3."""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import pathlib
import re
import struct
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
R2 = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
MSLCHECK = pathlib.Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")
TMP = HERE / "tmp"

sys.path.insert(0, str(HERE))
import candidate  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def f32_bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def f32_rint(x: float) -> float:
    if math.isnan(x) or math.isinf(x):
        return x
    # IEEE-754 round-to-nearest-even matches MSL metal::rint
    return f32(float(round(x)))


def parse_functions(src: str) -> dict[str, str]:
    clean = re.sub(r"//[^\n]*|/\*.*?\*/", "", src, flags=re.S)
    funcs: dict[str, str] = {}
    pat = re.compile(
        r"(?m)^(?:(?:inline|fragment|vertex|kernel|__attribute__\(\(noinline\)\))\s+)*[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{"
    )
    for m in pat.finditer(clean):
        name = m.group(1)
        if name in funcs:
            raise ValueError(f"duplicate function {name}")
        pos = m.end()
        depth = 1
        while depth and pos < len(clean):
            ch = clean[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            raise ValueError(f"unclosed function {name}")
        funcs[name] = clean[m.end() : pos - 1]
    return funcs


def audit_derivatives_and_types(src: str, roots: list[str]) -> tuple[list[str], list[str]]:
    funcs = parse_functions(src)
    seen: set[str] = set()
    work = list(roots)
    samplers: list[str] = []
    while work:
        name = work.pop()
        if name in seen:
            continue
        seen.add(name)
        body = funcs[name]
        if re.search(
            r"\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(",
            body,
        ):
            raise ValueError(f"{name}: forbidden derivative/quad/compare op")
        for line in body.splitlines():
            if re.search(r"\.\s*sample\s*\(", line):
                if line.count(".sample(") != 1 or not line.rstrip().endswith(", metal::level(0.0));"):
                    raise ValueError(f"{name}: implicit-LOD sample: {line.strip()}")
                samplers.append(name)
        for callee in re.findall(r"(?<![:.])\b(\w+)\s*\(", body):
            if callee in funcs and callee not in seen:
                work.append(callee)
    return sorted(seen), sorted(samplers)


def ref_f1_forward_route(w: float, ny: float) -> tuple[str, str]:
    """Exact symbolic route + shading key of F's f1_forward + district_paving/kovik."""
    w = f32(w)
    if (w >= 47.0) and (w <= 53.0):
        if w == 51.0:
            return ("complete", "fountain_51")
        if w == 52.0:
            return ("complete", "water_52")
        if (w == 47.0) or (w == 53.0):
            return ("complete", "sign_47_53")
        if w == 49.0:
            return ("complete", "trim_49")
    m = f32_rint(w)
    if m >= 32.0:
        if (w == 33.0) or (w == 34.0) or (w == 35.0):
            if w == 33.0:
                return ("complete", "roof_metal_33")
            if w == 35.0:
                return ("complete", "roof_noise_35")
            return ("complete", "roof_slate_34")
        if ((w >= 38.0) and (w <= 45.0)) or (m == 64.0):
            wk = 39.0 if m == 64.0 else w
            return ("complete", f"wall_{f32_bits(wk)}")
        if (m >= 54.0) and (m <= 60.0):
            if m == 60.0:
                return ("complete", "kovik_60")
            if m == 59.0:
                return ("complete", "kovik_59_rt")
            return ("complete", f"kovik_masonry_{int(m)}")
        if (m == 32.0) or (m == 37.0) or (m == 63.0):
            return ("complete", f"glass_{int(m)}_rt")
    # district_paving + street_contact + exit check
    k6 = m
    if k6 == 50.0:
        dp = "dp_50"
    elif (k6 == 66.0) or (k6 == 65.0):
        dp = "dp_65_66"
    elif k6 == 67.0:
        dp = "dp_67"
    elif k6 == 48.0:
        dp = "dp_48"
    elif k6 == 46.0:
        dp = "dp_46"
    elif (k6 >= 24.0) and (k6 <= 28.0):
        dp = f"road_{int(k6)}"
    elif k6 == 31.0:
        dp = "dp_31_rt"
    elif (k6 >= 1.0) and (k6 <= 5.0) and (abs(ny) < 0.58):
        dp = f"nbr_{int(k6)}_{'nort' if (w - k6) > 0.3125 else 'rt'}"
    elif k6 in (6.0, 12.0, 11.0, 7.0, 19.0):
        dp = f"roof_{int(k6)}_{'flat' if (k6 == 6.0 and ny > 0.85) else 'side'}"
    else:
        dp = f"dp_other_{'nan' if math.isnan(k6) else k6}"
    sc = ((w >= 24.0) and (w <= 28.0)) or (w == 46.0) or (w == 48.0)
    complete = (((m >= 1.0) and (m <= 5.0)) and (abs(ny) < 0.58)) or (w == 31.0)
    return ("complete" if complete else "continue", f"{dp}+sc={int(sc)}")


def sim_b3_f1_forward_simd(
    lanes_w: list[float],
    lanes_ny: list[float],
    active_mask: list[bool],
    *,
    bug_road_use_m0: bool = False,
    bug_drop_34_scale: bool = False,
) -> list[tuple[str, str] | None]:
    """Exact 32-lane SIMD simulation of B3 f1_forward."""
    active_ids = [i for i, a in enumerate(active_mask) if a]
    out: list[tuple[str, str] | None] = [None] * len(lanes_w)
    if not active_ids:
        return out
    first = active_ids[0]
    w_bits = [f32_bits(lanes_w[i]) for i in range(len(lanes_w))]
    w0_bits = w_bits[first]
    same_w = all(w_bits[i] == w0_bits for i in active_ids)
    if same_w:
        w0 = f32(lanes_w[first])
        m0 = f32_rint(w0)
        if ((w0 >= 38.0) and (w0 <= 45.0)) or (m0 == 64.0):
            wk = 39.0 if m0 == 64.0 else w0
            for i in active_ids:
                out[i] = ("complete", f"wall_{f32_bits(wk)}")
            return out
        elif (m0 >= 54.0) and (m0 <= 58.0):
            for i in active_ids:
                out[i] = ("complete", f"kovik_masonry_{int(m0)}")
            return out
        elif m0 == 60.0:
            for i in active_ids:
                out[i] = ("complete", "kovik_60")
            return out
        elif (w0 == 33.0) or (w0 == 34.0) or (w0 == 35.0):
            for i in active_ids:
                if w0 == 33.0:
                    out[i] = ("complete", "roof_metal_33")
                elif w0 == 35.0:
                    out[i] = ("complete", "roof_noise_35")
                else:
                    out[i] = ("complete", "roof_slate_34_BUG" if bug_drop_34_scale else "roof_slate_34")
            return out
        elif ((m0 >= 24.0) and (m0 <= 28.0)) if bug_road_use_m0 else ((w0 >= 24.0) and (w0 <= 28.0)):
            for i in active_ids:
                out[i] = ("continue", f"road_{int(m0)}+sc=1")
            return out
        elif w0 == 6.0:
            for i in active_ids:
                ny = lanes_ny[i]
                out[i] = ("continue", f"roof_6_{'flat' if ny > 0.85 else 'side'}+sc=0")
            return out
    # Fallback: original F per-lane path
    for i in active_ids:
        out[i] = ref_f1_forward_route(lanes_w[i], lanes_ny[i])
    return out


def sim_b3_cell_collab(
    xs: list[float],
    zs: list[float],
    active: list[bool],
    *,
    bug_skip_in_guard: bool = False,
) -> tuple[list[int | None], bool, bool]:
    """Simulate f1_b3_town_sun / f1_b3_street_contact 64m cell SIMD collaboration.
    Returns (per-lane cell index or None if early-out, used_fast_path, oob_hazard).
    """
    # Early-out filter mirrors: if (any(abs(p.xz) >= 24576.0)) return
    live = []
    for i, a in enumerate(active):
        if not a:
            continue
        x, z = xs[i], zs[i]
        if (abs(x) >= 24576.0) or (abs(z) >= 24576.0):
            continue
        live.append(i)
    res: list[int | None] = [None] * len(xs)
    if not live:
        return res, False, False

    def raw_cell(x: float, z: float) -> int:
        if math.isnan(x) or math.isnan(z):
            return 0xFFFFFFFF  # UB/OOB sentinel
        cx = int((x + 24576.0) / 64.0)
        cz = int((z + 24576.0) / 64.0)
        return cx + 768 * cz

    cells = {i: raw_cell(xs[i], zs[i]) for i in live}
    first = live[0]
    c0 = cells[first]
    if bug_skip_in_guard:
        fast = all(cells[i] == c0 for i in live)
    else:
        fast = all(
            (abs(xs[i]) < 24576.0) and (abs(zs[i]) < 24576.0) and (cells[i] < 589824) and (cells[i] == c0)
            for i in live
        )
    oob_hazard = False
    if fast:
        if c0 < 0 or c0 >= 589824:
            oob_hazard = True
        for i in live:
            res[i] = c0
    else:
        for i in live:
            res[i] = cells[i]
    return res, fast, oob_hazard


def run_all() -> dict:
    TMP.mkdir(parents=True, exist_ok=True)
    pins = json.loads((R2 / "pins.json").read_text())["libs"]

    # 1. Verify frozen F inputs & passthrough libraries
    for lib in ("hardware", "night", "nocturnal"):
        src = (R2 / f"{lib}.metal").read_text()
        assert sha256_bytes(src.encode()) == pins[lib]["F"], f"pin mismatch {lib}"
        out = candidate.transform(src, lib)
        assert out == src, f"passthrough mutated {lib}"

    results: dict = {"libs": {}, "negative_controls": {}, "simd_sim": {}}

    # 2. Transform daylight & clear_dusk, verify determinism, diffs, static audit, mslcheck
    for lib in ("daylight", "clear_dusk"):
        src = (R2 / f"{lib}.metal").read_text()
        base_sha = sha256_bytes(src.encode())
        assert base_sha == pins[lib]["F"], f"pin mismatch {lib}"

        out = candidate.transform(src, lib)
        out2 = candidate.transform(src, lib)
        assert out == out2, f"non-deterministic transform on {lib}"
        assert out != src, f"transform produced no changes on {lib}"

        # Verify all untouched functions are byte-for-byte identical
        f_before = parse_functions(src)
        f_after = parse_functions(out)
        untouched_checked = 0
        for name, body in f_before.items():
            if name in ("f1_forward", "f1_landscape"):
                continue
            assert f_after[name] == body, f"unexpected edit to shared function {name} in {lib}"
            untouched_checked += 1

        # Verify zero derivatives & explicit level(0.0) in full reachable call graphs
        seen, samplers = audit_derivatives_and_types(
            out,
            [
                "f1_forward",
                "f1_b3_town_sun",
                "f1_b3_building_eclipse",
                "f1_b3_ground_radiance",
                "f1_b3_street_contact",
            ],
        )
        assert {"facade_glass", "kovik_surface", "wall_finish", "district_paving", "f1_b3_bed", "f1_b3_kovik_masonry", "f1_b3_kovik_tile", "f1_b3_roof6"} <= set(seen)

        # Verify no simd_broadcast_first on bool
        for m in re.finditer(r"simd_broadcast_first\s*\(([^)]+)\)", out):
            arg = m.group(1).strip()
            assert arg not in ("true", "false") and not arg.startswith("bool"), f"bool broadcast: {arg}"

        # Run mslcheck
        tmp_metal = TMP / f"b3_{lib}.metal"
        tmp_metal.write_text(out)
        env = dict(os.environ, TMPDIR=str(TMP), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([str(MSLCHECK), str(tmp_metal)], capture_output=True, text=True, env=env)
        assert proc.returncode == 0, f"mslcheck failed on {lib}: {proc.stdout}\n{proc.stderr}"
        assert "compile ok 53 entry points" in proc.stdout, f"unexpected mslcheck output: {proc.stdout}"
        tmp_metal.unlink()

        # Save diff
        diff_text = "".join(
            difflib.unified_diff(
                src.splitlines(True),
                out.splitlines(True),
                fromfile=f"F/{lib}.metal",
                tofile=f"B3/{lib}.metal",
            )
        )
        (HERE / f"{lib}.diff").write_text(diff_text)
        added = sum(1 for ln in diff_text.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in diff_text.splitlines() if ln.startswith("-") and not ln.startswith("---"))

        results["libs"][lib] = {
            "base_sha256": base_sha,
            "output_sha256": sha256_bytes(out.encode()),
            "base_lines": len(src.splitlines()),
            "output_lines": len(out.splitlines()),
            "diff_added": added,
            "diff_removed": removed,
            "untouched_functions_verified": untouched_checked,
            "audited_reachable_helpers": len(seen),
            "audited_explicit_samplers": len(samplers),
            "mslcheck": proc.stdout.strip(),
        }

    # 3. Structural negative controls on transform()
    day_src = (R2 / "daylight.metal").read_text()
    day_out = candidate.transform(day_src, "daylight")
    neg_cases = [
        ("empty_src", "", "daylight"),
        ("lib_with_ext", day_src, "daylight.metal"),
        ("lib_empty", day_src, ""),
        ("non_F_header", day_src.replace("// duo219 F1 on\n", "// duo219 F1 split\n", 1), "daylight"),
        ("double_apply", day_out, "daylight"),
        ("facade_part_drift", day_src.replace("f_2.part = 3.5;", "f_2.part = 4.0;", 1), "daylight"),
        ("extra_f1_landscape_caller", day_src + "\nvoid bad(){ f1_landscape(); }\n", "daylight"),
        ("extra_f1_forward_caller", day_src + "\nvoid bad(){ f1_forward(); }\n", "daylight"),
        ("mutated_bed", day_src.replace("metal::int2 m = static_cast<metal::int2>(uv_5);", "metal::int2 m = metal::int2(0);", 1), "daylight"),
        ("mutated_town_sun", day_src.replace("blocks[cell_1.x + (768u * cell_1.y)].z;", "blocks[0].z;", 1), "daylight"),
        ("mutated_ridge_eclipse", day_src.replace("if (p_32.y >= ((_e57 > 0.5) ? h_7.x : h_7.y)) {", "if (p_32.y >= 0.0) {", 1), "daylight"),
        ("mutated_street_contact", day_src.replace("uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);", "uint index_3 = _e50;", 1), "daylight"),
        ("mutated_kovik", day_src.replace("float tile_3 = metal::mix(", "float tile_3 = 0.0 * metal::mix(", 1), "daylight"),
        ("mutated_roof6", day_src.replace("metal::float2(3.77, 7.55)", "metal::float2(4.0, 8.0)", 1), "daylight"),
        (
            "derivative_reordered_after_town_sun",
            day_src.replace("metal::float3 _e54 = metal::fwidth(s_22.local);\n", "", 1).replace(
                "float _e176 = town_sun(",
                "float _e176 = town_sun(",
                1,
            ),
            "daylight",
        ),
    ]
    for name, bad_src, bad_lib in neg_cases:
        caught = False
        try:
            candidate.transform(bad_src, bad_lib)
        except ValueError:
            caught = True
        assert caught, f"structural negative control NOT caught: {name}"
    results["negative_controls"]["structural_transform_rejected"] = len(neg_cases)

    # 4. Derivative & type audit negative controls (including mslcheck compile-fail on bool broadcast)
    audit_muts = [
        ("inject_dfdx", day_out.replace("uint _b3_wbits =", "metal::float3 _bad = metal::dfdx(c_23);\n    uint _b3_wbits =", 1)),
        ("inject_quad", day_out.replace("uint _b3_wbits =", "float _bad = metal::quad_sum(1.0);\n    uint _b3_wbits =", 1)),
        ("inject_implicit_sample", day_out.replace(", metal::level(0.0));", ");", 1)),
        ("inject_sample_compare", day_out.replace("uint _b3_wbits =", "float _bad = shadow_tex.sample_compare(s, float2(0.0), 0.0);\n    uint _b3_wbits =", 1)),
    ]
    for name, mutated in audit_muts:
        caught = False
        try:
            audit_derivatives_and_types(mutated, ["f1_forward", "f1_b3_town_sun", "f1_b3_building_eclipse"])
        except ValueError:
            caught = True
        assert caught, f"audit negative control NOT caught: {name}"
    results["negative_controls"]["derivative_audit_rejected"] = len(audit_muts)

    # Compile-time type negative control via mslcheck: simd_broadcast_first(bool) must fail to compile
    bad_type_metal = TMP / "b3_neg_bool_broadcast.metal"
    bad_type_metal.write_text(
        "#include <metal_stdlib>\n"
        "fragment float4 neg_fs(float4 p [[position]]) {\n"
        "    bool b = p.x > 0.0;\n"
        "    bool b0 = metal::simd_broadcast_first(b);\n"
        "    return float4(b0 ? 1.0 : 0.0);\n"
        "}\n"
    )
    env = dict(os.environ, TMPDIR=str(TMP), PYTHONDONTWRITEBYTECODE="1")
    neg_proc = subprocess.run([str(MSLCHECK), str(bad_type_metal)], capture_output=True, text=True, env=env)
    bad_type_metal.unlink()
    assert neg_proc.returncode != 0, "expected mslcheck to reject simd_broadcast_first(bool)"
    results["negative_controls"]["mslcheck_bool_broadcast_rejected"] = True

    # 5. Exhaustive 32-lane SIMD-group material & cell simulation + semantic negative controls
    special_ws = [
        -1.0, -0.0, 0.0, 0.5, 1.0, 1.3125, 1.32, 3.0, 5.5, 5.9, 6.0, 6.1, 6.5,
        23.5, 23.6, 24.0, 26.0, 27.5, 28.0, 28.4, 28.5, 31.0, 31.5, 32.0,
        32.5, 33.0, 33.5, 34.0, 35.0, 36.0, 37.0, 37.5, 37.999996, 38.0,
        39.0, 42.0, 43.0, 44.0, 45.0, 45.4, 45.5, 46.0, 47.0, 48.0, 49.0,
        50.0, 51.0, 52.0, 53.0, 53.5, 53.6, 54.0, 55.0, 57.0, 58.0, 58.5,
        59.0, 59.5, 60.0, 60.4, 60.5, 63.0, 63.5, 63.6, 64.0, 64.5, 65.0,
        66.0, 67.0, float("nan"), float("inf"), float("-inf"),
    ]
    checked_groups = 0
    masks = [
        [True] * 32,
        [i == 0 for i in range(32)],
        [i == 17 for i in range(32)],
        [i == 31 for i in range(32)],
        [i >= 12 for i in range(32)],
        [(i % 2) == 0 for i in range(32)],
        [False] * 32,  # empty group
    ]
    # Homogeneous groups across all special_ws & active masks
    for w in special_ws:
        for ny in (0.0, 0.92):
            for mask in masks:
                lanes_w = [w] * 32
                lanes_ny = [ny] * 32
                got = sim_b3_f1_forward_simd(lanes_w, lanes_ny, mask)
                for i in range(32):
                    exp = ref_f1_forward_route(lanes_w[i], lanes_ny[i]) if mask[i] else None
                    assert got[i] == exp, f"homogeneous mismatch w={w} ny={ny} lane={i}: {got[i]} != {exp}"
                checked_groups += 1

    # Divergent groups: helper thread mismatch, NaN lane 0, -0.0 vs +0.0, mixed classes
    div_cases = [
        ([39.0] * 31 + [32.0], [0.0] * 32, [True] * 32),
        ([float("nan")] + [39.0] * 31, [0.0] * 32, [True] * 32),
        ([38.0] * 16 + [38.000004] * 16, [0.0] * 32, [True] * 32),
        ([54.0] * 31 + [59.0], [0.0] * 32, [True] * 32),
        ([33.0] * 10 + [34.0] * 11 + [35.0] * 11, [0.0] * 32, [True] * 32),
        ([6.0] * 16 + [6.0] * 16, [0.95] * 16 + [0.1] * 16, [True] * 32),
        ([-0.0] + [0.0] * 31, [0.0] * 32, [True] * 32),
        ([24.0] * 15 + [23.6] + [24.0] * 16, [0.0] * 32, [True] * 32),
        ([54.0] * 12 + [39.0] * 20, [0.0] * 32, [i >= 12 for i in range(32)]),
    ]
    for lw, lny, mask in div_cases:
        got = sim_b3_f1_forward_simd(lw, lny, mask)
        for i in range(32):
            exp = ref_f1_forward_route(lw[i], lny[i]) if mask[i] else None
            assert got[i] == exp, f"divergent mismatch lane={i}: {got[i]} != {exp}"
        checked_groups += 1

    # Semantic negative controls on SIMD simulator
    bad_road = sim_b3_f1_forward_simd([23.6] * 32, [0.0] * 32, [True] * 32, bug_road_use_m0=True)
    assert bad_road[0] != ref_f1_forward_route(23.6, 0.0), "semantic negative road m0 not caught"
    bad_34 = sim_b3_f1_forward_simd([34.0] * 32, [0.0] * 32, [True] * 32, bug_drop_34_scale=True)
    assert bad_34[0] != ref_f1_forward_route(34.0, 0.0), "semantic negative roof 34 not caught"

    # Cell collaboration simulation: homogeneous, straddling boundary, partial active mask, NaN helper lane 0
    cell_hom, fast_hom, haz_hom = sim_b3_cell_collab([100.0 + i * 0.1 for i in range(32)], [-200.0] * 32, [True] * 32)
    assert fast_hom and not haz_hom and len(set(cell_hom)) == 1
    cell_div, fast_div, haz_div = sim_b3_cell_collab([63.9] * 16 + [64.1] * 16, [10.0] * 32, [True] * 32)
    assert not fast_div and not haz_div and cell_div[0] != cell_div[16]
    # Lane 0 is OOB -> masked out by early return; lanes 1..31 share same cell -> fast path safe!
    cell_oob0, fast_oob0, haz_oob0 = sim_b3_cell_collab([30000.0] + [100.0] * 31, [10.0] * 32, [True] * 32)
    assert fast_oob0 and not haz_oob0 and cell_oob0[0] is None and len(set(cell_oob0[1:])) == 1
    # All 32 lanes NaN -> _b3_in blocks fast path (no OOB broadcast); buggy unguarded version hits hazard!
    _, fast_nan, haz_nan = sim_b3_cell_collab([float("nan")] * 32, [float("nan")] * 32, [True] * 32)
    assert not fast_nan and not haz_nan
    _, fast_nan_bug, haz_nan_bug = sim_b3_cell_collab(
        [float("nan")] * 32, [float("nan")] * 32, [True] * 32, bug_skip_in_guard=True
    )
    assert fast_nan_bug and haz_nan_bug, "semantic negative NaN OOB hazard not caught"

    results["simd_sim"] = {
        "material_groups_verified": checked_groups,
        "cell_collab_cases_verified": 4,
        "semantic_negatives_caught": 3,
    }
    (HERE / "evidence.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    run_all()
