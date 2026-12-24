#!/usr/bin/env python3
"""Check on-demand frames, three resolutions, and actual simulator screenshots."""
from pathlib import Path
import os, secrets, argparse, subprocess, time

bundle="org.skyarc.flightlab"
dev=os.environ['IOS_SIM']
scenes=[
    ("285-iphone-flightdeck",1,488,7,[]),
    ("286-iphone-chase",13,265,1,[]),
    ("287-iphone-controls",5,175,7,["--console","--dusk"]),
    ("290-iphone-waterfront",14,821,1,[]),
]
northern_scenes = [
    ("304-duo-pier", 15, 388, 1, []),
    ("305-duo-start", 16, 550, 0, []),
    ("313-approach-duo", 16, 1850, 7, ["--console"]),
    ("314-forest-duo", 17, 703, 1, []),
    ("343-duo-lake", 19, 585, 19, ["--station", 19]),
    ("344-duo-market", 15, 821, 16, ["--station", 16]),
    ("345-duo-lift", 19, 705, 22, ["--station", 22]),
]

def run(*args):
    return subprocess.check_output(["xcrun","simctl",*map(str,args)],text=True,timeout=90).strip()

def launch(flag,*args):
    data=Path(run("get_app_container",dev,bundle,"data"))/"Documents"
    token=secrets.randbits(60)
    report=data/f"flight-check-{token}.txt"
    run("launch","--terminate-running-process",dev,bundle,"--id",token,"--freeze",flag,*args)
    deadline=time.monotonic()+45
    while not report.exists():
        if time.monotonic()>deadline:raise TimeoutError(flag)
        time.sleep(.15)
    return report.read_text()

def validate(out):
    log=launch("--idle-test","--seek",488)
    rows={int(s.split(',')[0]):list(map(int,s.split(',')[1:])) for s in log.splitlines()}
    (out/"idle.csv").write_text("display,redraw,width,height,submitted,tick,pages\n"+log)
    assert len(rows)==80
    assert [i for i in range(1,68) if rows[i][0]]==[1,29,42,55]
    assert {rows[i][4] for i in range(2,69)}=={488}
    assert rows[40][5]==4
    # The Duo outer screen is 2034 pixels across, below the fine cap.
    # Only the 3D layer is scaled. Verify against the active native display.
    native=int(os.environ.get("SKYARC_SCREEN_WIDTH","2112"))
    assert [rows[i][1] for i in (2,42,55)]==[min(native,cap) for cap in (1536,2112,1536)]
    assert all(r[1]>r[2]>0 and r[1]%2==r[2]%2==0 for r in rows.values())
    assert rows[80][4]>488 and all(rows[i][0] for i in range(68,81))
    print("Pause: four draws over 67 callbacks including tap and two resolution changes, resume passed.")

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--app',type=Path)
    gallery = ap.add_mutually_exclusive_group()
    gallery.add_argument('--gallery',action="store_true")
    gallery.add_argument('--north',action="store_true", help="Capture the seven northern route views")
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.app:
        run("install",dev,args.app.resolve())
    try:
        validate(args.output)
        if args.gallery or args.north:
            for name,scene,tick,cam,flags in (northern_scenes if args.north else scenes):
                log=launch("--capture","--fine","--preset",scene,"--seek",tick,*flags)
                assert log==f"{tick} {cam} {scene}",(name,log)
                time.sleep(1.4)
                screen=os.environ.get("SKYARC_DISPLAY")
                display=[f"--display={screen}"] if screen else []
                run("io",dev,"screenshot",*display,"--type=png",args.output/f"{name}.png")
    finally:
        run("terminate",dev,bundle)
