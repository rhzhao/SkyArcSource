"""Replay immutable R2 material witnesses under the new alignment rule."""
from hashlib import sha256
from collections import defaultdict, Counter
import csv
from face_inventory import HERE, aligned, write


def main():
    r2 = HERE.parents[3]/"jobs/F1/R2/F1"
    manifest=(r2/"manifest.sha256").read_bytes()
    assert sha256(manifest).hexdigest()=="6288a0eb15dc4c9a52bc1bebeb6b57ab9614986ddc75eaa48ac240cc11c43de6"
    hashes={k:h for h,k in (line.split(None,1) for line in manifest.decode().splitlines())}
    for name in "tiles face_inventory emissive fixtures fused_inventory fused_seams light_sources lights near_pairs parked_instances parked_lights".split():
        f="evidence/"+name+".csv"
        assert sha256((r2/f).read_bytes()).hexdigest()==hashes[f]
        if name!="tiles":
            assert (HERE/f).read_bytes()==(r2/f).read_bytes()
    with (r2/"evidence/tiles.csv").open() as f:
        rows=list(csv.DictReader(f))
    pages=defaultdict(list)
    for r in rows:
        pages[r["page_0"]].append(r)
    total=Counter()
    for page, tiles in pages.items():
        entries=[((int(t["end"])-int(t["first"]))//3,set(map(int,t["materials"].split())),0) for t in tiles]
        flags=aligned(entries,tiles[0]["odd_u16_page"]=="1")
        for i,(t,flag) in enumerate(zip(tiles,flags)):
            tri=entries[i][0]
            if t["short_PSO"]!=str(int(flag)):
                assert flag and t["district"]=="02" and t["odd_u16_page"]=="1"
                total["recovered"]+=1
                total["tri"]+=tri
            t["short_PSO"]=int(flag)
            if t["district"]=="06":
                total["06_tiles"]+=1
                total["06_short"]+=flag
                total["06_tri"]+=tri
                total["06_short_tri"]+=tri*flag
    assert total["recovered"]==19 and total["tri"]==19924
    print("PASS R2 static ledger SHA and replay",dict(total))
    write("tiles"," ".join(rows[0]),[list(r.values()) for r in rows])


if __name__=="__main__":
    main()
