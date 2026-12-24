"""Synthetic I2 schema test. No renderer or captured image is needed."""
import csv
from pathlib import Path
from tempfile import mkdtemp
from prepare import nora_record
from verify import NORA, digest, save, read_json
from gp import TICKS

HERE=Path(__file__).resolve().parent


def main():
    root=Path(mkdtemp(prefix="nora-",dir=HERE/"tmp"))
    d=root/"data"
    d.mkdir()
    sha=read_json(HERE/"fingerprints.json")["3"]["A"]
    meta=dict(run="cpu", arm="A",period=1,quality=1,build=219,mode="nora-photos")
    save(root/"run.json",meta)
    lib=dict(id=3,loaded=True,origin="A",note="",sha256=sha)
    lab=dict(actual="A",requested="A",resources="0"*16,post="f"*64,
             libs=dict(clear_dusk=lib,apple=dict(sha256="b"*64)))
    save(d/"nora219.json",dict(meta,build="219",lab=lab,model="fixture",gpu="fixture",os="fixture"))
    flight, trace, route = [], [], []
    for i in range(690):
        tick=i-60
        s=min(range(5),key=lambda n:abs(TICKS[n]-tick))
        base=dict(id=f"{s+1:02}",t=f"{tick/30:.5f}")
        flight.append(dict(base,status=4,rt=1,fx=1,period=1,quality=1,interrupted=0,weather=0,
                           mist_test=0,full_mirror=0,w=1536,h=1081,out_w=2853,out_h=2007,
                           scene=NORA[s],x=i,y=0,z=0,yaw=1,pitch=2,bank=3))
        trace.append(dict(base,serial=i+1,aircraft="Arc07",shot=int(tick in TICKS),
                          planar=0,cx=i,cy=2,cz=3,gear=0))
        route.append(dict(serial=i+1,requested="A",actual="A",arm="A",library_sha256=sha,
                          resources=lab["resources"],library_origin="A",library=3,planar=0))
    for name, rows in (("flight",flight),("nora",trace),("route218",route)):
        with (d/(name+".csv")).open("x") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    hashes={str(f.relative_to(root)):digest(f) for f in root.rglob("*") if f.is_file()}
    save(root/"complete.json",dict(run="cpu",hashes=hashes))
    observed=nora_record(d,{})
    if tuple(f["frame"] for f in observed["frames"].values())!=TICKS:
        raise ValueError("wrong frame stamps")
    try:
        nora_record(d,{"Nora-01.png":"a"*64})
    except KeyError:
        print("OK 690 synthetic rows and five poses; absent image receipt rejected",root)
    else:
        raise ValueError("accepted missing receipt")


if __name__=="__main__":
    main()
