#!/usr/bin/env python3
"""Legacy 0.9.2 gallery on the original install. Use check-immersive.py --gallery for 0.9.3."""
import argparse
from pathlib import Path
import os
import secrets
import subprocess
import time

BUNDLE="org.skyarc.flightlab"
SHOTS=[
    ("IOS_SIM","267-iphone-deck",1,488,7),
    ("IOS_SIM","268-iphone-chase",13,265,1),
    ("VISION_SIM","269-vision-deck",1,466,7),
    ("VISION_SIM","270-vision-chase",12,251,2),
]


def run(*args):
    return subprocess.check_output(["xcrun","simctl",*map(str,args)],text=True,timeout=100).strip()


def capture(dir,dev,name,preset,tick,cam):
    report=Path(run("get_app_container",dev,BUNDLE,"data"))/"Documents"
    token=str(secrets.randbits(60))
    ready=report/f"flight-check-{token}.txt"
    try:
        run("launch","--terminate-running-process",dev,BUNDLE,
            "--id",token,"--capture","--freeze","--preset",preset,"--seek",tick)
        deadline=time.monotonic()+75
        while not ready.exists():
            if time.monotonic()>deadline:raise TimeoutError(name)
            time.sleep(.2)
        assert ready.read_text()==f"{tick} {cam} {preset}",(name,ready.read_text())
        time.sleep(1.2)
        dest=dir/(name+".png")
        run("io",dev,"screenshot","--type=png",dest)
        assert dest.stat().st_size>150000,name
    finally:
        subprocess.run(["xcrun","simctl","terminate",dev,BUNDLE],check=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    for key,name,preset,tick,cam in SHOTS:
        capture(args.output,os.environ[key],name,preset,tick,cam)
