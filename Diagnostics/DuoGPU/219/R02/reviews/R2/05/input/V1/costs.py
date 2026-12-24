"""Offline V-A changes in draw calls/index bytes/source vertices for V3's VO proof.

No access to device or app. Operates on the fixed 218 source manifest only.
Use 'python3 -B costs.py /path/to/verified/VO/run > metrics.csv'. Counts are
for participating facade pages only and are not GPU counters or timings.
"""
from __future__ import annotations
import argparse
import csv
from functools import lru_cache
import hashlib
from math import floor
from pathlib import Path
import frames
from struct import unpack_from, unpack, pack
import sys
import zlib

ROOT = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline")
LAYERS = [(150,1), (150,2), (152,3), (152,4), (150,5), (152,6), (150,7), (154,8)]


def packet(raw):
    """Rebuild face boundaries after append_city paging and Mesh::cluster.
    Each byte is a triangle's newly referenced vertices. Second triangle of
    a quad contributes its last vertex. It may not start or end a cut.
    """
    magic,nfaces,nv,ni=unpack_from("<8s3I",raw)
    if magic!=b"KOVIK005":
        raise ValueError("packet format")
    def page():
        first=0
        out=[]
        for _,data in sorted(bins.items()):
            end=first+len(data)*3
            out.append((first,end,2 if vertices<=65536 else 4,data))
            first=end
        return out
    def cell(x):
        return floor(unpack("<f",pack("<f",x/448.))[0])
    pos,vertices,vs,indices=20,0,0,0
    bins={}
    for _ in range(nfaces):
        if vertices>=1_000_000:
            yield page()
            bins,vertices={},0
        n,detail,k=raw[pos:pos+3]
        if n not in (3,4) or detail>3:
            raise ValueError("bad source face")
        x,_,z=unpack_from("<3f",raw,pos+6)
        key=(detail,cell(x),cell(z))
        if key not in bins:
            bins[key]=bytearray()
        bins[key].append(3)
        if n==4:
            bins[key].append(1)
        pos+=6+12*n+12*(24<=k<=27)
        vertices+=n
        vs+=n
        indices+=3*(n-2)
    if (nv,ni)!=(vs,indices):
        raise ValueError("packet truncated")
    if vertices:
        yield page()


def sources(root=ROOT):
    manifest=(root/"218.sha256").read_bytes()
    if hashlib.sha256(manifest).hexdigest()!="82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6":
        raise ValueError("218 manifest drift")
    pages=[[]]  # base city has no compact facade plan
    for atlas,n in LAYERS:
        rel=f"graphics/assets/atlas{atlas}/{n:02}.z"
        data=(root/"src218"/rel).read_bytes()
        if (hashlib.sha256(data).hexdigest()+"  "+rel+"\n").encode() not in manifest:
            raise ValueError(rel)
        pages.extend(packet(zlib.decompress(data)))
    return pages


def counter(pages):
    @lru_cache(maxsize=32768)
    def measure(page,tile,start,end,first,count):
        if not 1<=page<len(pages) or not 0<=tile<len(pages[page]):
            raise ValueError("unknown compact page or tile")
        lo,hi,width,data=pages[page][tile]
        if not (start==lo and end==hi and lo<=first<first+count<=hi and first%3==count%3==0):
            raise ValueError(f"source/slot mismatch: {page} {tile} {first} {count}")
        a=(first-lo)//3
        b=a+count//3
        if data[a]!=3 or (b<len(data) and data[b]!=3):
            raise ValueError("quad split")
        return width*count, sum(data[a:b])
    return measure


def totals(rows,measure):
    original=split=actual=ibytes=vertices=bytes_saved=vertices_saved=0
    old=kept=None
    for page,tile,start,end,first,count,plane in rows:
        b,v=measure(page,tile,start,end,first,count)
        if old!=(page,first):
            if old is not None and old>(page,first):
                raise ValueError("reorder or overlap")
            original+=1
            seen=suffix=False
        if plane:
            if not 1<=plane<=4 or b==count*2:
                raise ValueError("invalid candidate plane or short page")
            suffix|=seen
        elif suffix:
            raise ValueError("interior cut splits one A draw")
        else:
            seen=True
        split+=1
        old=(page,first+count)
        ibytes+=b
        vertices+=v
        if plane:
            bytes_saved+=b
            vertices_saved+=v
        else:
            actual+=kept!=(page,first)
            kept=old
    return original,split,actual,ibytes,bytes_saved,vertices,vertices_saved


def analyze(run, v3=None, i2=None, baseline=ROOT):
    proof=frames.load_v3(v3)
    proof["verify"](run,i2=i2)
    data=run/"data"
    measure=counter(sources(baseline))
    with (data/"v3.rows.csv").open(newline='') as f, (data/"route218.csv").open(newline='') as route:
        slots=csv.reader(f,strict=True)
        if next(slots)!=proof["ROWS"].split(","):
            raise ValueError("V3 row schema drift")
        def frame(serial,n):
            for i in range(n):
                row=tuple(map(int,next(slots)))
                if len(row)!=11 or row[:2]!=(serial,i) or (row[8] and row[9]) or row[10]<=0:
                    raise ValueError("stale or positive candidate")
                yield row[2:9]
        output=[]
        for r in csv.DictReader(route):
            serial=int(r["serial"])
            output.append((serial,(serial-61)/30,*totals(frame(serial,int(r["batches"])),measure)))
        if len(output)!=690 or next(slots,None) is not None:
            raise ValueError("incomplete or extra proof")
    w=csv.writer(sys.stdout,lineterminator="\n")
    w.writerow("serial,t,draw_A_VS_VO,logical_slots,draw_edge_proposal,index_bytes,proposed_omit_bytes,source_vertices,omit_vertices".split(","))
    w.writerows(output)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--i2",type=Path)
    parser.add_argument("--v3",type=Path)
    parser.add_argument("--baseline",type=Path,default=ROOT)
    opts=parser.parse_args()
    analyze(opts.run,opts.v3,opts.i2,opts.baseline)
