from pathlib import Path
from hashlib import sha256
from itertools import product
from textwrap import indent
from patch import apply, SHA, BEGIN, END, GLASS

root = Path(__file__).resolve().parents[2] / "proof/M03stable"
outputs = {}
for name, digest in SHA.items():
    src = (root / (name + ".metal")).read_text()
    out = apply(src)
    outputs[name] = out
    assert digest == sha256(src.encode()).hexdigest()
    assert apply(src) == out
    for wrong in (out, src+' ', src.replace(BEGIN, ''), src+BEGIN):
        try:
            apply(wrong)
        except ValueError:
            continue
        raise AssertionError("accepted altered input")
    lo = src.index(BEGIN)
    hi = src.index(END, lo)
    assert out == src[:lo] + GLASS + indent(src[lo:hi], "    ") + "    }\n" + src[hi:]
    for anchor in ["g.sun.w","g.atmosphere.x","g.climate.x","scene_ray(",".sample(",".read(","dfdx(","dfdy(","fwidth("]:
        assert src.count(anchor) == out.count(anchor)
    for anchor,count in (("tracer.intersect(",5),("opaque.intersect(",1),("intersection_query<triangle_data>",1),("accept_any_intersection(true)",2),("commit_triangle_intersection(",0)):
        assert out.count(anchor) == count
    assert out.count("{") == out.count("}")
    assert "distance == closest && candidate < index" in out
    print(name, digest, sha256(out.encode()).hexdigest(), "PASS")
assert len(set(outputs.values())) == 5
assert outputs["clear_dusk"] == outputs["daylight"].replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")

# Abstract only the false arm. Inputs model the raw query pair and material tag.
# Trace material reads, shading, relief bounds and final winner; no FP color emulation.
def dispatch(new, old_d, reach, raw, index, tag, ry, relief):
    events = []
    bound = min(reach, old_d)
    winner = ("initial",old_d)
    if new:
        if not index < 0:
            events.append(("material",index))
            if not tag < .5 and raw < bound:
                events.append(("shade",raw))
                winner = ("city", raw)
    else:
        if index < 0:
            d = bound
        else:
            events.append(("material",index))
            d = bound if tag < .5 else raw
        if d < bound:
            events.append(("shade",d))
            winner = ("city",d)
    if ry <= .78 and winner[1] > 6:
        events.append(("relief",winner[1]))
        if relief >= 0:
            winner = ("land",6)
    return events, winner

count = 0
for args in product([5,6,7,500,12600], [500,1100], [5,6,7,499,500,501,1100], [-1,0,1], [0,.5,1], [-1,0,.78,.781], [-1,0]):
    assert dispatch(False,*args) == dispatch(True,*args)
    count += 1
print("abstract branch cases",count,"PASS")
for args in [(7,500,7,0,1,-1,-1),(12600,500,500,1,1,0,-1),(12600,500,7,0,0,.78,0),(12600,500,6,0,1,0,0)]:
    print(args,dispatch(True,*args))
