"""Offline F4 R7 source checks. Invoked only from this isolated job."""
import difflib
import json
import re
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent
from unittest.mock import patch as mock
import core as c
import glass_patch
import patch

J=Path(__file__).resolve().parent
B=c.D/"baseline/A1"
T=J/"tmp"
ARMS={"F4":patch.transform, "Pave":patch.transform_pave, "Far":patch.transform_far,
      "Sand":patch.transform_sand, "City":patch.transform_city, "Runway":patch.transform_runway,
      "FarNight":patch.transform_far_night, "Glass":glass_patch.transform,
      "GlassVolatile":glass_patch.transform_volatile}


def sha(raw):
    return sha256(raw).hexdigest()


def reject(func,*args,err=ValueError):
    try:
        func(*args)
    except err:
        return
    raise AssertionError("unexpected acceptance")


def identity_checks():
    # No writing to any real clone. Model only the resolved bench path.
    with mock.object(c,"_bench",return_value=T),mock.object(c,"_stage") as stage,mock.object(Path,"mkdir") as mkdir:
        for name,arms in (("../F4",{"F4":patch.transform}),("/bad",ARMS),
                          ("F4-R7",{"F4":glass_patch.transform}),
                          ("F4-R7",{"F4":patch.transform_rock_pair}),
                          ("F4-R7",{"F4":patch.transform,"Pave":patch.transform_pave}),
                          ("F4-R7",ARMS)):
            reject(c.publish,J,name,arms,err=TypeError)
        with mock.object(c,"HERE",T):
            reject(c.publish,J,err=FileNotFoundError)
        stage.assert_not_called()
        mkdir.assert_not_called()


def sealed_identity():
    identity_checks()
    raw=(J/"evidence/status.json").read_bytes()
    assert sha(raw)==c.STATUS
    actual=json.loads(raw)
    assert actual["eligible_for_pack"]==[] and "F4" in actual["offline_only"]
    assert len(c._checked_sources(actual))==10
    read=Path.read_bytes
    with mock.object(c,"_bench",return_value=T),mock.object(c,"_stage") as stage,mock.object(Path,"mkdir") as mkdir:
        # Only the status may be read before permission is established.
        with mock.object(c,"_checked_sources",side_effect=AssertionError("loaded unapproved source")):
            reject(c.publish,J,err=PermissionError)
            with mock.object(patch,"_core",return_value=c):
                reject(patch.apply,J,err=PermissionError)
            # Re-pin a *test-only* digest so hash failure cannot mask a policy bug.
            for permitted,blocked in (([],None),(["F40"],None),(["F4-on"],None),
                                      (["F4"],"offline_only"),(["F4"],"quarantined"),(["F4"],"retired"),
                                      ("F4",None),(["F4","F4"],None),(None,None)):
                status=json.loads(raw)
                status["offline_only"].remove("F4")
                if blocked: status[blocked].append("F4")
                status["eligible_for_pack"]=permitted
                if permitted is None: del status["eligible_for_pack"]
                test=json.dumps(status).encode()
                with mock.object(c,"STATUS",sha(test)),mock.object(Path,"read_bytes",return_value=test):
                    reject(c.publish,J,err=PermissionError if blocked or permitted in ([],["F40"],["F4-on"]) else ValueError)
        # Tampering with the real status must fail the fingerprint first.
        with mock.object(Path,"read_bytes",return_value=raw+b" "):
            reject(c.publish,J)
        # Check the underlying evidence without invoking or enabling publication.
        for target in ("mask_edges.log","patch.py","evidence/F4-on/hardware.metal"):
            def bad(path):
                if path==J/target:
                    if target.endswith(".metal"):
                        return read(J/"evidence/Glass-on/hardware.metal")
                    return read(path)+b" "
                return read(path)
            with mock.object(Path,"read_bytes",bad):
                reject(c._checked_sources,actual)
        stage.assert_not_called()
        mkdir.assert_not_called()
    print("PASS unlisted F4 refused via publish/apply before regeneration or write; 9 repinned denial cases; no mkdir/stage")
    print("PASS ten pinned sources read-only, stale policy/mask/patch and substitute Glass rejected")


def atomic_checks():
    identity_checks()
    print("PASS reject wrong path, alias, mixed arms and missing policy before write")
    reject(glass_patch.apply,None)  # quarantined before any I/O
    for fn in (patch.apply,glass_patch.apply):
        reject(fn,J)
        reject(fn,c.D/"baseline/src218")
    trial=Path(tempfile.mkdtemp(dir=T))/"batch"
    paths={f"arm{i//5}/{i}.metal":str(i).encode() for i in range(10)}
    original=Path.open
    def fault(path,*args,**kwargs):
        if path.name=="5.metal":
            raise OSError("injected write failure")
        return original(path,*args,**kwargs)
    read=Path.read_bytes
    def corrupt(path):
        return b"bad" if path.name=="2.metal" else read(path)
    for method,handler in (("open",fault), ("read_bytes",corrupt)):
        with mock.object(Path,method,handler):
            reject(c._stage,trial,paths,err=OSError)
        assert not list(trial.parent.glob(".f4-unpublished-*"))
        assert not trial.exists()
    rename=c._rename_exclusive
    inodes=[]
    def race(stage,target):
        target.mkdir()
        inodes.append(target.stat().st_ino)
        rename(stage,target)  # the kernel, not the mock, must reject replacement
    with mock.object(c,"_rename_exclusive",race):
        reject(c._stage,trial,paths,err=FileExistsError)
    assert inodes==[trial.stat().st_ino] and not list(trial.iterdir())
    assert not list(trial.parent.glob(".f4-unpublished-*"))
    trial=trial.parent/"retry"
    cleanup=c.shutil.rmtree
    def fail_cleanup(path):
        cleanup(path)
        raise RuntimeError("injected cleanup failure")
    with mock.object(c.shutil,"rmtree",fail_cleanup),mock.object(Path,"open",fault):
        try:
            c._stage(trial,paths)
        except OSError as primary:
            assert str(primary)=="injected write failure"
            assert primary.__cause__ is None
            notes=getattr(primary,"__notes__",[getattr(primary,"f4_cleanup_note","")])
            assert "injected cleanup failure" in notes[-1]
        else:
            raise AssertionError("missing write failure")
    assert not list(trial.parent.glob(".f4-unpublished-*"))
    reject(c._stage,trial,{"../bad":b"x"})
    c._stage(trial,paths)
    reject(c._stage,trial,paths,err=FileExistsError)
    assert not list(trial.parent.glob(".f4-unpublished-*"))
    assert all((trial/name).read_bytes()==raw for name,raw in paths.items())
    print("PASS sixth-write error, corrupt read, real RENAME_EXCL empty-directory race, cleanup failure, path escape, collision, retry and roots")


def compare(src,out,tag,mode):
    assert "f4Pair" not in out and "F4RockData" not in out and "f4Data" not in out
    assert c._func(out,"crags")==c._func(src,"crags")
    glass=tag in ("Glass","GlassVolatile")
    unchanged=["reliefHit","scene_ray","city_ray","district_normal","terrain_irradiance","bed","fbm",
               "snow_coverage","slope_albedo","water_radiance","ground_radiance","land_radiance",
               "terrainReturn","no_direct_sun","period_has","sunset","at_night","city_floor","slab_finish",
               "snowpack","rock_face","night_rock","ridge_fs","mirror_ridge_fs","land_fs",
               "mirror_land_fs","terrain_fs","facade_fs","facade_clip_fs","sea_fs","land_vs",
               "street_contact","runway","park_turf","noise","noise3_"]
    if not glass:
        unchanged.append("city_reflection")
    if tag!="Far" or mode=="split":
        unchanged.append("hills")
    if tag!="FarNight" or mode=="split":
        unchanged.append("night_scene")
    unchanged.append("crags")
    for name,arm in (("ridge_color","F4"),
                     ("resort_sand","Sand"),("neighbourhood","City")):
        if tag!=arm or (mode=="split" and tag!="Glass"):
            unchanged.append(name)
    for name in unchanged:
        assert c._func(src,name)==c._func(out,name),name
    assert re.findall(r"\[\[.*?\]\]",src)==re.findall(r"\[\[.*?\]\]",out)
    assert out.count("// duo219 ")==1
    assert out.count("tracer.intersect(")==src.count("tracer.intersect(")
    if tag in ("Pave","Far","FarNight"):
        # No implicit texture derivatives in the gated callees. Preserve the
        # original derivative sites, including those in the affected entry paths.
        ops=r"metal::(?:fwidth|dfdx|dfdy)\([^;]*"
        assert re.findall(ops,src)==re.findall(ops,out)
        for name in ("ridge_color","crags","fbm","noise","noise3_","neighbourhood","street_contact",
                     "slab_finish","city_floor","park_turf","rock_face","snowpack"):
            body=c._func(src,name)
            assert not re.search(ops,body)
            assert all("metal::level(0.0)" in line for line in body.splitlines() if ".sample(" in line)
    for name in ("noise","noise3_"):
        assert "metal::level(0.0)" in c._func(src,name)
    if glass:
        assert c._func(src,"landscape")==c._func(out,"landscape")
        ray=c._func(out,"f4GlassRay")
        assert ray.count("f4GlassReturn(p_20, r_3, _e72.x, false,")==1
        assert ray.replace("f4GlassRay","scene_ray").replace("f4GlassReturn(p_20, r_3, _e72.x, false,","terrainReturn(p_20, r_3, _e72.x, water_1,")==c._func(src,"scene_ray")
        assert out.count("f4GlassRay(")==out.count("f4GlassReturn(")==2
        assert out.count("f4GlassRay(o_3, ray_6, fp_2, dist_15, false,")==1
        assert c._func(out,"city_reflection").replace("f4GlassRay","scene_ray")==c._func(src,"city_reflection")
        block=glass_patch._block(src,mode,tag=="GlassVolatile")
        assert out.replace("volatile float rounded =", "float rounded =")==glass_patch.transform(src,mode)
        reject(glass_patch.guard_order,block+"\n"+src+"\n"+ray,block,ray)
        reject(glass_patch.guard_order,src+"\n"+ray+"\n"+block,block,ray)
        assert block+"\n\nBounce f4GlassRay(" in out
        assert "[[" not in block and "reliefHit(" not in block and "duo219" not in block
        ret=c._func(out,"f4GlassReturn").replace("f4GlassReturn","terrainReturn")
        orig=c._func(src,"terrainReturn")
        if mode=="split":
            assert ret==orig
        else:
            assert "if (water) {\n        return terrainReturn(" in ret
            assert ret.startswith("inline ")
            ret=ret[len("inline "):]
            assert "ridge_mask.sample" not in ret and "_e76" not in ret
            dead=c._part(orig,"    bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);","    metal::float3 _e120 = sunColor(g);")
            orig=c._edit(orig,dead,"")
            assert ret.split(") {")[0]==orig.split(") {")[0]
            assert ret.split("metal::float3 n_30 = ")[1]==orig.split("metal::float3 n_30 = ")[1]
            assert block.count("f4BedUV(")==6 and block.count("bool adjacent =")==4
            assert block.count("volatile float rounded =")==(4 if tag=="GlassVolatile" else 0)
            assert block.count("height_tex.read(")==block.count(", 0).x;")==20
        return
    assert "f4Glass" not in out
    assert "f4BlendHills" not in out
    block=c._part(src,"            float _e1088 = fbm(","\n            if ((dist_16 > 2170.0)")
    if tag in ("Pave","Far","FarNight") and mode=="on":
        assert c._func(out,"f4Paving")==c._func(patch._paving(c,src),"f4Paving")
        assert out.index("inline bool f4Paving(")<out.index("metal::float3 night_scene(")
        assert out.count("f4Paving(")==2
        reject(patch._paving,c,out)
        if tag in ("Far","FarNight"):
            for name,start,end in (("hills","    if (!f4Paving(","    if (airport_1) {"),
                                   ("night_scene","        metal::float3 _e76 = {};","        return _e76 *")):
                if (tag=="Far")!=(name=="hills"): continue
                a,b=c._func(src,name),c._func(out,name)
                assert a[:a.index("    metal::float3 _e59 = ridge_color(" if name=="hills" else "        metal::float3 _e60 = ridge_color(")]==b[:b.index(start)]
                assert a[a.index(end):]==b[b.index(end):]
            if tag=="FarNight": assert "if ((airport && (p_59.y > 20.0)) ||" in c._func(out,"night_scene")
        else:
            slopes=c._func(out,"f4Slopes")
            assert "(p_72.y <= SNOW_START) && (rock_3 == 0.0)" in slopes
            assert slopes.count("street_contact(")==slopes.count("vis_3 = _e1382 *")==1
            assert slopes.index("street_contact(")<slopes.index("bool f4Checked")
            assert slopes.split("    metal::float3 _e1773 = c_23;")[1]==c._func(patch.transform(src,"split"),"f4Slopes").split("    metal::float3 _e1773 = c_23;")[1]
    if tag in ("FarNight","Sand","City","Far"):
        assert "f4Slopes(" not in out and c._func(src,"landscape")==c._func(out,"landscape")
        stripped=out.split("\n// duo219 ")[0]
        if mode=="split":
            assert src==stripped
        elif tag in ("Sand","City"):
            ident={"Sand":"resort_sand","City":"neighbourhood"}[tag]
            assert c._edit(stripped,c._func(out,ident),c._func(src,ident))==src
        return
    if mode=="split":
        assert c._func(out,"f4Slopes")==patch._SPLIT+indent(dedent(block),"    ")+"\n}"
    if tag=="F4":
        assert "f4Weight" not in out and "rock_3) * (1.0 - metal::smoothstep(890.0" in out
    land=c._func(out,"landscape")
    assert "if ((dist_16 > 2170.0) && !(airport_2))" in land
    assert "metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16))" in land
    assert "metal::fwidth(" not in c._func(out,"f4Slopes")


def collect():
    files={}
    libs={}
    manifest=B.parent/"A1.sha256"
    assert sha(manifest.read_bytes())=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    assert sha((B.parent/"218.sha256").read_bytes())=="82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"
    inputs=B.parent/"src218/graphics/src/apple/inputs.rs"
    assert sha(inputs.read_bytes())=="7cf6294ac852899f0c9b5c5f114f30a3e7b63be90e8a7ea6848bbeee097a70b6"
    assert '"noise", [n, n], MTLPixelFormat::RG8Unorm' in inputs.read_text()
    world=(B.parent/"src218/crates/sky-world/src/lib.rs").read_text()
    for row in ("[1160., 6200., 47., 1620.]","[116., 17., 174., 1640.]","[1190., 370., 0., 0.]","[300., 1538., 780., 32.]"):
        assert row in world
        assert "{"+row[1:-1].replace(".","").replace(" ","")+"}" in (J/"terrain.cpp").read_text()
    lock={"state":"quarantined: host fast-math address mismatch","sources":{n:sha((J/n).read_bytes()) for n in ("core.py","glass_patch.py","glass.metal")},"libraries":{}}
    for row in manifest.read_text().splitlines():
        digest,name=row.split()
        src=(B/name).read_bytes()
        assert sha(src)==digest
        libs[Path(name).stem]=src.decode()
    sets={}
    for lib,src in libs.items():
        for fn in [*ARMS.values(),glass_patch.glass_block]:
            assert fn(src,"off")==("" if fn==glass_patch.glass_block else src)
            for mode in ("off","split","on"):
                reject(fn,src+" ",mode)
            reject(fn,src,"bad")
            if lib not in c.HASHES:
                assert fn(src,"split")==fn(src,"off")==fn(src,"on")
        if lib not in c.HASHES:
            continue
        # The two rejected Shore and two Fine reads cannot use a rederived
        # predicate. Test a valid consumer, an edited consumer and a wrong SSA.
        slopes=c._func(patch.transform(src,"split"),"f4Slopes")
        for fn in (patch.transform_rock_pair,patch.transform_shore,patch.transform_fine,patch.transform_blend):
            assert fn(src,"off")==src
            for mode in ("split","on"): reject(fn,src,mode)
        for ident in ("_e1395","_e1536","_e82","_e110"):
            reject(patch._guard,c,slopes if ident in ("_e1395","_e1536") else c._func(src,"crags"),
                   ident,"close != 0.0")
        for block,site,weight,token in ((slopes,"_e1315","rock_3","0.84 * rock_3"),
                                       (c._func(src,"ridge_color"),"_e86","rock_2",", rock_2);")):
            reject(patch._guard,c,block,site,"recomputed != 0.0","metal::float3(0.0)")
            reject(patch._guard,c,c._edit(block,token,"altered"),site,weight+" != 0.0","metal::float3(0.0)")
        reject(patch._pave,c,c._edit(slopes,"rock_3 * _e1365","other * _e1365"))
        lock["libraries"][lib]={"input":sha(src.encode())}
        for mode in ("split","on"):
            raw=glass_patch.glass_block(src,mode).encode()
            files[f"gh/{mode}/{lib}.metal"]=raw
            lock["libraries"][lib][mode]=sha(raw)
    for tag,fn in ARMS.items():
        for mode in ("split","on"):
            key=tag+"-"+mode
            sets[key]={}
            for lib in c.HASHES:
                src=libs[lib]
                out=fn(src,mode)
                compare(src,out,tag,mode)
                for attempt in [*ARMS.values(),glass_patch.glass_block]:
                    reject(attempt,out)
                sets[key][lib]=out
                files[f"{key}/{lib}.metal"]=out.encode()
            for lib in reversed(c.HASHES):
                assert fn(libs[lib],mode)==sets[key][lib]
            diff=difflib.unified_diff(libs["hardware"].splitlines(True),sets[key]["hardware"].splitlines(True),
                                      "A1/hardware.metal",key+"/hardware.metal")
            files[f"patches/{key}.diff"]="".join(diff).encode()
        a,b=(tag+"-"+m for m in ("split","on"))
        diff=difflib.unified_diff(sets[a]["hardware"].splitlines(True),sets[b]["hardware"].splitlines(True),
                                  a+"/hardware.metal",b+"/hardware.metal")
        files[f"patches/{tag}-split-to-on.diff"]="".join(diff).encode()
    files["gh/fingerprints.json"]=(json.dumps(lock,sort_keys=True,indent=2)+"\n").encode()
    print("PASS same-weight guards, retired controls rejected, one street loop, split day/night, RockPair absent throughout")
    print("PASS A1 seven files, frozen RG8Unorm, off/split/on, anchors, order, duplicate, derivatives, hit and water isolation",flush=True)
    return libs,sets,files


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    T.mkdir(exist_ok=True)
    import mask_edges
    log=(J/"mask_edges.log").read_text()
    mask_edges.require_clean(log)
    reject(mask_edges.require_clean,log.replace("errors=0","errors=1",1))
    reject(mask_edges.require_clean,log.split(" -O2")[0])
    reject(mask_edges.require_clean,log.replace("wrongSub=8","wrongSub=0",1))
    print("PASS mask guard, reject missing O2 and injected grid drift")
    atomic_checks()
    libs,sets,files=collect()
    if "--m1" not in sys.argv and "--emit" not in sys.argv:
        return
    sys.path.insert(0,str(c.D/"jobs/MSL/R2/M1"))
    import msl219
    m1=sha(Path(msl219.__file__).read_bytes())
    assert m1=="2f66be5db56961524b82194e76ee609011aa066a3eaf8aa38483d4bedd66773b"
    print("M1",m1)
    review={}
    for key,group in sets.items():
        findings=msl219.check_texts(libs,group,key.split("-")[1])
        review[key]=findings
        print(key,dict(Counter((d["level"],d["cat"]) for d in findings)),flush=True)
        for f in findings:
            if f["level"]=="FAIL":
                print(f)
    assert not any(d["level"]=="FAIL" or (d["level"]=="WARN" and d["cat"] in ("导数","签名","求交"))
                   for fs in review.values() for d in fs)
    policy={"default":"A","eligible_for_pack":[],
            "offline_only":["F4","Pave","Far","FarNight","Runway","Sand","City"],
            "quarantined":["Glass","GlassVolatile"],
            "retired":["RockPair","Shore","Fine","Blend","Life"],
            "exclusive":True,"mask_proof_sha256":sha(log.encode())}
    policy["sources"]={"patch.py":sha((J/"patch.py").read_bytes())}
    policy["private"]={k:sha(v) for k,v in sorted(files.items()) if k.startswith("F4-")}
    assert set(policy["offline_only"]+policy["quarantined"])==set(ARMS)
    files["status.json"]=(json.dumps(policy,indent=2)+"\n").encode()
    assert sha(files["status.json"])==c.STATUS
    files["M1.json"]=(json.dumps(review,ensure_ascii=False,indent=2)+"\n").encode()
    if "--emit" in sys.argv:
        c._stage(J/"evidence",files)
        print("Published",len(files),"files")
        sealed_identity()
    elif (J/"evidence").exists():
        assert all((J/"evidence"/name).read_bytes()==raw for name,raw in files.items())
        print("PASS regenerated artifacts match")
        sealed_identity()


if __name__=="__main__":
    main()
