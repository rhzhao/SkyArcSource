"""F4 block only. No G3 combiner, device access, or edits to the parent."""
from hashlib import sha256
from pathlib import Path
import difflib
import json
import sys
import core
import glass_patch

HERE=Path(__file__).resolve().parent


def sha(raw):
    return sha256(raw).hexdigest()


def main():
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    base=core.D/"baseline/A1"
    lock={"sources":{}, "libraries":{}}
    files={}
    for name in ("glass_patch.py","glass.metal","core.py"):
        lock["sources"][name]=sha((HERE/name).read_bytes())
    for row in (base.parent/"A1.sha256").read_text().splitlines():
        digest,filename=row.split()
        src=(base/filename).read_text()
        lib=Path(filename).stem
        assert sha(src.encode())==digest
        block=glass_patch.glass_block
        assert block(src,"off")==""
        if lib not in core.HASHES:
            assert not block(src,"on") and not block(src,"split")
            continue
        split=block(src,"split")
        on=block(src)
        assert split.replace("f4GlassReturn","terrainReturn")==core._func(src,"terrainReturn")
        assert all(line.startswith("//") for line in on[:on.index("struct F4BedCross {")].splitlines())
        assert on.endswith("}") and on.count("Bounce f4GlassReturn(")==1
        assert all(k not in on for k in ("[[","duo219","scene_ray(","reliefHit(","city_ray(","f4GlassRay(","intersect(","discard_fragment(","fwidth("))
        a=core._func(src,"terrainReturn")
        b=core._func(on,"f4GlassReturn").replace("f4GlassReturn","terrainReturn")
        begin="    float _e7 = bed(h_4.xz,"
        finish="    metal::float3 n_30 = "
        assert a[:a.index(begin)]==b[:b.index("    F4BedCross heights =")]
        assert a[a.index(finish):]==b[b.index(finish):]
        assert on.count("f4BedUV(")==6 and on.count("f4Neighbor(")==5
        assert on.count("height.read(")==8 and "height.sample(" not in on
        lock["libraries"][lib]={"input":digest,"on":sha(on.encode()),"split":sha(split.encode())}
        for mode,body in (("split",split),("on",on)):
            full=(HERE/"evidence"/("Glass-"+mode)/filename).read_text()
            assert full==glass_patch.transform(src,mode)
            assert full.count(body+"\n\nBounce f4GlassRay(")==1
            assert full.count("f4GlassRay(o_3, ray_6, fp_2, dist_15, false,")==1
            assert full.count("f4GlassReturn(")==2
            files[mode+"/"+filename]=body.encode()
        for bad,mode in ((src+" ","on"),(full,"on"),(src,"GH")):
            try:
                block(bad,mode)
            except ValueError:
                continue
            raise AssertionError("drift/double application or bad mode accepted")
        print(lib,"PASS exact tested block, unchanged signature, hit and material tail",sha(on.encode()))
        if lib=="hardware":
            files["block.diff"]="".join(difflib.unified_diff(split.splitlines(True),on.splitlines(True),
                                    "split/hardware.metal","on/hardware.metal")).encode()
    assert len(lock["libraries"])==5
    files["fingerprints.json"]=(json.dumps(lock,sort_keys=True,indent=2)+"\n").encode()
    if "--emit" in sys.argv:
        core._stage(HERE/"gh",files)
    for name,data in files.items():
        assert (HERE/"gh"/name).read_bytes()==data
    print("PASS private blocks only, apple/post empty, drift, bad mode and double patch rejected")


if __name__=="__main__":
    main()
