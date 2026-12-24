#!/usr/bin/env python3
"""Exercise both installable applications on booted arm64 simulators."""
from pathlib import Path
import argparse
import math
import os
import secrets
import sys
import subprocess
import time

BUNDLE = "org.skyarc.flightlab"
HERE = Path(__file__).resolve().parent
columns = "frame tick camera state pages preset speed agl mach bank lever gear width height".split()


def run(*args):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=100).strip()


def audit(data):
    rows = [dict(zip(columns, map(float, row.split()))) for row in data.splitlines()]
    assert len(rows) == 121
    for index, row in enumerate(rows):
        assert row["frame"] == index and len(row) == len(columns)
        assert all(map(math.isfinite, row.values()))
        assert row["width"] > row["height"] > 200
    assert rows[5]["tick"] > rows[0]["tick"]
    assert [rows[f]["pages"] for f in (5,6,8,10)] == [0,1,5,13]
    assert rows[12]["camera"] == 1 and rows[56]["camera"] == 7
    assert int(rows[18]["state"]) & 1
    assert abs(rows[40]["bank"]) > .03 and rows[40]["lever"] > .8
    assert int(rows[44]["state"]) & 16 and rows[44]["gear"] > 0
    assert len({r["tick"] for r in rows[45:52]}) == 1
    assert rows[55]["tick"] > rows[51]["tick"]
    assert rows[59]["preset"] == 2 and rows[59]["gear"] == 1
    assert rows[64]["preset"] == 3 and rows[64]["agl"] > 3
    assert int(rows[66]["state"]) & 8
    assert rows[85]["tick"] == 251 and rows[85]["preset"] == 12
    assert rows[85]["camera"] == 2 and abs(rows[85]["mach"]-1) < .01
    assert rows[92]["preset"] == 13 and rows[92]["camera"] == 1
    assert rows[99]["camera"] == 7
    assert not int(rows[104]["state"]) & 1
    assert int(rows[107]["state"]) & 17 == 17
    assert rows[120]["tick"] > rows[112]["tick"]
    return rows


def check(name, udid, app, dest):
    print(f"Installing {name}", flush=True)
    run("install", udid, str(app))
    data = Path(run("get_app_container",udid,BUNDLE,"data")) / "Documents"
    token = str(secrets.randbits(60))
    result = data / f"flight-check-{token}.txt"
    try:
        run("launch","--terminate-running-process",udid,BUNDLE,"--verify","--id",token)
        deadline = time.monotonic()+90
        while not result.exists() or len(result.read_text().splitlines()) < 121:
            if time.monotonic()>deadline:
                raise TimeoutError(f"{name} did not finish its drawable sequence")
            time.sleep(.25)
        raw = result.read_text()
        filename = dest / (name+".csv")
        filename.write_text(",".join(columns)+"\n"+raw.replace(" ",","))
        rows = audit(raw)
        size = "%dx%d"%(rows[0]["width"],rows[0]["height"])
        print(f"{name} {size} passed 121 presented frames · 3 panels, handover, thrust, bank, gear, pause, approach, volume, wake, pedestal and restart",flush=True)
    finally:
        subprocess.run(["xcrun","simctl","terminate",udid,BUNDLE],check=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    ap.add_argument("--apps",type=Path,help="Parent of iphone-sim and vision-sim app folders")
    args=ap.parse_args()
    args.output.mkdir(exist_ok=True,parents=True)
    for key,device in (("iphone-sim","IOS_SIM"),("vision-sim","VISION_SIM")):
        target=os.environ[device]
        bundle=args.apps/key/"SkyArc.app" if args.apps else Path(subprocess.check_output([HERE/"build-flight.sh",key],text=True).strip().splitlines()[-1])
        if key=="vision-sim":
            subprocess.run([sys.executable, HERE/"check-immersive.py",args.output,
                            "--app",bundle],check=True)
        else:
            check(key,target,bundle,args.output)
