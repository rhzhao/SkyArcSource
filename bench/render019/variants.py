from pathlib import Path
import hashlib, os, sys
from msl import shadow,reflection
root=Path(os.environ["X"])/"variants"
root.mkdir(exist_ok=True)
a=(Path(os.environ["O"])/"A.metal").read_text()
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
assert sha(a)=="b6f14ba3f7ea4031f0105e4effb0d6147a1d8a5ce89a16ca53ce36e4390baecc",sha(a)
def body(src,signature,code):
    assert src.count('\n'+signature+'(\n')==1
    begin=src.index(') {\n',src.index('\n'+signature+'(\n'))+4
    end=src.index('\n}\n',begin)
    return src[:begin]+code.rstrip()+src[end:]
def generate(arm):
    if arm in "AZJLMQ": return a
    if arm=="S": return shadow.apply(a)
    if arm=="G": return reflection.glass(a)
    if arm=="W": return reflection.water(a)
    if arm=="O": return body(a,"metal::float3 lamp_irradiance","    return metal::float3(0.0f);")
    if arm in "6789":
        # The source label is consumed only by the experimental selector.
        # 6 drops just landscape's top-level night material branch.
        # 7 keeps period_has dynamic, 8/9 keep at_night dynamic.
        if arm=="6":
            test="bool _e60 = at_night(g);"
            assert a.count(test)==1 and a.index(test)>a.index("metal::float4 landscape(")
            local=a.replace(test,"bool _e60 = false;")
        else:
            local=generate("P" if arm=="7" else "U")
        return "// split_" + arm + "\n" + local
    if arm in "45":
        # Same shader, different pipeline wiring. Preserve this in the
        # selection manifest rather than editing compiled arithmetic.
        return "// focus_" + arm + "\n" + generate("1")
    if arm=="1":
        s=body(a,"bool at_night","    return night_019;")
        s=body(s,"bool period_has","    return (bit & flags_019) != 0u;")
        return s.replace("bool at_night(\n","constant bool night_019 [[function_constant(0)]];\nconstant uint flags_019 [[function_constant(1)]];\nbool at_night(\n")
    if arm in "23":
        from msl import air
        if arm=="2":
            s=air.sky(a)
            s=s.replace("CloudK k = cloud_k(sun, g);","CloudK k; bool lit_019=false;")
            s=s.replace("metal::float3 shade = cloud_shade(","if (!lit_019) { k=cloud_k(sun,g); lit_019=true; }\n            metal::float3 shade = cloud_shade(")
            assert s.count("lit_019")==3
            return s
        s=air.vapour(a)
        begin=s.index("    float reach = sat(",s.index("float vapour_density("))
        end=s.index("    if (!(k.shock) && !(wing_here))",begin)
        seg=s[begin:end]
        for name in ("reach","chord","base","wing_here"):
            seg=seg.replace(("bool" if name=="wing_here" else "float")+" "+name+" =",name+" =")
        s=s[:begin]+"""    float reach=0.f,chord=0.f,base=0.f;
    bool wing_here=false;
    if (k.wing) {
"""+seg+"    }\n"+s[end:]
        s=s.replace("VapourK k = vapour_k(g);\n    bool wing_only = !(k.shock);","bool wing_only = !((g.pulse.x + g.pulse.y) > 0.005);")
        s=s.replace("    int steps = wing_only ?", "    VapourK k = vapour_k(g);\n    int steps = wing_only ?")
        assert s.count("VapourK k = vapour_k(g);")==1 and s.index("if (start_2 >= end_1)")<s.index("VapourK k = vapour_k(g);")
        return s
    if arm in "VC":
        from msl import air
        return (air.vapour if arm=="V" else air.sky)(a)
    from msl import lighting
    return lighting.apply(a,arm,body)
for arm in sys.argv[1]:
    src=generate(arm)
    assert src.count("tracer.intersect(")==(7 if "float town_occluder(" in src else 5)
    dest=root/(arm+".metal")
    assert not dest.exists() or dest.read_text()==src, f"Use a fresh arm to protect evidence for {arm}"
    dest.write_text(src)
    print(arm,sha(src))
