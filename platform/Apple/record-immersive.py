#!/usr/bin/env python3
"""Record the real compositor on the booted visionOS simulator. QA head motion only."""
from pathlib import Path
import argparse
import os
import secrets
import signal
import subprocess
import time

app="org.skyarc.flightlab"
device=os.environ["VISION_SIM"]
parser=argparse.ArgumentParser()
parser.add_argument('out',type=Path)
parser.add_argument('--app',type=Path)
args=parser.parse_args()
args.out.mkdir(parents=True,exist_ok=True)
dest=args.out/'279-immersive.mp4'
if dest.exists():
    raise SystemExit(f'{dest} already exists. Choose a new folder for another run.')


def run(*argv):
    return subprocess.check_output(["xcrun","simctl",*map(str,argv)],text=True,timeout=90).strip()


bundle=args.app or Path(subprocess.check_output([Path(__file__).with_name("build-flight.sh"),"vision-sim"],
                        text=True).strip().splitlines()[-1])
run('install',device,bundle.resolve())
token=secrets.randbits(31)
data=Path(run("get_app_container",device,app,"data"))/"Documents"/f"immersive-{token}.log"
run('launch','--terminate-running-process',device,app,'--enter','--tour','--trace',token)
time.sleep(.8)
video=subprocess.Popen(["xcrun","simctl","io",device,"recordVideo","--codec=h264",dest])
try:
    deadline=time.monotonic()+45
    while True:
        if video.poll() is not None:
            raise RuntimeError("Simulator recording stopped early")
        trace=data.read_text() if data.exists() else ''
        if 'ended frames' in trace:
            assert 'present 900' in trace and 'fatal' not in trace and 'gpu-error' not in trace
            print(trace.splitlines()[-1])
            break
        if time.monotonic()>deadline:
            raise TimeoutError(trace[-800:])
        time.sleep(.2)
    time.sleep(1.5)
finally:
    if video.poll() is None:
        video.send_signal(signal.SIGINT)
        video.wait(timeout=40)
    run('terminate',device,app)
assert dest.stat().st_size>1000000 and video.returncode==0
print(f'{dest} {dest.stat().st_size} bytes')
