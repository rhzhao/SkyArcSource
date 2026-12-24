#!/usr/bin/env python3
"""Round-trip isolated GP220v2 raw four-word probes on tiny, independent CPU fixtures."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import struct
import zlib
import numpy as np
import ec32 as ec
import gi_protocol as wire
import gi_negative as fixtures
from r3_controls import blocked
from verify import check,read_json,save


def main():
    target=Path(__file__).parent/"tmp"
    target.mkdir(exist_ok=True)
    root=Path(mkdtemp(dir=target,prefix="ec-"))
    table=ec.assemble()["libraries"]
    source=wire.family(variant="GC3")[0]
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        for plane in ec.PLANES:
            group=plane[0]+"-E"
            fixtures.make(root,group,source)
            old=read_json(root/group/"data/21.gp219.json")
            run=old["run"]+"C"
            for k,row in old["lab"]["libs"].items():
                if row["loaded"] and row["id"]:
                    row["sha256"]=table[plane][str(row["id"])]
            sha=table[plane]["3"]
            old["lab"]["seal"]=wire.seal(old["lab"])
            old.update(schema="GP220-EC1",variant="GC3-EC",run=run,plane=plane,
                       seal=old["lab"]["seal"],library_sha256=sha,town_sha256=sha)
            a=np.zeros((2,3,4),"<u4")
            a[...,0]=0xb0000000
            a[...,3]=0x40010203
            a[1,2]=[0xb5000023,0x40c00000,0x47800000,0x43ccddff]
            raw=a.tobytes()
            old["payload_crc32"]=zlib.crc32(raw)
            header=f"GP220v2 3 2 1 21 1 3.60000 3 {sha} {'1'*16} 0 0 {run}\n"
            path=root/plane/"21.gp219"
            path.parent.mkdir()
            path.write_bytes(header.encode()+raw+struct.pack("<I",old["payload_crc32"]))
            save(path.with_suffix(".gp219.json"),old)
        first,second=[ec.raw(root/p/"21.gp219",p,table) for p in ec.PLANES]
        check(first[0]!=second[0] and first[1]==second[1] and
              ec.compare(first[2],second[2])["pixels"]==0,"bad EC round trip")
        for i in range(4):
            changed=[v.copy() for v in second[2]]
            changed[i][1,2]^=1
            r=ec.compare(first[2],changed)
            check(r["pixels"]==1 and r["first"]==[2,1] and sum(r["fields"].values())==1,
                  "lost raw word "+str(i))
            print("OK EC one-bit delta",i,r["fields"])
        for i,word in ((0,0xe5000023),(3,0x4f000000),(0,0xb5000032),(2,0x42140000)):
            changed=a.copy()
            changed[1,2,i]=word
            blocked(hex(word),lambda:ec.unpack(changed,[50,1,10]))
        side=path.with_suffix(".gp219.json")
        original=read_json(side)
        def refuse(label,record):
            side.write_text(json.dumps(record))
            blocked("EC "+label,lambda:ec.raw(path,plane,table))
        v1=deepcopy(original)
        lab=v1["lab"]
        del lab["seal_version"],lab["content"]
        lab["seal"]=v1["seal"]=wire.seal(lab)
        v1["inputs"]["sources"]["installed"]["content"]=None
        refuse("missing v2, null installed content",v1)
        for field,word in (("camera",2),(112,0),(119,1),(172,0),(182,1),
                           (103,0x3f800000),(44,0x7fc00000)):
            rec=deepcopy(original)
            state=rec["inputs"]
            state.update(planar=False,mirror=None)
            if field=="camera":
                state[field]=word
            else:
                state["globals"][field]=word
                state["shadow"]["globals"][field]=word
            refuse("invalid "+str(field),rec)
        side.write_text(json.dumps(original))
        path.write_bytes(path.read_bytes()[:-1]+bytes([path.read_bytes()[-1]^1]))
        blocked("EC CRC",lambda:ec.raw(path,plane,table))
        print("OK synthetic EC wire only",root)


if __name__=="__main__":
    main()
