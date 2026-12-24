"""Offline CPU negative controls for F-group independent review of E1 v6.
Writes ONLY inside D/review/e1-v6-neon/work. Never touches E1, E2, f230, or devices.
"""
from pathlib import Path
import csv
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import struct
import zlib

REVIEW = Path(__file__).resolve().parent
WORK = REVIEW / "work"
E1 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1")
V6 = E1 / "samples/v6"

os.environ["TMPDIR"] = str(REVIEW / "tmp")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

collect232 = runpy.run_path(str(E1 / "collect232.py"))
compare232 = runpy.run_path(str(E1 / "compare232.py"))
validator_path = V6 / "duo-nora.py"
validator_sha = hashlib.sha256(validator_path.read_bytes()).hexdigest()
bundle = json.loads((V6 / "SYNTHETIC-ONLY-BUNDLE.json").read_text())
duo = runpy.run_path(str(validator_path))


def crc_hex(data: bytes) -> str:
    return f"{zlib.crc32(data):08x}"


def sha_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def f32bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def clone_run(src_name: str, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    src = V6 / src_name
    for item in src.iterdir():
        if item.name == "record.json":
            continue
        subprocess.run(["cp", "-cR", str(item), str(dst / item.name)], check=True)


def reseal_app_and_record(folder: Path, opts: dict):
    data = folder / "data"
    app = json.loads((data / "nora219.json").read_text())
    for k in list(app["files_crc32"]):
        raw = (data / k).read_bytes()
        app["files_crc32"][k] = crc_hex(raw)
        if "files_sha256" in app:
            app["files_sha256"][k] = sha_hex(raw)
    (data / "nora219.json").write_text(json.dumps(app, sort_keys=True, indent=2))
    res = collect232["check"](folder, **opts)
    rec = dict(**res, hashes=collect232["hashes"](folder))
    (folder / "record.json").write_text(json.dumps(rec, sort_keys=True, indent=2))
    res2 = collect232["extra"](folder, **opts)
    return res, res2


def mutate_jsonl(folder: Path, fn):
    p = folder / "data/capture232.jsonl"
    rows = [json.loads(line) for line in p.read_text().splitlines()]
    for r in rows:
        fn(r)
    p.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))


def opts_copy():
    return dict(
        bundle=json.loads(json.dumps(bundle)),
        validator=validator_path,
        validator_sha256=validator_sha,
        candidate="FN",
    )


def run_group_case(name: str, srcs: list[str], mutator, do_compare: bool = True):
    base = WORK / name
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    opts = opts_copy()
    folders = []
    for idx, src in enumerate(srcs):
        dst = base / src
        clone_run(src, dst)
        mutator(dst, idx)
        folders.append(dst)
    try:
        for f in folders:
            reseal_app_and_record(f, opts)
        cmp_res = compare232["compare"](folders, **opts) if do_compare else None
        out = dict(
            case=name,
            sources=srcs,
            accepted_by_check_and_extra=True,
            accepted_by_compare=bool(cmp_res) if do_compare else None,
            comparison=cmp_res["comparison"] if cmp_res else None,
            pairs_equal=[p["decoded_equal"] for p in cmp_res["pairs"]] if cmp_res else None,
            sample_record_sha=sha_hex((folders[0] / "record.json").read_bytes()),
        )
    except Exception as e:
        out = dict(
            case=name,
            sources=srcs,
            accepted_by_check_and_extra=False,
            accepted_by_compare=False,
            error=str(e),
        )
    print(name, "->", "FALSE-ACCEPTED" if out["accepted_by_check_and_extra"] else f"rejected: {out.get('error')}", flush=True)
    return out


# Mutators
def m_empty_mirror(folder, idx):
    mutate_jsonl(folder, lambda r: r["binding"].__setitem__("draws_mirror", []))


def m_drop_page0(folder, idx):
    mutate_jsonl(
        folder,
        lambda r: r["binding"].__setitem__(
            "draws_main", [d for d in r["binding"]["draws_main"] if d[0] != 0]
        ),
    )


def m_corrupt_uniforms(folder, idx):
    def fn(r):
        for side in ("main", "mirror"):
            v = r["binding"][side]
            g = v["globals"]
            for k in range(32, 80):
                g[k] = 0
            g[88], g[89], g[90] = f32bits(0.0), f32bits(-1.0), f32bits(0.0)
            g[146] = f32bits(99.0)
            g[179] = f32bits(0.0)
            g[180] = f32bits(1.0)
            g[183] = f32bits(1.0)
            for k in range(188, 192):
                g[k] = 0
            v["sizes20"][0] = 16
            v["sizes20"][2] = 16
    mutate_jsonl(folder, fn)


def m_empty_vehicles_fine(folder, idx):
    def fn(r):
        r["binding"]["vehicles"] = []
        r["binding"]["fine"] = []
        r["binding"]["active"] = [0]
    mutate_jsonl(folder, fn)
    log = folder / "launch.log"
    lines = []
    for line in log.read_text().splitlines():
        if line.startswith("S07Tiles "):
            pre, _ = line.split(" active=", 1)
            line = pre + " active=[0]"
        lines.append(line)
    log.write_text("\n".join(lines) + "\n")


def m_undisplayed_captured(period):
    def inner(folder, idx):
        captured_serials = {s for _, s, _, _ in duo["expected232"](period)}
        fp = folder / "data/flight.csv"
        with fp.open() as f:
            reader = list(csv.DictReader(f))
            fnames = reader[0].keys()
        for row_i, row in enumerate(reader, 1):
            if row_i in captured_serials:
                row["present_s"] = "0.00000000"
        with fp.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fnames)
            w.writeheader()
            w.writerows(reader)
        np = folder / "data/nora.csv"
        with np.open() as f:
            reader = list(csv.DictReader(f))
            nnames = reader[0].keys()
        for row in reader:
            if int(row["serial"]) in captured_serials:
                row["displayed"] = "0"
        with np.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=nnames)
            w.writeheader()
            w.writerows(reader)
    return inner


def m_reversed_cooldown(folder, idx):
    ep = folder / "ended.json"
    ended = json.loads(ep.read_text())
    ended["epoch"] = [300.0, 200.0, 100.0][idx]
    ep.write_text(json.dumps(ended, sort_keys=True, indent=2))
    for side in ("before", "after"):
        p = folder / f"{side}.json"
        obj = json.loads(p.read_text())
        obj["pin"] = "a" * 64
        p.write_text(json.dumps(obj, sort_keys=True, indent=2))


def m_skips_mismatch(folder, idx):
    if idx != 1:
        return
    fp = folder / "data/flight.csv"
    with fp.open() as f:
        reader = list(csv.DictReader(f))
        fnames = reader[0].keys()
    reader[324]["skips"] = "99"
    with fp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fnames)
        w.writeheader()
        w.writerows(reader)


def m_hardware_unloaded(folder, idx):
    p = folder / "data/nora219.json"
    app = json.loads(p.read_text())
    old_hw = app["lab"]["libs"]["hardware"]["sha256"]
    old_origin = app["lab"]["libs"]["hardware"]["origin"]
    app["lab"]["libs"]["hardware"] = dict(
        error="", id=1, loaded=False, note="", origin="-", sha256=""
    )
    new_seal = duo["generation"](app["lab"])
    app["lab"]["seal"] = new_seal
    p.write_text(json.dumps(app, sort_keys=True, indent=2))
    mutate_jsonl(folder, lambda r: r.__setitem__("seal", new_seal))
    log = folder / "launch.log"
    txt = log.read_text().replace(f" hardware={old_origin}:{old_hw} ", " hardware=-:- ")
    log.write_text(txt)


def main():
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    results = []

    dusk_pair = ["TEST-DUSK", "TEST-DUSK-FN"]
    day_single = ["TEST-DAY"]
    day_triplet = ["TEST-DAY", "TEST-DAY-FN", "TEST-DAY-F2"]

    # All 8 counterexamples verified end-to-end (check + extra + compare) on dusk pair (5 frames, fast)
    results.append(run_group_case("FA1_dusk_empty_draws_mirror", dusk_pair, m_empty_mirror, True))
    results.append(run_group_case("FA2_dusk_drop_page0_draws_main", dusk_pair, m_drop_page0, True))
    results.append(run_group_case("FA3_dusk_corrupt_uniforms_sizes20", dusk_pair, m_corrupt_uniforms, True))
    results.append(run_group_case("FA4_dusk_empty_vehicles_fine_active0", dusk_pair, m_empty_vehicles_fine, True))
    results.append(run_group_case("FA5_dusk_undisplayed_captured", dusk_pair, m_undisplayed_captured(1), True))
    results.append(run_group_case("FA6_dusk_reversed_cooldown_pin", dusk_pair, m_reversed_cooldown, True))
    results.append(run_group_case("FA7_dusk_cross_run_skips_mismatch", dusk_pair, m_skips_mismatch, True))
    results.append(run_group_case("FA8_dusk_hardware_lib_unloaded", dusk_pair, m_hardware_unloaded, True))

    # Full 123-frame two60 day-triplet proof on FA1 + single-run two60 proof on FA2/FA3/FA5
    results.append(run_group_case("FA1_day_two60_triplet_empty_draws_mirror", day_triplet, m_empty_mirror, True))
    results.append(run_group_case("FA3_day_two60_single_corrupt_uniforms", day_single, m_corrupt_uniforms, False))
    results.append(run_group_case("FA5_day_two60_single_undisplayed_captured", day_single, m_undisplayed_captured(0), False))

    out = REVIEW / "false_acceptance_results.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print("DONE", len(results), "cases written to", out, flush=True)


if __name__ == "__main__":
    main()
