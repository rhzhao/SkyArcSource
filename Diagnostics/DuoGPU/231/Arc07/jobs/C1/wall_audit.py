"""Independent CPU audit of wall_finish call graph, static/window submitted burden,
and frame-325 interpolation boundary records.

Read-only over frozen B (f230), O/jobs/D1, and frozen KOVIK005 packs.
Outputs deterministic CSV/JSON artifacts under D/jobs/C1.
Does NOT estimate visible pixels, GPU time, or cache speedup.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import json
import math
import pathlib
import re
import struct
import zlib

C1_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1")
B_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230")
D1_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1")
F_SHADERS = B_DIR / "graphics/src/apple/bench219/F"

PACKS = [
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/01.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/02.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/03.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/04.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/05.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/06.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/07.z"),
    pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas154/08.z"),
]

WALL_ALL = {38, 39, 40, 41, 42, 43, 44, 45, 64}
WALL_MASONRY = {38, 39, 40, 41, 64}
WALL_MASONRY_40 = {40}
WALL_MASONRY_OTHER = {38, 39, 41, 64}
WALL_WOOD = {43, 44}
WALL_FINS = {42}
WALL_METAL = {45}

WALL_MAT_LIST = [38, 39, 40, 41, 42, 43, 44, 45, 64]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def decode_frozen_packs():
    """Decode KOVIK005 packs into the exact 22 pages, replicating frozen.rs cluster() order.

    Returns list of dicts per page (1..22):
      - page: 1-based page number
      - layer: 1-based pack index
      - vertices: vertex count
      - triangles: triangle count
      - tile_ranges: list of (first_tri, end_tri)
      - tri_mats: bytearray of length `triangles` storing material id per triangle
                  (verified zero mixed-material triangles across all 22 pages)
    """
    pages = []

    def flush_batch(batch_verts, batch_tris, layer_idx):
        if not batch_tris:
            return
        # Replicate Mesh::cluster(0):
        # key = (detail, floor(v0.x / 448.0), floor(v0.z / 448.0))
        bins: dict[tuple[int, int, int], list[int]] = collections.defaultdict(list)
        for detail, gx, gz, mat in batch_tris:
            bins[(detail, gx, gz)].append(mat)
        sorted_keys = sorted(bins.keys())
        tri_mats = bytearray()
        tile_ranges = []
        cursor = 0
        for key in sorted_keys:
            mats = bins[key]
            tri_mats.extend(mats)
            tile_ranges.append((cursor, cursor + len(mats)))
            cursor += len(mats)
        pages.append(
            {
                "page": len(pages) + 1,
                "layer": layer_idx,
                "vertices": batch_verts,
                "triangles": len(tri_mats),
                "tile_ranges": tile_ranges,
                "tri_mats": tri_mats,
            }
        )

    for layer_idx, pack_path in enumerate(PACKS, start=1):
        raw = zlib.decompress(pack_path.read_bytes())
        mv = memoryview(raw)
        pos = 0
        magic = bytes(mv[pos : pos + 8])
        pos += 8
        assert magic == b"KOVIK005", f"Unexpected magic in {pack_path}: {magic!r}"
        faces, nv, ni = struct.unpack_from("<III", mv, pos)
        pos += 12

        batch_verts = 0
        batch_tris = []  # tuples of (detail, gx, gz, k)
        cnt_v = 0
        cnt_i = 0

        for _ in range(faces):
            if batch_verts >= 1_000_000:
                flush_batch(batch_verts, batch_tris, layer_idx)
                batch_verts = 0
                batch_tris = []

            n, detail, k, _r, _g, _b = struct.unpack_from("<BBBBBB", mv, pos)
            pos += 6
            assert 3 <= n <= 4 and detail <= 3
            # Vertex 0 position determines cluster bin for all triangles of this face
            # (both tri [i, i+1, i+2] and quad second tri [i, i+2, i+3] start at vertex i)
            p0x, _p0y, p0z = struct.unpack_from("<fff", mv, pos)
            pos += n * 12
            if 24 <= k <= 27:
                pos += 12

            gx = math.floor(p0x / 448.0)
            gz = math.floor(p0z / 448.0)

            cnt_v += n
            cnt_i += (n - 2) * 3
            batch_verts += n
            batch_tris.append((detail, gx, gz, k))
            if n == 4:
                batch_tris.append((detail, gx, gz, k))

        assert (cnt_v, cnt_i) == (nv, ni), f"Count mismatch in {pack_path}"
        flush_batch(batch_verts, batch_tris, layer_idx)

        # Verify trailing 3 slabs consume stream exactly
        for elem_floats in (12, 4, 9):
            (slab_n,) = struct.unpack_from("<I", mv, pos)
            pos += 4 + slab_n * elem_floats * 4
        assert pos == len(raw), f"Trailing bytes in {pack_path}: {pos} != {len(raw)}"

    assert len(pages) == 22
    return pages


def verify_against_d1_csvs(pages):
    """Cross-check decoded pages against O/jobs/D1/{pages.csv, materials.csv, tiles.csv}."""
    # 1. Verify pages.csv
    seen_pages = {}
    with (D1_DIR / "pages.csv").open() as f:
        for r in csv.DictReader(f):
            p = int(r["page"])
            if p not in seen_pages:
                seen_pages[p] = (int(r["layer"]), int(r["vertices"]), int(r["triangles"]), int(r["tiles"]), int(r["mixed"]))
    assert len(seen_pages) == 22
    for pg in pages:
        p = pg["page"]
        layer, verts, tris, ntiles, mixed = seen_pages[p]
        assert (pg["layer"], pg["vertices"], pg["triangles"], len(pg["tile_ranges"]), 0) == (
            layer,
            verts,
            tris,
            ntiles,
            mixed,
        ), f"Page {p} mismatch vs pages.csv"

    # 2. Verify tiles.csv exact tile index ranges
    csv_tiles = collections.defaultdict(list)
    with (D1_DIR / "tiles.csv").open() as f:
        for r in csv.DictReader(f):
            s = int(r["first_index"])
            e = int(r["end_index"])
            assert s % 3 == 0 and e % 3 == 0
            csv_tiles[int(r["page"])].append((s // 3, e // 3))
    for pg in pages:
        assert pg["tile_ranges"] == csv_tiles[pg["page"]], f"Tile ranges mismatch on page {pg['page']}"

    # 3. Verify materials.csv exact per-page material counts
    csv_mats = collections.defaultdict(dict)
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            csv_mats[int(r["page"])][int(r["material"])] = int(r["triangles"])
    for pg in pages:
        cnt = collections.Counter(pg["tri_mats"])
        assert dict(cnt) == csv_mats[pg["page"]], f"Material counts mismatch on page {pg['page']}"


def build_prefix_sums(pages):
    """Build prefix sums per page for each wall material (38..45, 64) for O(1) draw queries."""
    prefixes = {}
    for pg in pages:
        p = pg["page"]
        mats = pg["tri_mats"]
        n = len(mats)
        page_pref = {}
        for m in WALL_MAT_LIST:
            arr = [0] * (n + 1)
            acc = 0
            for i, v in enumerate(mats):
                if v == m:
                    acc += 1
                arr[i + 1] = acc
            page_pref[m] = arr
        prefixes[p] = page_pref
    return prefixes


def audit_windows(pages, prefixes):
    """Compute exact per-draw, per-frame, per-window wall triangle counts from parent.csv + whole.csv."""
    draws_by_serial = collections.defaultdict(list)
    with (D1_DIR / "parent.csv").open() as f:
        for r in csv.DictReader(f):
            serial = int(r["serial"])
            page = int(r["page"])
            s = int(r["first_index"])
            e = int(r["end_index"])
            assert s % 3 == 0 and e % 3 == 0 and e > s
            draws_by_serial[serial].append((page, s // 3, e // 3))

    frames = []
    with (D1_DIR / "whole.csv").open() as f:
        for r in csv.DictReader(f):
            serial = int(r["serial"])
            t = float(r["t"])
            shot = int(r["shot"])
            tris = int(r["triangles"])
            ndraws = int(r["draws"])
            ds = draws_by_serial[serial]
            assert len(ds) == ndraws
            assert sum(e - s for _, s, e in ds) == tris
            frames.append({"serial": serial, "t": t, "shot": shot, "triangles": tris, "draws": ndraws, "list": ds})
    assert len(frames) == 691

    window_defs = [
        ("static_all_22_pages", lambda fr: fr["serial"] == 0),
        ("old_town_7.37_9.60", lambda fr: fr["shot"] == 0 and 7.37 <= fr["t"] < 9.60),
        ("dome_8.60_9.60", lambda fr: fr["shot"] == 0 and 8.60 <= fr["t"] < 9.60),
        ("east_bank_16.30_17.30", lambda fr: fr["shot"] == 0 and 16.30 <= fr["t"] < 17.30),
        ("route_formal_non_shot", lambda fr: fr["shot"] == 0 and fr["t"] >= 0.0),
        ("route_all_non_shot_incl_lead", lambda fr: fr["shot"] == 0 and fr["serial"] > 0),
        ("frame_325_t8.80_single", lambda fr: fr["serial"] == 325),
    ]

    window_rows = []
    mat_rows = []

    for wname, pred in window_defs:
        picked = [fr for fr in frames if pred(fr)]
        total_frames = len(picked)
        total_draws = 0
        draws_with_wall = 0
        draws_with_masonry = 0
        draws_with_40 = 0
        total_tris = 0
        mat_totals = {m: 0 for m in WALL_MAT_LIST}
        frames_with_wall = 0
        frames_with_masonry = 0
        per_frame_wall_pcts = []
        per_frame_masonry_pcts = []
        per_frame_40_pcts = []

        for fr in picked:
            fr_wall = 0
            fr_masonry = 0
            fr_40 = 0
            total_tris += fr["triangles"]
            for page, s, e in fr["list"]:
                total_draws += 1
                pf = prefixes[page]
                d_wall = 0
                d_masonry = 0
                d_40 = 0
                for m in WALL_MAT_LIST:
                    c = pf[m][e] - pf[m][s]
                    if c:
                        mat_totals[m] += c
                        d_wall += c
                        if m in WALL_MASONRY:
                            d_masonry += c
                        if m == 40:
                            d_40 += c
                if d_wall:
                    draws_with_wall += 1
                if d_masonry:
                    draws_with_masonry += 1
                if d_40:
                    draws_with_40 += 1
                fr_wall += d_wall
                fr_masonry += d_masonry
                fr_40 += d_40
            if fr_wall:
                frames_with_wall += 1
            if fr_masonry:
                frames_with_masonry += 1
            if fr["triangles"] > 0:
                per_frame_wall_pcts.append(100.0 * fr_wall / fr["triangles"])
                per_frame_masonry_pcts.append(100.0 * fr_masonry / fr["triangles"])
                per_frame_40_pcts.append(100.0 * fr_40 / fr["triangles"])

        wall_total = sum(mat_totals.values())
        masonry_total = sum(mat_totals[m] for m in WALL_MASONRY)
        m40_total = mat_totals[40]
        masonry_other_total = sum(mat_totals[m] for m in WALL_MASONRY_OTHER)
        wood_total = sum(mat_totals[m] for m in WALL_WOOD)
        fins_total = mat_totals[42]
        metal_total = mat_totals[45]

        def pct(x, denom):
            return round(100.0 * x / denom, 5) if denom else 0.0

        window_rows.append(
            {
                "window": wname,
                "frames": total_frames,
                "total_draws": total_draws,
                "draws_with_wall": draws_with_wall,
                "draws_with_masonry": draws_with_masonry,
                "draws_with_40": draws_with_40,
                "total_submitted_tris": total_tris,
                "wall_all_tris": wall_total,
                "wall_all_pct": pct(wall_total, total_tris),
                "masonry_tris": masonry_total,
                "masonry_pct_of_all": pct(masonry_total, total_tris),
                "masonry_pct_of_wall": pct(masonry_total, wall_total),
                "mat40_tris": m40_total,
                "mat40_pct_of_all": pct(m40_total, total_tris),
                "mat40_pct_of_masonry": pct(m40_total, masonry_total),
                "masonry_other_38_39_41_64_tris": masonry_other_total,
                "wood_43_44_tris": wood_total,
                "wood_pct_of_wall": pct(wood_total, wall_total),
                "fins_42_tris": fins_total,
                "metal_45_tris": metal_total,
                "frames_with_wall": frames_with_wall,
                "frames_with_masonry": frames_with_masonry,
                "max_frame_wall_pct": round(max(per_frame_wall_pcts), 5) if per_frame_wall_pcts else 0.0,
                "max_frame_masonry_pct": round(max(per_frame_masonry_pcts), 5) if per_frame_masonry_pcts else 0.0,
            }
        )

        for m in WALL_MAT_LIST:
            c = mat_totals[m]
            branch = (
                "Masonry40"
                if m == 40
                else "Masonry38_39_41_64"
                if m in WALL_MASONRY_OTHER
                else "Wood43_44"
                if m in WALL_WOOD
                else "Fins42"
                if m == 42
                else "Metal45"
            )
            mat_rows.append(
                {
                    "window": wname,
                    "material": m,
                    "branch": branch,
                    "submitted_tris": c,
                    "pct_of_total_submitted": pct(c, total_tris),
                    "pct_of_wall_submitted": pct(c, wall_total),
                }
            )

    return window_rows, mat_rows


def audit_static_pages(pages):
    rows = []
    for pg in pages:
        cnt = collections.Counter(pg["tri_mats"])
        tot = pg["triangles"]
        wall_all = sum(cnt[m] for m in WALL_MAT_LIST)
        masonry = sum(cnt[m] for m in WALL_MASONRY)
        m40 = cnt[40]
        wood = sum(cnt[m] for m in WALL_WOOD)
        fins = cnt[42]
        metal = cnt[45]
        rows.append(
            {
                "page": pg["page"],
                "layer": pg["layer"],
                "tiles": len(pg["tile_ranges"]),
                "total_tris": tot,
                "wall_all_tris": wall_all,
                "wall_all_pct": round(100.0 * wall_all / tot, 5),
                "masonry_tris": masonry,
                "masonry_pct": round(100.0 * masonry / tot, 5),
                "m38": cnt[38],
                "m39": cnt[39],
                "m40": m40,
                "m41": cnt[41],
                "m64": cnt[64],
                "m42_fins": fins,
                "m43_wood": cnt[43],
                "m44_wood": cnt[44],
                "m45_metal": metal,
            }
        )
    return rows


def audit_frame325_samples():
    """Independently re-sum O/jobs/D1/reply/samples.csv for wall materials (38..45, 64).
    Explicitly non-occluded CPU interpolation samples only (NOT visible pixel coverage).
    """
    agg = collections.defaultdict(lambda: [0, 0, 0, 0])
    pages_by_mat = collections.defaultdict(list)
    with (D1_DIR / "reply/samples.csv").open() as f:
        for r in csv.DictReader(f):
            m = int(r["material"])
            p = int(r["page"])
            inter = int(r["interior_samples"])
            ident = int(r["identical_input"])
            unsafe = int(r["unsafe_path_changes"])
            ghits = int(r["guard_hits"])
            agg[m][0] += inter
            agg[m][1] += ident
            agg[m][2] += unsafe
            agg[m][3] += ghits
            pages_by_mat[m].append(p)

    out = {}
    for m in sorted(agg):
        inter, ident, unsafe, ghits = agg[m]
        non_exact = inter - ident
        out[str(m)] = {
            "pages": pages_by_mat[m],
            "interior_samples": inter,
            "identical_input": ident,
            "non_exact_input": non_exact,
            "non_exact_pct": round(100.0 * non_exact / inter, 4) if inter else 0.0,
            "old_d1_unsafe_path_changes": unsafe,
            "old_d1_guard_hits": ghits,
        }
    return out


def audit_shader_callgraph():
    """Parse daylight.metal & clear_dusk.metal to verify wall_finish call sites and L1 cost."""
    result = {}
    for lib in ("daylight", "clear_dusk", "hardware", "night", "nocturnal"):
        path = F_SHADERS / f"{lib}.metal"
        text = path.read_text()
        lines = text.splitlines()
        wf_lines = [(i + 1, ln.strip()) for i, ln in enumerate(lines) if "wall_finish" in ln]
        result[lib] = {
            "sha256": sha256_file(path),
            "line_count": len(lines),
            "wall_finish_occurrences": wf_lines,
        }

    # Verify daylight -> clear_dusk exact 3-constant substitution relation
    day_src = (F_SHADERS / "daylight.metal").read_text()
    dusk_src = (F_SHADERS / "clear_dusk.metal").read_text()
    substituted = (
        day_src.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f")
        .replace("g.atmosphere.x", "0.0f")
    )
    assert substituted == dusk_src, "clear_dusk.metal does not match 3-constant substitution of daylight.metal"

    # Extract wall_finish body from daylight.metal
    day_lines = day_src.splitlines()
    wf_start = next(i for i, ln in enumerate(day_lines) if ln.startswith("metal::float3 wall_finish("))
    wf_end = next(i for i in range(wf_start, len(day_lines)) if day_lines[i] == "}")
    wf_body = "\n".join(day_lines[wf_start : wf_end + 1])

    # Confirm clear_dusk wall_finish is byte-identical
    dusk_lines = dusk_src.splitlines()
    assert day_lines[wf_start : wf_end + 1] == dusk_lines[wf_start : wf_end + 1]

    # Count L1 operations inside wall_finish
    noise_calls = [
        (wf_start + 1 + idx, ln.strip())
        for idx, ln in enumerate(day_lines[wf_start : wf_end + 1])
        if re.search(r"\bnoise\(", ln)
    ]
    smoothstep_calls = len(re.findall(r"metal::smoothstep\(", wf_body))
    curb_calls = len(re.findall(r"\bcurb_line\(", wf_body))
    deriv_calls = len(re.findall(r"\b(dfdx|dfdy|fwidth)\(", wf_body))
    rt_calls = len(re.findall(r"\b(intersect|nativeScene|nativeRelief|nativeVehicle)\b", wf_body))

    result["daylight_wall_finish_l1"] = {
        "start_line": wf_start + 1,
        "end_line": wf_end + 1,
        "noise_calls": noise_calls,
        "smoothstep_calls": smoothstep_calls,
        "curb_line_calls": curb_calls,
        "implicit_derivative_calls": deriv_calls,
        "rt_calls": rt_calls,
        "clear_dusk_substitution_exact": True,
    }
    return result


def write_csv(path: pathlib.Path, rows: list[dict]):
    assert rows
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    C1_DIR.mkdir(parents=True, exist_ok=True)
    (C1_DIR / "tmp").mkdir(parents=True, exist_ok=True)

    pages = decode_frozen_packs()
    verify_against_d1_csvs(pages)
    prefixes = build_prefix_sums(pages)

    static_rows = audit_static_pages(pages)
    window_rows, mat_rows = audit_windows(pages, prefixes)
    samples_325 = audit_frame325_samples()
    shader_info = audit_shader_callgraph()

    write_csv(C1_DIR / "wall_static_pages.csv", static_rows)
    write_csv(C1_DIR / "wall_windows.csv", window_rows)
    write_csv(C1_DIR / "wall_materials_windows.csv", mat_rows)

    summary = {
        "note": "Pure CPU offline recalculation over frozen KOVIK005 packs, D1 CSVs, and B F shaders. Submitted triangle counts and CPU interpolation samples do NOT estimate visible pixels or GPU time.",
        "total_pages": len(pages),
        "total_static_triangles": sum(pg["triangles"] for pg in pages),
        "pages_with_any_wall": [r["page"] for r in static_rows if r["wall_all_tris"] > 0],
        "pages_without_any_wall": [r["page"] for r in static_rows if r["wall_all_tris"] == 0],
        "pages_with_masonry": [r["page"] for r in static_rows if r["masonry_tris"] > 0],
        "pages_with_mat40": [r["page"] for r in static_rows if r["m40"] > 0],
        "windows": window_rows,
        "frame325_cpu_interpolation_samples": samples_325,
        "shader_callgraph": shader_info,
    }
    (C1_DIR / "audit_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    print("WALL_AUDIT_OK")
    for w in window_rows:
        print(
            f"{w['window']:30s} frames={w['frames']:3d} total={w['total_submitted_tris']:11d} "
            f"wall={w['wall_all_tris']:10d} ({w['wall_all_pct']:7.3f}%) "
            f"masonry={w['masonry_tris']:10d} ({w['masonry_pct_of_all']:7.3f}%) "
            f"m40={w['mat40_tris']:10d} ({w['mat40_pct_of_all']:7.3f}%) "
            f"wood={w['wood_43_44_tris']:8d} fins={w['fins_42_tris']:7d} metal={w['metal_45_tris']:7d}"
        )
    print("Frame 325 non-exact CPU interpolation samples (NOT visible pixels):")
    for m in ("40", "43"):
        s = samples_325[m]
        print(
            f"  mat {m}: interior={s['interior_samples']} exact={s['identical_input']} "
            f"non_exact={s['non_exact_input']} ({s['non_exact_pct']}%) "
            f"old_d1_unsafe={s['old_d1_unsafe_path_changes']}"
        )


if __name__ == "__main__":
    main()
