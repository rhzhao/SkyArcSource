"""Single-factor changes to the verified 188 library. Inputs stay in float."""
from pathlib import Path
def apply(a,arm,body):
    if arm=="I":
        return body(a,"metal::float3 terrain_irradiance",Path(__file__).with_name("irradiance.metal").read_text())
    if arm=="H":
        # Exactly one conversion boundary. Never narrow a position, normal or ray.
        s=a
        for name in ("pigment","fill"):
            start="metal::float3 "+name+" = "
            assert s.count(start)==1
            expr=s.split(start,1)[1].split(";",1)[0]
            s=s.replace(start+expr+";","metal::half3 "+name+" = metal::half3("+expr+");")
        assert s.count("(pigment * fill)")==1
        return s.replace("(pigment * fill)","metal::float3(pigment * fill)")
    if arm=="N":
        # Suppress only the two top-level night material branches, without
        # touching the sky, derivative inputs, shadows or vertex entry points.
        for index in (31,60):
            check=f"bool _e{index} = at_night(g);"
            assert a.count(check)==1
            a=a.replace(check,f"bool _e{index} = false;")
        return a
    if arm in "PU":
        return body(a,"bool "+("at_night" if arm=="P" else "period_has"),"    return false;")
    if arm in "DF":
        # Only the two periods with nonzero sun and zero feature bits.
        s=a
        for fun in ("at_night","period_has"):
            s=body(s,"bool "+fun,"    return "+("skyarc_other_period" if arm=="F" else "false")+";")
        if arm=="F":
            s=s.replace("bool at_night(\n","constant bool skyarc_other_period [[function_constant(0)]];\nbool at_night(\n")
        return s
    if arm=="B":
        # Read the triangle actually used by the elevation interpolation.
        start=a.index("    metal::float4 _e25 = height_tex.read",a.index("float bed("))
        end=a.index("\n}",start)
        return a[:start]+"""    const bool upper = d_5.x + d_5.y > 1.f;
    const float v = height_tex.read(metal::uint2(m + metal::int2(upper ? 1 : 0)),0).x;
    const float b = height_tex.read(metal::uint2(m + metal::int2(1,0)),0).x;
    const float c = height_tex.read(metal::uint2(m + metal::int2(0,1)),0).x;
    return upper ? (v + (c-v)*(1.f-d_5.x)) + (b-v)*(1.f-d_5.y)
                 : (v + (b-v)*d_5.x) + (c-v)*d_5.y;"""+a[end:]
    raise ValueError(arm)
