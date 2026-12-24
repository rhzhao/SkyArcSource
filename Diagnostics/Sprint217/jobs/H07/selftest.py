"""Only CPU text checks. No GPU or shader compilation."""
from pathlib import Path
import re
from hashlib import sha256
from patch import apply, INPUTS, section

root = Path(__file__).resolve().parents[2] / "proof/M03stable"
digest = lambda s: sha256(s.encode()).hexdigest()
out = {}
for name, wanted in INPUTS.items():
    path = root / (name + ".metal")
    s = path.read_bytes().decode()
    assert digest(s) == wanted
    t = out[name] = apply(s)
    assert apply(s) == t and t != s
    for invalid in (t, s + " ", s.replace("dist_16", "dist_16a")):
        try:
            apply(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("bad input accepted")
    fog, land = "metal::float3 fog(\n", "metal::float4 landscape(\n"
    orig = section(s, fog)
    helper = section(t, "metal::float3 h07_fog(\n")
    wrapper = section(t, fog)
    assert wrapper.split(") {")[0] == orig.split(") {")[0]
    assert helper.split("    if (transmittance")[1] == orig.split("    if (transmittance")[1].replace("    shaded = c_16;", "    metal::float3 shaded = c_16;")
    assert helper.split("    float _e16")[1].split("    const float transmittance")[0] == orig.split("    float _e16")[1].split("    metal::float3 _e164")[0].replace("    extinction = (0.000051", "    float extinction = (0.000051")
    assert helper.count("metal::length(") == 0
    assert "metal::max(0.01, h07_range)" in helper
    assert "metal::length(p_11 - g.eye.xyz)" in wrapper
    assert "const metal::float3 ray_7 = p_11 - g.eye.xyz;" in helper
    assert "const metal::float3 rd_12 = ray_7 / metal::float3(d_8);" in helper
    assert "float transmittance = " + orig.split("float transmittance = ")[1].split(";")[0] + ";" in helper
    assert section(t, land).count("h07_fog(dist_16, ") == 17
    restored = t.replace(helper+"\n\n"+wrapper, orig).replace("h07_fog(dist_16, ", "fog(")
    assert restored == s
    assert s.count(" = fog(") == 26 and t.count(" = fog(") == 9
    assert len(re.findall(r'= fog\(.*?;\n +metal::float4 _e\d+ = tonemap\(', s)) == 26
    for a in ("g.sun.w","g.climate.x","g.atmosphere.x","tracer.intersect(","opaque.intersect(",".sample(", "metal::fwidth(", "marine_scatter(", "twilight_veil(", "tonemap("):
        assert s.count(a) == t.count(a)
    print(path, wanted, "=>", digest(t), "PASS")
assert out["daylight"].replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f") == out["clear_dusk"]
assert len(set(out.values())) == 5
print("PASS clear_dusk and distinct libraries, 17 forwarded + 9 wrapper, 26 unchanged tonemap sites, mutation and repeat rejected")
