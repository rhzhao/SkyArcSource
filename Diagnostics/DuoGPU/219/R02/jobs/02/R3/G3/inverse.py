"""Undo only the observer changes. Require byte equality to each actual parent.
In particular compare night to its own frozen parent, never to hardware.
"""
import re
from freeze import A1,JOB,PLANES,digest
from patch import _function as fn, _one as once, _RT


def strip_calls(t):
    for name,arg in (("air_intersection","winner"),("city_query","cityInfo"),
                     ("flying","winner"),("city_ray","cityInfo"),("terrainReturn","g3Land")):
        t=t.replace("g3obs_"+name+"("+arg+", ",name+"(")
    return t


def undo(s,a,side):
    # Check that the private helpers are original code plus captures only.
    for kind,name,extra in (("Bounce","air_intersection","thread G3Candidate& winner"),
                            ("Bounce","flying","thread G3Candidate& winner"),
                            ("CityHit","city_query","thread metal::float2& cityInfo"),
                            ("CityHit","city_ray","thread metal::float2& cityInfo"),
                            ("Bounce","terrainReturn","thread float& g3Land"),
                            ("Bounce","scene_ray","thread G3Candidate& winner")):
        if side=="G" and name=="scene_ray": continue
        f=fn(s,kind+" g3obs_"+name)
        f=once(f,"g3obs_"+name+"(\n    "+extra+",\n",name+"(\n")
        f=strip_calls(re.sub(r"^ +(?:winner = G3Candidate |cityInfo = metal::float2|g3Land = |metal::float2 cityInfo = |float g3Land = ).*?;\n","",f,flags=re.M))
        assert f==fn(a,kind+" "+name),name
    start=s.index("// duo219 GP219 GC3 A glass only" if side=="A" else "struct G3Observation {")
    s=s[:start]+s[s.index("metal::float3 city_reflection(\n"):]
    # Trim only the local instrumentation. No deletion of periods, branches or
    # original returns, even for the eight functions with differing night code.
    s,n=re.subn(r"^ +(?:G3Candidate winner = |g3_commit\(obs, |winner = G3Candidate |metal::float2 cityInfo = |float g3Land = ).*?;\n","",s,flags=re.M)
    assert n==(2 if side=="A" else 6)
    s=strip_calls(s.replace("g3obs_scene_ray(winner, ","scene_ray("))
    assert s.count("    thread G3Observation& obs,\n")==5
    s=s.replace("    thread G3Observation& obs,\n","")
    for name,count in (("city_reflection",2),("facade_glass",4),("district_paving",1),
                       ("kovik_surface",1),("landscape",5)):
        assert s.count("= "+name+"(obs, ")==count
        s=s.replace("= "+name+"(obs, ","= "+name+"(")
    assert s.count("    G3Observation obs = {};\n")==13
    s=s.replace("    G3Observation obs = {};\n","")
    s,n=re.subn(r"g3_encode\(obs, g\.direction\.w, (.*)\) };$",r"\1 };",s,flags=re.M)
    assert n==24
    return s


def main():
    if not __debug__: raise SystemExit("assertions required")
    for name in _RT:
        a=(A1/name).read_text()
        for key in PLANES:
            source=(JOB/"diagnostic/GC3"/key/name).read_text()
            want=a if key[0]=="A" else (JOB/"full/GC3"/name).read_text()
            restored=undo(source,a,key[0])
            assert restored==want,(name,key)
            print("PASS",name,key,digest(restored))
            if name=="night.metal":
                bad=source.replace("g3_encode(obs, g.direction.w, ","g3_encode(obs, g.direction.w, 0.5 * ",1)
                assert undo(bad,a,key[0])!=want
    print("PASS 20 whole-parent reversals, 4 night color mutation rejections")


if __name__=="__main__": main()
