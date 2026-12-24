"""FX09. Compare completed Nora PNGs in place. Writes no images or files.

Run with python3 -B audit.py > result.json in jobs/FX09. Input defaults to
../../stock. Supply a sibling stock path and --quality 2 for another capture.
"""
import argparse
import csv
import hashlib
import io
import json
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image

PHOTOS = (150, 264, 429, 504)
ARMS = {"A": ("A", "photo", "orig", "AA"),
        "dark": ("A", "dark", "sea", "AA"),
        "Lake": ("Lake", "photo", "lake", "Lake"),
        "B": ("B", "photo", "candidate", "M03stable")}
SYNC = "serial id frame t x y z cx cy cz speed agl bank throttle gear lib quality period".split()
ROUTE = "4d89f16a4a1a1ba93cc52c95e61ebf5ff981c0d90458a77728bbc0f2d0bb601e"


def require(test, reason):
    if not test:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def ranges(rows):
    result = []
    for flags, group in groupby(rows, lambda r: tuple(int(r[c]) for c in ("proof", "skip", "planar"))):
        g = list(group)
        result.append([int(g[0]["frame"]), int(g[-1]["frame"]), *flags])
    return result


def inspect(root, period, q):
    lib = ("hardware" if q == 2 else ("clear_dusk" if period else "daylight"))
    name = lib + ".metal"
    shape = (2853, 2007) if q == 2 else (1536, 1081)
    paths = {a: root / "nora" / f"{key}-{period}-{q}-{mode}-{tag}"
             for a, (key, mode, tag, _) in ARMS.items()}
    absent = [str(path) for path in paths.values() if not (path / "ok").is_file()]
    if absent:
        return {"missing_ok": absent}
    manifest = {file: digest for digest, file in (s.split() for s in (root / "A1.sha256").read_text().splitlines())}
    route = "graphics/src/apple/route/nora.rs"
    require(all(sha((root / folder / route).read_bytes()) == ROUTE for folder in ("lab", "frozen")), route)
    arms, rows, metas = {}, {}, {}
    for a, path in paths.items():
        meta = metas[a] = json.loads((path / "run.json").read_text())
        require(meta["spec"].replace(":", "-") == path.name and meta["aircraft"] == "Arc07", path)
        require(meta["route"] == ROUTE and meta["exe"] == metas["A"]["exe"], path)
        source = root / "proof" / ARMS[a][-1] / name
        require(meta["libs"][name] == sha(source.read_bytes()), source)
        with (path / "raw.csv").open(newline="") as f:
            data = rows[a] = list(csv.DictReader(f))
        require([int(r["frame"]) for r in data] == list(range(-60, 630)), path)
        for r, base in zip(data, rows["A"]):
            require(all(r[c] == base[c] for c in SYNC), (path, r["serial"]))
            require(r["lib"] == lib and int(r["quality"]) == q and int(r["period"]) == period, path)
            require(int(r["proof"]) == (a == "B"), path)
            require(int(r["skip"]) in (0, 1) and int(r["planar"]) in (0, 1), path)
            require(not (int(r["skip"]) and int(r["planar"])), path)
        log = (path / "log").read_text()
        # The two unrecorded Mac warm-up encodes precede the first raw frame.
        pre, init, post = log.partition("Scene initialization Completed")
        require(init and "test result: ok" in post, path)
        init_clears = pre.count("211 clear elided mirror")
        require(init_clears == 2 * int(data[0]["skip"]), path)
        clears = post.count("211 clear elided mirror")
        require(clears == sum(int(r["skip"]) for r in data), path)
        require(f'{lib} {shape[0]}x{shape[1]}' in log and 'Metal hardware RT' in log, path)
        arms[a] = {"path": str(path), "lib_hash": meta["libs"][name], "clear_log": clears, "init_clears": init_clears,
                   "segments_first_last_proof_skip_planar": ranges(data),
                   "planar_postlead": sum(int(r["planar"]) for r in data[60:]),
                   "raw_sha256": sha((path / "raw.csv").read_bytes())}
    require(manifest == metas["A"]["libs"] == metas["dark"]["libs"], "A/dark differ from A1")
    diag = json.loads((root / "proof/Lake/diagnostic.json").read_text())
    require(diag["source"] == metas["A"]["libs"] and diag["base"] == "AA", "Lake lineage")
    summary = {"period": period, "quality": q, "library": lib, "shape": shape,
               "exe": metas["A"]["exe"], "route": ROUTE, "arms": arms, "photos": {}}
    for i, frame in enumerate(PHOTOS, start=1):
        label = f"{i:02}"
        capture = rows["A"][frame + 60]
        require(capture["id"] == label, label)
        require(int(capture["serial"]) == frame + 61, label)
        entry = summary["photos"][label] = {c: capture[c] for c in "frame serial t cx cy cz agl".split()}
        images = {}
        for a, path in paths.items():
            file = path / f"{label}.png"
            raw = file.read_bytes()
            with Image.open(io.BytesIO(raw)) as image:
                require(image.size == shape and image.mode == "RGBA", file)
                images[a] = np.asarray(image)
            row = rows[a][frame + 60]
            entry[a] = {"png_sha256": sha(raw), "pending": int(row["pending"]),
                        "skip": int(row["skip"]), "planar": int(row["planar"])}
        masks = {}
        for a in ("dark", "Lake", "B"):
            record, masks[a] = compare(images["A"], images[a])
            entry[a].update(record)
        for a, b in (("dark", "Lake"), ("dark", "B"), ("Lake", "B")):
            entry[f"{a}_{b}_overlap"] = int((masks[a] & masks[b]).sum())
    return summary


def box(mask):
    ys = np.flatnonzero(mask.any(axis=1))
    if not len(ys):
        return None
    xs = np.flatnonzero(mask.any(axis=0))
    return [int(xs[0]), int(ys[0]), int(xs[-1]), int(ys[-1])]


def compare(a, b):
    d = np.abs(np.subtract(b, a, dtype=np.int16))
    m = d[..., :3].max(axis=2)
    mask = m != 0
    changed = int(mask.sum())
    record = {"pixels": changed, "percent": round(100 * changed / m.size, 6),
              "peak": int(m.max()), "gt1": int((m > 1).sum()), "gt8": int((m > 8).sum()),
              "alpha_changes": int((d[..., 3] != 0).sum()), "box_xyxy": box(mask),
              "box_gt8": box(m > 8), "mae_rgb": round(float(d[..., :3].mean()), 8)}
    if changed:
        y, x = np.unravel_index(m.argmax(), m.shape)
        record.update(peak_xy=[int(x), int(y)], peak_A=a[y, x, :3].tolist(),
                      peak_variant=b[y, x, :3].tolist())
        # Densest non-overlapping 32x32 block in the changed-pixel support.
        tile = np.add.reduceat(np.add.reduceat(mask.astype(np.int32),
                              np.arange(0, mask.shape[0], 32), axis=0),
                              np.arange(0, mask.shape[1], 32), axis=1)
        yy, xx = np.unravel_index(tile.argmax(), tile.shape)
        record["densest_32_xy_count"] = [int(xx * 32), int(yy * 32), int(tile.max())]
        if changed <= 20:
            record["all_xy_max"] = [[int(x), int(y), int(m[y, x])] for y, x in zip(*np.nonzero(mask))]
    return record, mask


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[2] / "stock")
    cli.add_argument("--quality", type=int, choices=[1, 2], default=1)
    args = cli.parse_args()
    results = [inspect(args.root, p, args.quality) for p in (1, 0)]
    print(json.dumps(results, indent=2, allow_nan=False))
