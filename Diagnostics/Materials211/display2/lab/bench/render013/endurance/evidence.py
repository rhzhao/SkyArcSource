"""Offline audit of the 186–188 paired tests. Never opens a device."""
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from statistics import median

from gate import report
from reduce import read, write

E = Path(os.environ["E"])
P = E / "phone"
O = Path(os.environ["O"])


def pairs(names):
    rows = []
    for name in names:
        path = P / name
        run = json.loads((path / "run.json").read_text())
        group = read(path / "pairs.csv")
        slots = read(path / "slots.csv")
        assert run["build"] == 187
        assert len(slots) == len(group) * 4
        for i, row in enumerate(group):
            assert int(row["first_step"]) == i * 4
            four = slots[i * 4:i * 4 + 4]
            assert row["order"] == "".join(r["variant"] for r in four)
            assert all((r["arm"], r["id"]) == (row["arm"], row["id"]) for r in four)
            assert all(int(r["slot"]) == j for j, r in enumerate(four))
            if row["arm"] in ("A", "T"):
                rows.append(row)
    return rows


def summarize():
    paths = ["tHot1", "tHot2"]
    flight = pairs(paths)
    assert len(flight) == 36
    gates = report([P / n for n in paths])
    assert len(gates) == 3 and all(row["pass_screen"] for row in gates)
    write(E / "tScreen.csv", gates)
    write(E / "tFlightPairs.csv", flight)
    stages = pairs(["tCost", "tCostR", "tStages", "tStageR", "tStabilize"])
    write(E / "tStagesPairs.csv", stages)
    result = []
    for kind, data, key, scale in [
        ("presentation", flight, "delta_fps", 1),
        ("main_fragment", stages, "delta_main_f_ms", -1),
    ]:
        for shot in ("48", "49", "54"):
            group = [r for r in data if r["id"] == shot and r["heat"] == "2"]
            controls = [r for r in group if r["arm"] == "A" and int(r["valid"])]
            tested = [r for r in group if r["arm"] == "T"]
            valid = [r for r in tested if int(r["valid"])]
            gains = [scale * float(r[key]) for r in valid]
            record = dict(
                metric=kind, id=shot, heat=2, controls=len(controls),
                samples=len(tested), used=len(valid),
                ATTA=sum(r["order"] == "ATTA" for r in valid),
                TAAT=sum(r["order"] == "TAAT" for r in valid),
                median_gain=median(gains), percent=median(float(r["gain_pct"]) for r in valid),
                noise=max(abs(float(r[key])) for r in controls),
                min_gain=min(gains), max_gain=max(gains),
                median_all=median(scale * float(r[key]) for r in tested),
            )
            result.append(record)
            print(kind, shot, *(round(v, 3) if isinstance(v, float) else v for v in list(record.values())[3:]))
    write(E / "attribution.csv", result)
    seen = defaultdict(list)
    for name in ["tNight", "isolate49", "tPan"]:
        path = P / name
        for r in read(path / "pixels.csv"):
            if r["arm"] != "T":
                continue
            assert int(r["changed"]) == 0
            for key in ("reference", "file"):
                image = (path / "data" / r[key]).read_bytes()
                assert hashlib.sha256(image).hexdigest() == r["baseline"]
            seen[r["id"], r["t"]].append(name)
    assert len(seen) >= 70
    print("T matches, total & distinct poses", sum(map(len, seen.values())), len(seen))
    write(E / "coverage.csv", [
        dict(id=i, t=t, batches=" ".join(runs))
        for (i, t), runs in sorted(seen.items())
    ])


def mac():
    import numpy as np
    dirs = [E / name for name in ("mac185", "repeat185", "mac188", "repeat188")]
    files = sorted(p.name for p in dirs[0].glob("*.bgra"))
    assert len(files) == 96
    rows = []
    for name in files:
        images = [np.fromfile(d / name, dtype=np.uint8).reshape(-1, 4)[:, :3].astype(np.int16) for d in dirs]
        assert all(len(a) == 1536 * 1081 for a in images)
        row = {"file": name}
        for k, i, j in [("original", 0, 1), ("release", 2, 3), ("cross", 0, 2), ("repeat_cross", 1, 3)]:
            delta = np.abs(images[i] - images[j]).max(axis=1)
            row[k + "_changed"] = int((delta > 0).sum())
            row[k + "_peak"] = int(delta.max())
        rows.append(row)
    write(E / "macRepeat.csv", rows)
    for k in ("original", "release", "cross", "repeat_cross"):
        print(k, sum(r[k + "_changed"] == 0 for r in rows), sum(r[k + "_changed"] for r in rows), max(r[k + "_peak"] for r in rows))


def first_city():
    # A missing presentation in a non-city leg invalidates the whole-route
    # result. Keep only fully observed city groups, never reconstruct time.
    import runpy
    analyze = runpy.run_path(str(Path(__file__).resolve().parents[3] / "platform/Apple/duo-results.py"))["analyze"]
    [path] = list((P / "release").glob("timing-188-*/data"))
    raw = read(path / "flight.csv")
    missing = [r for r in raw if float(r["t"]) >= 0 and float(r["present_s"]) <= 0]
    assert len(missing) == 3 and all(r["id"] == "28" and r["city"] == "0" for r in missing)
    write(E / "missing28.csv", missing)
    city = [{k: v if k in ("id", "scene") else float(v) for k, v in r.items()}
            for r in raw if int(r["city"]) and float(r["t"]) >= 0]
    assert len({r["id"] for r in city}) == 32
    assert all(a["present_s"] < b["present_s"] for a, b in zip(city, city[1:]))
    assert all([r[k] for k in "quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status".split()]
               == [1, 1, 1, 1536, 1081, 2853, 2007, 0, 0, 0, 0, 4] for r in city)
    summary = []
    for i in (-1, 0, 1, 2, 3):
        row = analyze([r for r in city if i == -1 or r["period"] == i])
        assert row["missing"] == row["bad_gpu"] == 0
        summary.append(dict(period=i, **row))
    write(E / "firstCityOnly.csv", summary)


def route():
    import runpy
    analyze = runpy.run_path(str(Path(__file__).resolve().parents[3] / "platform/Apple/duo-results.py"))["analyze"]
    rows = []
    for build, folder in [(185, O / "phone"), (188, P / "validated")]:
        [path] = list(folder.glob(f"timing-{build}-*/data"))
        raw = read(path / "flight.csv")
        assert all([r[k] for k in "quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status".split()]
                   == "1 1 1 1536 1081 2853 2007 0 0 0 0 4".split() for r in raw)
        valid = [{k: v if k in ("id", "scene") else float(v) for k, v in r.items()} for r in raw if float(r["t"]) >= 0.]
        assert list(dict.fromkeys(r["id"] for r in valid)) == [f"{i:02}" for i in range(1, 57)]
        assert all(r["present_s"] > 0 for r in valid)
        assert all(a["present_s"] < b["present_s"] for a, b in zip(valid, valid[1:]))
        for idx in range(4):
            assert len({r["id"] for r in valid if r["city"] and int(r["period"]) == idx}) == 8
        summary = read(path / "results.csv")
        for r in summary:
            if r["id"] == "city" or r["id"] in ("48", "49", "54", "06", "07", "20", "21", "34", "35"):
                print(build, *(r[k] for k in "id period fps worst_1s p95 thermal_min thermal_max".split()))
            rows.append(dict(build=build, **r))
        overall = analyze(valid)
        print(build, "overall", overall)
        assert overall["missing"] == overall["bad_gpu"] == 0
        rows.append(dict(build=build, id="route", period="合计", scene="全航线", **overall))
    write(E / "route.csv", rows)


if __name__ == "__main__":
    import sys
    for arg in sys.argv[1:]:
        {"first": first_city, "pairs": summarize, "mac": mac, "route": route}[arg]()
