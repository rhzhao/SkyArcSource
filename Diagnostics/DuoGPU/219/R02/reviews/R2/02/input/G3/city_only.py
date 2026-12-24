"""Independent GC fallback after full deferred-air showed CPU reassociation.
In-place glass only. Keep A's flying, relief, water and all three callers.
"""
from hashlib import sha256
from pathlib import Path
import runpy
from types import SimpleNamespace
from textwrap import indent

GI = "256146fcd1f1c0ecaa676e264117d6fd8bcd593cf69e31b5eb44a3e4620be216"


def _modules():
    f = Path(__file__).with_name("inplace.py")
    if f.is_symlink() or sha256(f.read_bytes()).hexdigest() != GI:
        raise ValueError("GC dependency drift")
    gi = SimpleNamespace(**runpy.run_path(str(f)))
    return gi,gi._base()


def transform(src: str, mode="on") -> str:
    gi,p=_modules()
    if mode in ("off","split"):
        return gi.transform(src,mode)
    if mode!="on":
        raise ValueError("GC mode")
    p.transform(src,"off")
    if sha256(src.encode()).hexdigest() in p._PASS:
        return src
    gi._scope(src,p)
    original=p._function(src,"Bounce scene_ray")
    old=original[original.index("        float _e41 = hit_3.d;"):original.index("    }\n"+gi.RELIEF)]
    body=p._one(original,"    if (!(water_1) || (metal::abs(p_20.z)",gi.GATE+
                "    float gcCity = -1.0f;\n    if (!(water_1) || (metal::abs(p_20.z)")
    body=p._one(body,old,"""        if (g3Glass) {
            float limit_6 = metal::min(reach_5, hit_3.d);
            metal::float2 city = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
            if (!(city.y < 0.0)) {
                float tag = material(city.y, surfaceColors, _buffer_sizes).w;
                if (!(tag < 0.5) && (city.x < limit_6)) {
                    gcCity = city.y;
                    hit_3.d = city.x;
                }
            }
        } else {
"""+indent(old,"    ")+"        }\n")
    body=p._one(body, "            hit_3 = _e89;", """            hit_3 = _e89;
            if (g3Glass) { gcCity = -1.0f; }""")
    # Clear the city on an actual accepted terrain, not on a distance test.
    body=p._one(body,gi.TAIL,"""    if (g3Glass && (gcCity >= 0.0)) {
        metal::float4 tint = material(gcCity, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(hit_3.d, r_3, tint);
        metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
    }
"""+gi.TAIL)
    out=p._one(src,original,"// duo219 G3 GC glass city only\n"+body)
    gi._scope(out,p)
    return out


def diagnostic(src: str, target_arm: str, payload="M5-ID") -> str:
    gi,p=_modules()
    if target_arm not in ("A","G"):
        raise ValueError("GC diagnostic expects A/G")
    a=gi.diagnostic(src,"A",payload)
    if target_arm=="A" or src==a:
        return a
    # Reuse A's exact aircraft observer in both diagnostic arms.
    full=transform(src)
    candidate=p._function(full,"Bounce scene_ray")
    control=p._function(a,"Bounce scene_ray")
    body=control[:control.index("    if (!(water_1) || (metal::abs(p_20.z)")]
    body+=candidate[candidate.index(gi.GATE):candidate.index(gi.RELIEF)]
    body+=control[control.index(gi.RELIEF):control.index(gi.TAIL)]
    body=p._one(body,"            hit_3 = _e89;","            hit_3 = _e89;\n            if (g3Glass) { gcCity = -1.0f; }")
    body+=candidate[candidate.index("    if (g3Glass && (gcCity"):candidate.index(gi.TAIL)]
    body+=control[control.index(gi.TAIL):]
    body=p._one(body,"        CityHit _e43 = surface_hit(","""        g3_observe(obs, 5u, gcCity, hit_3.d, tint.w);
        CityHit _e43 = surface_hit(""")
    return p._one(a,control,body).replace(gi.MARK+"A-GP","// duo219 G3 GC-GP")
