from pathlib import Path
from itertools import combinations
import re
from patch import apply, KEYS, DIGEST, sha256
base = Path(__file__).resolve().parents[2] / "proof/M03stable"
sources = {k:(base/(k+".metal")).read_text() for k in DIGEST}
def digest(s):
    return sha256(s.encode()).hexdigest()
def reject(s, keys=None):
    try: apply(s,keys)
    except ValueError: return
    raise AssertionError("accepted bad input")
def protected(s):
    return [l for l in s.splitlines() if re.search(r'^(fragment|vertex|kernel)|\b(?:noise|window_sky|facade_glass|city_reflection|scene_ray|dfdx|dfdy|fwidth|land_radiance)\(|\.sample\(',l)]
for k,s in sources.items():
    reject(s+" ")
    reject(s,"invalid")
    reject(s,("wall_ray","wall_ray"))
    assert digest(s)==DIGEST[k]
    assert apply(s)==apply(s,KEYS)
    assert apply(s,[])==s
    print(k,"B",digest(s))
for n in range(1,4):
    for keys in combinations(KEYS,n):
        results={}
        for k,s in sources.items():
            t=apply(s,keys)
            assert t!=s
            reject(t)
            assert protected(s)==protected(t)
            assert t.count("{")==t.count("}")
            assert all(s.count(x)==t.count(x) for x in ("g.sun.w","g.climate.x","g.atmosphere.x"))
            if "low_glare" in keys:
                assert t.index("if ((a_8.w - k_9) > 0.3125)")<t.index("glass = (((coating + (_e603")<t.index("float horizonFade =")<t.index("float grazing =")<t.index("glass = (((coating + (_e573")<t.index("_e632 = facade_glass")
            if "day_lamp" in keys:
                assert t.count("h05Lamp")==5 and t.count("lit_5")==2
            if "wall_ray" in keys:
                assert t.index("if (window_1 > 0.0)")<t.index("metal::float3 view_2 =")<t.index("_e2753 = window_sky")
            results[k]=t
            print(k,",".join(keys),digest(t))
        assert len(set(results.values()))==5
        assert results["clear_dusk"]==results["daylight"].replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")
print("PASS five libraries x seven nonempty subsets and disabled")
