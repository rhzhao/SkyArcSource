"""Independent CPU audit of wall_finish call graph, static/window submitted burden,
and frame-325 interpolation boundary records (C1 v4, AC-4 safe --out-dir).

Modes:
  - Default (--verify-only): strictly read-only. Verifies pinned fixed inputs and
    bidirectional completeness of inputs.sha256, outputs.sha256, then recomputes
    all 4 audit tables in memory and verifies byte-exact equality and hash
    cross-binding against frozen artifacts in --frozen-dir. Writes ZERO files.
  - --out-dir <DIR>: validates target via `validate_safe_out_dir` (refusing author
    dirs, nested self-writes, symlinks, APFS case aliases, and non-empty dirs BEFORE
    mkdir) and writes freshly computed CSV/JSON artifacts using exclusive creation.

Does NOT estimate visible pixels, GPU time, or cache speedup.
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import math
import pathlib
import re
import struct
import sys
import zlib

from n02_candidate import ensure_empty_out_dir, validate_safe_out_dir, write_text_exclusive

HERE = pathlib.Path(__file__).resolve().parent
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

PINNED_AUDIT_INPUTS = {
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/clear_dusk.metal": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/hardware.metal": "761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/night.metal": "968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/nocturnal.metal": "c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv": "5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/tiles.csv": "105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/materials.csv": "bf52e8275ee581b03f71d0ab23842fd5d90df2d7353fe7a3c53cd0451ff67511",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv": "487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv": "c4822ad6db419789c1dba48d02c353f9ac3062ec5a0c3a3209f8f69ae3d1dfd2",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/samples.csv": "6ed76e5d1433ccf8fc040fde554df590d03d061dc5b3cd7bc380afab360612a7",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/01.z": "f5608e1db6eade946557a39d498c221065dc732b61fefb3ddb97c44b91ceafa7",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/02.z": "a545c58a233290e8a7cc317fff81ae8471d9e92ec7f58fed9e849957150c289e",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/03.z": "d9d1d7d59f30423d835fb65c1a0d9a88c5d28c2df366b6831fb3baf0d940dda8",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/04.z": "e646221ff2cb3c0fc541119a8e9abba20f51ab53e25bc3f6cb925fa5ba84ff9a",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/05.z": "81e71c512fd7bc6b0d7476a9e70fb2c24d6ae78d44d3b9d6f30719fee4ef5011",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/06.z": "4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/07.z": "1df283bc9efc52cbbb240e801e9d00d1be83fb85117d2a9608affed456af1570",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas154/08.z": "92c21d83391b947bad8c103e15730a6b1738b57c3ad104f311a6792f2b889020",
}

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


def verify_pinned_audit_inputs():
    for path_str, expected in PINNED_AUDIT_INPUTS.items():
        p = pathlib.Path(path_str)
        assert p.is_file(), f"Missing pinned audit input: {p}"
        actual = sha256_file(p)
        assert actual == expected, f"Pinned audit input SHA mismatch for {p}: {actual} != {expected}"


def parse_manifest_strict(manifest_path: pathlib.Path) -> dict[str, str]:
    assert manifest_path.is_file(), f"Missing manifest: {manifest_path}"
    entries: dict[str, str] = {}
    raw_lines = manifest_path.read_text().splitlines()
    assert raw_lines, f"Empty manifest: {manifest_path}"
    for lineno, line in enumerate(raw_lines, start=1):
        assert line.strip(), f"Blank line {lineno} in {manifest_path}"
        parts = line.split("  ", 1)
        assert len(parts) == 2 and len(parts[0]) == 64, f"Malformed manifest line {lineno} in {manifest_path}"
        digest, rel = parts
        assert rel not in entries, f"Duplicate manifest entry {rel!r} in {manifest_path}"
        entries[rel] = digest
    return entries


def decode_frozen_packs():
    pages = []

    def flush_batch(batch_verts, batch_tris, layer_idx):
        if not batch_tris:
            return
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
        batch_tris = []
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

        for elem_floats in (12, 4, 9):
            (slab_n,) = struct.unpack_from("<I", mv, pos)
            pos += 4 + slab_n * elem_floats * 4
        assert pos == len(raw), f"Trailing bytes in {pack_path}: {pos} != {len(raw)}"

    assert len(pages) == 22
    return pages


def verify_against_d1_csvs(pages):
    seen_pages = {}
    with (D1_DIR / "pages.csv").open() as f:
        for r in csv.DictReader(f):
            p = int(r["page"])
            if p not in seen_pages:
                seen_pages[p] = (
                    int(r["layer"]),
                    int(r["vertices"]),
                    int(r["triangles"]),
                    int(r["tiles"]),
                    int(r["mixed"]),
                )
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
        )

    csv_tiles = collections.defaultdict(list)
    with (D1_DIR / "tiles.csv").open() as f:
        for r in csv.DictReader(f):
            s = int(r["first_index"])
            e = int(r["end_index"])
            assert s % 3 == 0 and e % 3 == 0
            csv_tiles[int(r["page"])].append((s // 3, e // 3))
    for pg in pages:
        assert pg["tile_ranges"] == csv_tiles[pg["page"]]

    csv_mats = collections.defaultdict(dict)
    with (D1_DIR / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            csv_mats[int(r["page"])][int(r["material"])] = int(r["triangles"])
    for pg in pages:
        cnt = collections.Counter(pg["tri_mats"])
        assert dict(cnt) == csv_mats[pg["page"]]


def build_prefix_sums(pages):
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
    east_by_page = collections.defaultdict(lambda: collections.Counter())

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

        for fr in picked:
            fr_wall = 0
            fr_masonry = 0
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
                        if wname == "east_bank_16.30_17.30":
                            east_by_page[page][m] += c
                if d_wall:
                    draws_with_wall += 1
                if d_masonry:
                    draws_with_masonry += 1
                if d_40:
                    draws_with_40 += 1
                fr_wall += d_wall
                fr_masonry += d_masonry
            if fr_wall:
                frames_with_wall += 1
            if fr_masonry:
                frames_with_masonry += 1
            if fr["triangles"] > 0:
                per_frame_wall_pcts.append(100.0 * fr_wall / fr["triangles"])
                per_frame_masonry_pcts.append(100.0 * fr_masonry / fr["triangles"])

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

    east_detail = {str(p): {str(m): c for m, c in sorted(cnt.items())} for p, cnt in sorted(east_by_page.items())}
    return window_rows, mat_rows, east_detail


def audit_static_pages(pages):
    rows = []
    for pg in pages:
        cnt = collections.Counter(pg["tri_mats"])
        tot = pg["triangles"]
        wall_all = sum(cnt[m] for m in WALL_MAT_LIST)
        masonry = sum(cnt[m] for m in WALL_MASONRY)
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
                "m40": cnt[40],
                "m41": cnt[41],
                "m64": cnt[64],
                "m42_fins": cnt[42],
                "m43_wood": cnt[43],
                "m44_wood": cnt[44],
                "m45_metal": cnt[45],
            }
        )
    return rows


def audit_frame325_samples():
    agg = collections.defaultdict(lambda: [0, 0, 0, 0])
    pages_by_mat = collections.defaultdict(list)
    with (D1_DIR / "reply/samples.csv").open() as f:
        for r in csv.DictReader(f):
            m = int(r["material"])
            p = int(r["page"])
            agg[m][0] += int(r["interior_samples"])
            agg[m][1] += int(r["identical_input"])
            agg[m][2] += int(r["unsafe_path_changes"])
            agg[m][3] += int(r["guard_hits"])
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

    day_src = (F_SHADERS / "daylight.metal").read_text()
    dusk_src = (F_SHADERS / "clear_dusk.metal").read_text()
    substituted = (
        day_src.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f")
        .replace("g.atmosphere.x", "0.0f")
    )
    assert substituted == dusk_src

    day_lines = day_src.splitlines()
    wf_start = next(i for i, ln in enumerate(day_lines) if ln.startswith("metal::float3 wall_finish("))
    wf_end = next(i for i in range(wf_start, len(day_lines)) if day_lines[i] == "}")
    wf_body = "\n".join(day_lines[wf_start : wf_end + 1])

    dusk_lines = dusk_src.splitlines()
    assert day_lines[wf_start : wf_end + 1] == dusk_lines[wf_start : wf_end + 1]

    noise_calls = [
        (wf_start + 1 + idx, ln.strip())
        for idx, ln in enumerate(day_lines[wf_start : wf_end + 1])
        if re.search(r"\bnoise\(", ln)
    ]
    result["daylight_wall_finish_l1"] = {
        "start_line": wf_start + 1,
        "end_line": wf_end + 1,
        "noise_calls": noise_calls,
        "smoothstep_calls": len(re.findall(r"metal::smoothstep\(", wf_body)),
        "curb_line_calls": len(re.findall(r"\bcurb_line\(", wf_body)),
        "implicit_derivative_calls": len(re.findall(r"\b(dfdx|dfdy|fwidth)\(", wf_body)),
        "rt_calls": len(re.findall(r"\b(intersect|nativeScene|nativeRelief|nativeVehicle)\b", wf_body)),
        "clear_dusk_substitution_exact": True,
    }
    return result


def serialize_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def compute_all_outputs() -> dict[str, str]:
    verify_pinned_audit_inputs()
    pages = decode_frozen_packs()
    verify_against_d1_csvs(pages)
    prefixes = build_prefix_sums(pages)

    static_rows = audit_static_pages(pages)
    window_rows, mat_rows, east_detail = audit_windows(pages, prefixes)
    samples_325 = audit_frame325_samples()
    shader_info = audit_shader_callgraph()

    summary = {
        "note": "Pure CPU offline recalculation over frozen KOVIK005 packs, D1 CSVs, and B F shaders. Submitted triangle counts and CPU interpolation samples do NOT estimate visible pixels or GPU time.",
        "total_pages": len(pages),
        "total_static_triangles": sum(pg["triangles"] for pg in pages),
        "pages_with_any_wall": [r["page"] for r in static_rows if r["wall_all_tris"] > 0],
        "pages_without_any_wall": [r["page"] for r in static_rows if r["wall_all_tris"] == 0],
        "pages_with_masonry": [r["page"] for r in static_rows if r["masonry_tris"] > 0],
        "pages_with_mat40": [r["page"] for r in static_rows if r["m40"] > 0],
        "east_bank_wall_by_page": east_detail,
        "windows": window_rows,
        "frame325_cpu_interpolation_samples": samples_325,
        "shader_callgraph": shader_info,
    }
    return {
        "wall_static_pages.csv": serialize_csv(static_rows),
        "wall_windows.csv": serialize_csv(window_rows),
        "wall_materials_windows.csv": serialize_csv(mat_rows),
        "audit_summary.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
    }


def main():
    ap = argparse.ArgumentParser(description="Independent CPU wall audit (read-only verify by default).")
    ap.add_argument("--out-dir", type=pathlib.Path, default=None, help="Write outputs into this validated empty external directory.")
    ap.add_argument("--frozen-dir", type=pathlib.Path, default=HERE, help="Frozen directory to compare against in read-only mode.")
    args = ap.parse_args()

    if args.out_dir is not None:
        try:
            safe_dir = validate_safe_out_dir(
                args.out_dir,
                protected_roots=[HERE, args.frozen_dir],
                flag_name="--out-dir",
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)
        outputs = compute_all_outputs()
        try:
            ensure_empty_out_dir(safe_dir)
            for name, text in outputs.items():
                write_text_exclusive(safe_dir / name, text)
        except (ValueError, FileExistsError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)
        print(f"WALL_AUDIT_EMIT_OK out_dir={safe_dir}")
    else:
        outputs = compute_all_outputs()
        frozen_dir = args.frozen_dir.resolve()
        in_entries = parse_manifest_strict(frozen_dir / "inputs.sha256")
        out_entries = parse_manifest_strict(frozen_dir / "outputs.sha256")
        for p_str, exp_sha in PINNED_AUDIT_INPUTS.items():
            assert p_str in in_entries, f"inputs.sha256 missing pinned input {p_str}"
            assert in_entries[p_str] == exp_sha, f"inputs.sha256 hash drift for {p_str}"
        for name, text in outputs.items():
            assert name in out_entries, f"outputs.sha256 missing audit output {name}"
            path = frozen_dir / name
            assert path.is_file(), f"Missing frozen file: {path}"
            disk_bytes = path.read_bytes()
            expected_bytes = text.encode("utf-8")
            assert disk_bytes == expected_bytes, f"Content mismatch vs frozen file: {path}"
            assert hashlib.sha256(disk_bytes).hexdigest() == out_entries[name], f"outputs.sha256 mismatch for {name}"
        print(f"WALL_AUDIT_READONLY_VERIFY_OK frozen_dir={frozen_dir} files={len(outputs)}")


if __name__ == "__main__":
    main()
