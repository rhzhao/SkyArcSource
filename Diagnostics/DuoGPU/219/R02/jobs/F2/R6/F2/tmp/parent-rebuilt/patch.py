"""Build 218 A1 -> F2 R5. No generated MSL is loaded at import time."""
import tempfile
import json
from hashlib import sha256
from pathlib import Path

_LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
_SHA = (
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
)
def _replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError("F2 expected one anchor: " + old[:75])
    return s.replace(old, new, 1)


def _function(src, name):
    key = "metal::float3 " + name + "(\n"
    if src.count(key) != 1:
        raise ValueError("F2 expected one definition: " + name)
    start = src.index(key)
    return src[start:src.index("\n}", start) + 2]


def _between(s, start, end):
    i=s.index(start)
    return s[i:s.index(end,i+len(start))]


def _line(s, marker):
    return next(l for l in s.splitlines(True) if marker in l)


def _framed_dispatch(src, original, helpers, target):
    # landscape is frozen, including the independent night library. Its
    # only dynamic framed flag is material_1 == 37.0. Kovik 59 bypasses it.
    legacy = original.replace("facade_glass(", "f2_original(")
    sig = original.split(") {",1)[0]
    names = [l.split()[-1].rstrip(",") for l in sig.splitlines()[1:]]
    args = ", ".join(names)
    active = args.replace("framed, ","") if target=="f2_framed" else args
    wrapper = (sig + ") {\n    if (framed) {\n        return " + target + "(" + active +
               ");\n    }\n    return f2_original(" + args + ");\n}")
    out = _replace(src, original, legacy+"\n\n"+helpers+"\n\n"+wrapper)
    return _replace(out,"facade_glass(p_45, n_15,", "f2_original(p_45, n_15,")


def _probe(src, mode):
    # Keep A's entire city_reflection and facade_glass for legacy users.
    a = _function(src, "facade_glass")
    c = _function(src, "city_reflection")
    init = _between(a,"    metal::float3 environment", "    metal::float4 _e8 =")
    rays = _between(a,"    metal::float4 _e8 =", "    bool _e18")
    env = _between(a,"    bool _e18", "    metal::float3 _e166")
    angle = _line(a, "float _e169 =")
    tail = a[a.index("    float fresnel ="):]
    helpers = """struct F2Environment {
    metal::float3 sky;
    float blend;
    float exposure;
    bool noSun;
};

inline F2Environment f2_environment(metal::float3 p_41, metal::float3 ray_9, metal::float3 n_11, float light,
    constant Globals& g, metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp, metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map) {
""" + init + env + """    return F2Environment{_e165, blend_1, exposure_2, _e18};
}

inline metal::float3 f2_finish(metal::float3 p_41, metal::float3 n_11, metal::float3 tint_3,
    float light, float fp_5, bool framed, constant Globals& g, float _e169,
    metal::float3 ray_9, bool _e18, float exposure_2, float blend_1, metal::float3 _e166) {
""" + tail + "\n\n"
    # Only the original active path can construct a hit. Keep the negated
    # domain exactly as written (no complementary float comparisons).
    head, body = c.split(") {\n",1)
    head = head.replace("metal::float3 city_reflection","inline metal::float4 f2_probe")
    head = _replace(head,"    metal::float3 background,", "    float dist_15,")
    gate = body[:body.index("        return background;")]
    gate = gate.replace("p_30","p_41").replace("_e7 ","f2Origin ").replace("_e7.","f2Origin.")
    active = body[body.index("    metal::float3 o_3 = "):]
    active = _replace(active, "metal::mix(background, _e41.rgb,", "metal::float4(_e41.rgb,")
    helpers += head + ") {\n" + active + "\n\n"
    call = _line(a,"_e166 = city_reflection")
    probe = call.replace("metal::float3 _e166 = city_reflection","metal::float4 hit = f2_probe").replace("_e165,", "dist_15,")
    sky = "    F2Environment sky = f2_environment(p_41, ray_9, n_11, light, g, noise_tex, repeat_samp, height_tex, twilight_map);\n"
    finish = "    return f2_finish(p_41, n_11, tint_3, light, fp_5, framed, g, _e169, ray_9, sky.noSun, sky.exposure, sky.blend, _e166);\n"
    driver = a.split(") {\n",1)[0].replace("facade_glass","f2_curtain") + ") {\n" + rays + angle + gate
    driver += "    " + sky + "    " + finish.replace("_e166","sky.sky") + "    }\n"
    driver += (probe + sky if mode=="on" else sky + probe)
    driver += "    metal::float3 _e166 = metal::mix(sky.sky, hit.xyz, hit.w);\n" + finish + "}"
    out = _framed_dispatch(src,a,helpers+driver,"f2_curtain")
    return _replace(out,"facade_glass(p_42, n_12,","f2_curtain(p_42, n_12,")


def _strict(src, mode):
    # Only material 37. The framed tail does not need position or mullions.
    a = _function(src,"facade_glass")
    impl = a.split("    if (framed) {")[0].replace("facade_glass(","f2_framed(")
    impl = _replace(impl,"    bool framed,\n","")
    warmth = _between(a,"        float _e276 =", "    }\n    metal::float2 cells")
    impl += "\n".join(l[4:] for l in warmth.splitlines()) + "\n}"
    # Extract only the three original angular terms. Keep both powers, tint,
    # twilight lighting and warm occupancy entirely after the call.
    prep = "".join(_line(impl,k) for k in ("float _e169 =", "metal::float4 _e180 =",
            "float _e183 =", "metal::float4 _e257 ="))
    for line in prep.splitlines(True):
        impl = _replace(impl,line,"")
    impl = _replace(impl,"metal::dot(n_11, _e257.xyz)","f2Incidence")
    prep += "    float f2Incidence = metal::dot(n_11, _e257.xyz);\n"
    city = _line(impl,"_e166 = city_reflection")
    impl = _replace(impl,city,prep+city if mode=="on" else city+prep)
    return _framed_dispatch(src,a,impl,"f2_framed")


def _power(src,mode):
    # No global wrapper. Powers are born at the local disc and do not cross
    # a night, afterglow, horizon, twilight or RT call.
    a = _function(src,"sky_from")
    w = _function(src,"window_sky")
    decl = w.split(") {\n",1)[0].replace("window_sky(", "f2_window_sky(")
    fast = decl + """) {
    if (no_direct_sun(g)) {
        return window_sky(p_40, dir_1, exposure, g, noise_tex, repeat_samp, twilight_map);
    }
    metal::float3 rd_6 = dir_1;
    metal::float3 c_13 = {};
    float disc_2;
    metal::float3 _e25;
"""
    fast += _between(a,"    metal::float4 _e17 =", "    bool _e56")
    sun = _between(a,"    bool _e68 =", "    metal::float3 zenith_1")
    day = _between(a,"    metal::float3 zenith_1","    return _e187;")
    def branch(block,key):
        powers = [f"metal::pow(_e20, {n}.0)" for n in (23,162,920)]
        line = _line(block,key)
        spaces = line[:len(line)-len(line.lstrip())]
        local = spaces + "metal::float3 discPowers = metal::float3(" + ", ".join(powers) + ");\n"
        disc = _line(w,"float disc_2 =").strip()[6:].replace("_e8,", "_e20,")
        changed = line
        for v,p in zip("xyz",powers):
            changed = _replace(changed,p,"discPowers."+v)
            if mode=="on":
                disc = _replace(disc,p,"discPowers."+v)
        return _replace(block,line,local+spaces+disc+"\n"+changed)
    sun = branch(sun,"metal::float3 disc =").replace("return metal::mix(","_e25 = metal::mix(")
    day = branch(day,"c_13 = _e185 +")
    fast += sun.removesuffix("\n") + " else {\n" + "".join("    "+l for l in day.splitlines(True))
    fast += "        _e25 = _e187;\n    }\n" + w[w.index("    metal::float3 _e26 ="):]
    out = _replace(src,w,w+"\n\n"+fast)
    # Old town's direct call and all seven non-window callers stay on A.
    for key in ("p_41, ray_9,", "p_42, dir_2,"):
        out = _replace(out, "window_sky("+key, "f2_window_sky("+key)
    return out

def _part35(a, part):
    """Prove the only traversable 218 arm. Reject new guards or intervening writes."""
    if type(part) is not float or part != 3.5:
        raise ValueError("unproven part")
    # The airport, normal and control tests are unconstrained. The conjunction
    # needs base or part 1, neither possible for either fixed entry.
    required = (
        "bool base_5 = s_22.part < 0.5;",
        "if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {",
        "bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0) && (_e99 > 0.9)))) && (_e108 < 0.5)) && (_e115 > 0.9)) && (_e122 < 12.0);",
        "if ((((((base_5 || (s_22.part == 1.0)) || (s_22.part == 7.0)) || (s_22.part == 86.0)) || (s_22.part == 89.0)) || (s_22.part == 90.0)) || (s_22.part == 3.0)) {",
        "if (((s_22.part == 7.0) || (s_22.part == 86.0)) || (s_22.part == 89.0)) {",
        "if (landing_1) {\n            jet_1 = _e128;\n        }",
        "if (landing_1) {\n        float _e3030 = gear_contact(s_22.p, g);\n        contact_1 = _e3030;\n    }",
    )
    if any(a.count(line)!=1 for line in required) or part < .5 or part in (1.,7.,86.,89.,90.,3.):
        raise ValueError("unknown landing, detail or occlusion dependence")
    # Follow the else side of each rejected arm and require an immediate
    # nested guard. Nothing may execute between two guards.
    guards = (("==",7.),("<",.5),(">=",90.),("==",88.),("==",87.),
              ("==",86.),("==",85.),("==",3.5))
    rows = _between(a,"    if (s_22.part == 7.0)", "    if (landing_1) {\n        float _e3030").splitlines(True)
    for i,(op,k) in enumerate(guards):
        pad = "    "*(i+1)
        if rows[0]!=f"{pad}if (s_22.part {op} {k}) {{\n" or rows[-1]!=pad+"}\n":
            raise ValueError("changed part tree")
        sep=pad+"} else {\n"
        if rows.count(sep)!=1:
            raise ValueError("ambiguous part arm")
        j=rows.index(sep)
        chosen={"==":part==k, "<":part<k, ">=":part>=k}[op]
        if chosen != (i==len(guards)-1):
            raise ValueError("unexpected reachable arm")
        rows=rows[1:j] if chosen else rows[j+1:-1]
    # The reviewed bodies pin all skipped spans, including
    # writes inside unreachable arms. No newly inserted assignment is allowed.
    if sha256(a.encode()).hexdigest() not in (
        "3d3a093901313dcc55c99d74038f40b51e7feaa8a823d15c6ea2896b7f9dcc9b",
        "b3300a8f0614dba463daf955b247e7c93c931691a42acd7fbc404ac640f36ad4",  # M1 in-memory chain
        "a15b4440b5ac93020562ec288137879cffded4c6edecc33a0b10490fdcf915d2",
    ):
        raise ValueError("unreviewed landscape body")
    return "".join(rows)


_UNUSED = ("    float foam_1 = {};\n",
           "    metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);\n",
           "    metal::float3 surface = {};\n", "    float exposed = 1.0;\n",
           "    metal::float3 reflectedSky = metal::float3(0.0);\n")


def _fog(src, mode):
    # Two exits in the original part 3.5 arm. No new shader entry or query.
    a = _between(src,"metal::float4 landscape(\n","\n}\n")+"\n}"
    arm = _part35(a, 3.5)
    pad = " " * 36
    start = pad+"if (((material_1 == 32.0)"
    before = arm[:arm.index(start)]
    old = arm[len(before):]
    block = "".join(row[len(pad):] for row in old.splitlines(True))
    tower = block[:block.index("    metal::float3 _e2367 = fog(")]
    other = _between(block,"if (((s_22.paint.w >= 38.0)", "if ((((material_1 >= 1.0)")
    side = "if (((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) {\n"
    water = ("if (s_22.paint.w == 31.0) {\n" + block[block.index("    metal::float3 _e2569 ="):])
    # The equality uses the original unsnapped paint code. Both builds give
    # water its own exit. A side and water can never be true simultaneously.
    def finish(rgb):
        return (f"    metal::float3 f2Haze = fog({rgb}, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);\n"
                "    metal::float4 f2Mapped = tonemap(f2Haze);\n    return f2Mapped;\n}\n")
    side += "    metal::float3 _e2569 = c_23;\n"
    if mode=="split":
        new = tower+"    metal::float3 f2Tower = _e2365;\n"+finish("f2Tower").removesuffix("}\n")
        fallback = other+water+side+"    metal::float3 f2Side = _e2569;\n"+finish("f2Side")
    else:
        new = "metal::float3 f2Rgb = {};\nbool f2Ready = false;\n"+tower
        new += "    f2Rgb = _e2365;\n    f2Ready = true;\n"
        fallback = other+water+side+"    f2Rgb = _e2569;\n    f2Ready = true;\n}\n"
    new += "} else {\n"+"".join("    "+row for row in fallback.splitlines(True))+"}\n"
    if mode=="on":
        new += "if (f2Ready) {\n"+finish("f2Rgb")
    return _replace(src,old,"".join(pad+l for l in new.splitlines(True)))


def _entry(src, mode):
    # Only the two entries with a literal, overriding assignment of 3.5.
    a = _between(src,"metal::float4 landscape(\n","\n}\n")+"\n}"
    head = a.split(") {\n",1)[0].replace("landscape(","f2_facade_landscape(")
    args = ", ".join(l.split()[-1].rstrip(",") for l in head.splitlines()[1:])
    entry = "inline " + head + ") {\n"
    if mode=="split":
        entry += "    return landscape(" + args + ");\n}"
    else:
        for fid, arg, result in (("2","_e4","_e5"),("3","_e13","_e14")):
            pair = f"    f_{fid}.part = 3.5;\n    Surface {arg} = f_{fid};\n"
            pair += f"    metal::float4 {result} = landscape({arg},"
            if src.count(pair)!=1:
                raise ValueError("unproven facade part")
        arm = _part35(a, 3.5)
        entry += _between(a,"    metal::float3 n_27 =", "    metal::float4 _e70 =")
        for unused in _UNUSED:
            entry = _replace(entry,unused,"")
        direct = _line(a,"bool _e90 =")
        direct += _between(a,"    if (!(_e90)) {","        if (landing_1)")
        direct += _between(a,"        float _e131 =","        if ((((((base_5").replace("(landing_1 ? 1.0 : _e128)","_e128")
        direct += _between(a,"        float _e163 =", "        if (((s_22.part == 7.0)")
        direct += _between(a,"        bool _e199 =","    c_23 = s_22.paint.xyz;")
        direct += _between(a,"    float _e226 = fbm(", "    if (s_22.part == 7.0)")
        materials = "".join(l[32:] for l in arm.splitlines(True))
        at = materials.index("    float material_1 =")
        unlit,lit = materials[:at],materials[at:]
        if any(t in unlit for t in ("vis_3","light_5","dist_16","_e90")) or unlit.count("return ")!=4:
            raise ValueError("unlit dispatch no longer independent")
        entry += "    c_23 = s_22.paint.xyz;\n" + unlit + direct + lit
        entry += a[a.index("    metal::float3 _e3031 = c_23;"):]
    out = _replace(src,a,a+"\n\n"+entry)
    for id_,value in (("2","_e4"),("3","_e13")):
        pattern = f"    f_{id_}.part = 3.5;\n    Surface {value} = f_{id_};\n"
        caller = _between(out,pattern,"\n    return facade_")
        out = _replace(out,caller,_replace(caller," = landscape("+value+","," = f2_facade_landscape("+value+","))
    return out


def _build(src, mode, variant, *, m1_chain=False):
    if mode=="off":
        return src
    builders={"probe":_probe,"strict":_strict,"power":_power,"entry":_entry,"fog":_fog}
    if mode not in ("split","on") or variant not in builders:
        raise ValueError("unknown F2 build")
    if sha256(src.encode()).hexdigest() not in _SHA:
        raise ValueError("F2 requires unmodified A1 input")
    # ID 5 is an independently generated A1 fallback. No experimental
    # entry or fog code in this library, including in split controls.
    if not m1_chain and variant in ("entry","fog") and sha256(src.encode()).hexdigest()==_SHA[4]:
        return src
    return builders[variant](src,mode)


def transform(src, mode="on"):
    return _build(src, mode, "probe")


_WGSL = {
    "graphics/shaders/district.wgsl": "60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f",
    "graphics/shaders/scene.wgsl": "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07",
    "graphics/shaders/city_rays.wgsl": "329f24e1ddcdd907c341b2de9c08be49c0e4ceeacaeeed6d30a51421b02e78de",
    "graphics/src/apple/lighting.wgsl": "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0",
    "graphics/shaders/common.wgsl": "a391b9cc0ece34daf1cdd63d831981fe96d2d816bf30a8158b864f5d95d21efb",
}


def real(path, strict=True):
    p = Path(path).expanduser().absolute()
    try:
        if ".." in p.parts or p.is_symlink() or p.resolve(strict=strict) != p:
            raise ValueError("F2 redirected path: " + str(p))
    except (OSError, RuntimeError) as exc:
        raise ValueError("F2 inaccessible path: " + str(p)) from exc
    return p


PIN = "f85a2a8714c9ba12ea594da86112a999f4fdc9e809f95da9265374242f41c252"


def reference(variant, mode):
    raw = real(Path(__file__).with_name("groups.json")).read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("F2 reference changed")
    return json.loads(raw)[variant][mode]


def baseline(override=None):
    if override is not None:
        base = real(override)
    else:
        base = next((p / "baseline" for p in real(__file__).parents
                     if (p / "baseline/A1.sha256").is_file()), None)
    if base is None or not (base / "A1.sha256").is_file():
        raise ValueError("F2 baseline not found, specify --baseline <baseline>")
    for name, expected in (
        ("218", "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"),
        ("A1", "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"),
    ):
        if sha256(real(base / (name + ".sha256")).read_bytes()).hexdigest() != expected:
            raise ValueError("F2 baseline manifest drift: " + name)
    return base


def _sources(root):
    for path, expected in _WGSL.items():
        file = real(root / path)
        if file.resolve(strict=True) != file or sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("F2 source mismatch: " + path)


def render(base, mode, build=transform):
    if mode not in ("split", "on"):
        raise ValueError("F2 needs split or on for a candidate")
    outputs = {}
    for lib, expected in zip(_LIBS, _SHA):
        name = lib + ".metal"
        raw = real(base / "A1" / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("F2 library mismatch: " + name)
        outputs[name] = build(raw.decode(), mode).encode()
    return outputs


def fingerprints(outputs):
    if set(outputs) != {name + ".metal" for name in _LIBS}:
        raise ValueError("F2 requires exactly five libraries")
    return {name: sha256(data).hexdigest() for name, data in outputs.items()}


def _publish(dest, outputs):
    """Private staging. Failed staging stays quarantined per SSD retention rules."""
    expected = fingerprints(outputs)
    real(dest, strict=False)
    if dest.exists():
        raise ValueError("F2 refuses redirection or duplicate assembly")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=dest.parent, prefix="." + dest.name + "-pending-"))
    try:
        for name, data in outputs.items():
            with (stage / name).open("xb") as stream:
                stream.write(data)
        actual = fingerprints({p.name: p.read_bytes() for p in stage.iterdir()})
        if actual != expected:
            raise ValueError("F2 staged digest mismatch")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
    except Exception as exc:
        raise RuntimeError(f"F2_GROUP_FAILED {dest.name} retained={stage}") from exc
    return expected


def _install(root, mode, slot, build, override, variant):
    if slot != "F2" or mode not in ("on", "split"):
        raise ValueError("one independent split or on group in F2 only")
    base = baseline(override)
    work = real(base.parent / "work")
    root = real(root)
    if work not in root.parents:
        raise ValueError("F2 requires a real clone under work")
    apple = real(root / "graphics/src/apple")
    _sources(root)
    outputs = render(base, mode, build)
    if fingerprints(outputs) != reference(variant, mode):
        raise ValueError("unexpected F2 build fingerprints")
    return _publish(apple / "bench219" / slot, outputs)


def apply(root: Path, mode="on", slot="F2", *, baseline_dir=None):
    return _install(root, mode, slot, transform, baseline_dir, "probe")
