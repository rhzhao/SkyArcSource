"""Standalone J02-R2-01 *observation* snippet, for offline review only.

No arm, pipeline slot, device output, skip predicate, or shader installation.
After all A1/GC3 definitions, append the returned snippet in an isolated
diagnostic harness. Each invocation owns a fresh zero-initialized local row.
"""
from hashlib import sha256
from pathlib import Path
import runpy

_RECORD = """struct G3ReliefRow {
    metal::float4 originBound;
    metal::float4 directionBias;
    metal::float2 result;
    uint issued;
    uint reserved;
};

"""


def snippet(src, arm):
    if arm not in ("A","GC3"):
        raise ValueError("RCE offline requires A or GC3")
    adapter=Path(__file__).with_name("patch.py")
    if sha256(adapter.read_bytes()).hexdigest()!="a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2":
        raise ValueError("RCE adapter drift")
    p=runpy.run_path(str(adapter))
    s=p["transform"](src,"off" if arm=="A" else "on")
    if sha256(s.encode()).hexdigest() in p["_PASS"]:
        raise ValueError("RCE needs an RT library")
    fn,one=p["_function"],p["_one"]
    entry=one(fn(s,"metal::float3 city_reflection"),"city_reflection(\n",
              "g3RceReflection(\n    thread G3ReliefRow& record,\n")
    entry=one(entry, "    metal::float4 _e7 = g.origin;",
              "    record = G3ReliefRow {};\n    metal::float4 _e7 = g.origin;")
    if arm=="A":
        ray=one(fn(s,"Bounce scene_ray"),"Bounce scene_ray(\n",
                "Bounce g3RceScene(\n    thread G3ReliefRow& record,\n")
        entry=ray+"\n\n"+one(entry,"= scene_ray(","= g3RceScene(record, ")
    # Read the already-returned pair *before* the validity test. A failed
    # query carries the incoming bound, not the clamped hardware max_distance.
    line="metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);"
    tab="        " if arm=="A" else "            "
    output=one(entry,line,line+"\n"+tab+"record = G3ReliefRow {metal::float4(p_20, _e70), "+
               "metal::float4(r_3, 6.0), _e72, 1u, 0u};")
    return _RECORD+output+"\n"


if __name__=="__main__":
    from freeze import A1,save
    import patch
    for name in patch._RT:
        for arm in ("A","GC3"):
            body=snippet((A1/name).read_text(),arm)
            save("side/"+arm+"/"+name+".inc",body)
            print(arm,name,sha256(body.encode()).hexdigest())
