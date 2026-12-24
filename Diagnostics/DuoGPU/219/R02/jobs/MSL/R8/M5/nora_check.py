"""Nora production and export status negatives, full 690 serials on tiny CPU grids."""
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import json
import gi_negative as fixture
import gi_protocol as wire
from prepare import nora_record
from verify import check,read_json,digest,NORA


def main():
    root=Path(mkdtemp(prefix="nora-",dir=Path(__file__).parent/"tmp"))
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        fixture.make(root,"A-E",wire.family()[0],east=True)
        d=root/"A-E/data"
        files={s+".png":digest(d/(s+".png")) for s in NORA}
        rec=nora_record(d,files,True)
        check(len(rec["frames"])==34,"Nora frames")
        for name,key,value in (("nora219.json","selectors",0),("nora219.json","interrupted",True),("nora219.json","end_low_power",1),
                               ("nora219.json","recovery",True),("nora219.json","partial","fallback"),
                               ("nora219.json","seal","0"*16),("run.json","recovery",True)):
            target=d/name if name!="run.json" else d.parent/name
            old=target.read_bytes()
            v=read_json(target)
            (v["lab"] if key in ("partial","seal") else v)[key]=value
            target.write_text(json.dumps(v))
            fixture.seal(d.parent)
            try: nora_record(d,files,True)
            except ValueError: print("BLOCK",name,key)
            else: raise AssertionError("accepted corrupt "+key)
            target.write_bytes(old)
        print("OK 690 rows, Nora status and seal controls")


if __name__=="__main__":
    main()
