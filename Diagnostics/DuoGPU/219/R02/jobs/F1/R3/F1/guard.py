"""JM1, local to the F1 R3 packet. M1 Analysis is supplied by the caller."""
import re


def reachable(a):
    todo, seen = ["facade_fs"], set()
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(k for k,_,_ in a.bodies[name].calls)
    return seen


def guard(baseline, candidate):
    """Reject all helper exits and cross-lane communication, even post-derivative.

    No later return/derivative dominance inference is needed while JF1-R2-01
    remains deferred. Hidden implicit-LOD changes anywhere in the closure
    are rejected independently of counts in other functions.
    """
    original = reachable(baseline)
    for name in reachable(candidate):
        body = candidate.bodies[name]
        if re.search(r"\b(?:simd_\w+|quad_\w+|discard_fragment|discard|is_helper_thread)\b", body.t):
            raise ValueError("helper exit, discard or lane exchange in " + name)
        effects = [(op, mask) for category,op,mask,_ in body.ops if category=="deriv"]
        if name in ("f1_landscape","f1_opaque_core"):
            if effects != [("fwidth",0)] or not (
                body.t.index("district_normal(") < body.t.index("metal::fwidth(")
                < body.t.index("at_night(")):
                raise ValueError("derivative order " + name)
        elif effects and (name not in original or body.t != baseline.bodies[name].t):
            raise ValueError("modified derivative or implicit LOD in " + name)
        if (name not in original or body.t != baseline.bodies[name].t) and re.search(r"\.\s*(?:gather\w*|calculate_\w+)\s*\(",body.t):
            raise ValueError("unapproved gather or LOD in " + name)
    before, after = (a.profile("facade_fs") for a in (baseline,candidate))
    for op in ("dfdy","dfdx","fwidth"):
        if before[("deriv",op,0)] != 1 or after[("deriv",op,0)] != 1:
            raise ValueError("missing straight-line " + op)
    for effect,count in after.items():
        if effect[0]=="deriv" and count > before[effect]:
            raise ValueError("new derivative path " + str(effect))


def mutants(m, base, text):
    # Includes hidden callees and late exits after the original fwidth.
    trials = [
        ("metal::float3 _e54 = metal::fwidth(s_22.local);",
         "if (metal::simd_is_helper_thread()) { return metal::float4(0.0); }\n"),
        ("float footprint_1 =", "if (simd_is_helper_thread()) { return metal::float4(0.0); }\n"),
        ("float _e259 = span_1.y;", "if (simd_is_helper_thread()) { return colour; }\n"),
        ("float _e259 = span_1.y;", "float temp = metal::quad_sum(fp_7);\n"),
        ("float _e259 = span_1.y;", "metal::discard_fragment();\n"),
        ("float _e259 = span_1.y;", "float leak = metal::dfdx(fp_7);\n"),
        ("float _e259 = span_1.y;", "float leak = noise_tex.sample(repeat_samp, q_18).x;\n"),
        ("float _e259 = span_1.y;", "float leak = noise_tex.gather(repeat_samp, q_18).x;\n"),
    ]
    for position, attack in trials:
        assert position in text
        altered = m.Analysis(text.replace(position,attack + position,1))
        try:
            guard(base,altered)
        except ValueError:
            continue
        raise AssertionError(attack)
    return len(trials)
