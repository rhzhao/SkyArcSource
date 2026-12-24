"""JM1, local to the F1 R5 packet. M1 Analysis is supplied by the caller."""
import re
from collections import Counter


def reachable(a, root="facade_fs"):
    todo, seen = [root], set()
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(k for k,_,_ in a.bodies[name].calls)
    return seen


def guard_vertex(baseline, candidate):
    """Guard the actual VS call graph. Preserve inherited explicit samples
    only in their unmodified A1 owner. New helpers cannot issue a texture op.
    """
    original=reachable(baseline,'facade_vs')
    for name in sorted(reachable(candidate,'facade_vs')):
        body=candidate.bodies[name]
        if re.search(r'\b(?:simd_\w+|quad_\w+|discard_fragment|discard|is_helper_thread)\b',body.t):
            raise ValueError('vertex lane or exit in '+name)
        if re.search(r'\.\s*(?:gather\w*|calculate_\w+)\s*\(',body.t):
            raise ValueError('vertex gather or LOD in '+name)
        if any(category=='deriv' for category,_,_,_ in body.ops):
            raise ValueError('vertex derivative or implicit sample in '+name)
        if name not in original or body.t!=baseline.bodies[name].t:
            if body.ops or re.search(r'\.\s*(?:sample\w*|read|write)\s*\(',body.t):
                raise ValueError('new vertex effect in '+name)
    before,after=(a.profile('facade_vs') for a in (baseline,candidate))
    if after-before:
        raise ValueError('new vertex effect path')


def guard(baseline, candidate):
    """Reject all helper exits and cross-lane communication, even post-derivative.

    No later return/derivative dominance inference is needed while JF1-R2-01
    remains deferred. Hidden implicit-LOD changes anywhere in the closure
    are rejected independently of counts in other functions.
    """
    guard_vertex(baseline, candidate)
    closure=reachable(candidate)
    for name in closure:
        body = candidate.bodies[name]
        if re.search(r"\b(?:simd_\w+|quad_\w+|discard_fragment|discard|is_helper_thread)\b", body.t):
            raise ValueError("helper exit, discard or lane exchange in " + name)
    check_period(baseline,candidate)
    original = reachable(baseline)
    for name in closure:
        body = candidate.bodies[name]
        effects = [(op, mask) for category,op,mask,_ in body.ops if category=="deriv"]
        if name in ("f1_landscape","f1_opaque_core"):
            if effects != [("fwidth",0)] or not (
                body.t.index("district_normal(") < body.t.index("metal::fwidth(")
                < re.search(r"(?<![.\w:])at_night\(",body.t).start()):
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

    # No redefinition of shared dependencies, including the original night
    # scene or sunset chain. The second PSO is permitted to omit cold functions.
    original,actual=baseline.unit.fns,candidate.unit.fns
    for name in (set(actual)&set(original))-{'facade_vs','facade_fs'}:
        if actual[name].text!=original[name].text:
            raise ValueError('mutated A helper '+name)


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
    # Target the actual owner and assert the intended reason, not a
    # coincidental change to any other common function.
    for i,(position,attack) in enumerate(trials):
        assert position in text
        owner='f1_landscape' if i<2 else 'wall_finish'
        old=m.Unit(text).fns[owner].text
        assert old.count(position)==1
        altered=m.Analysis(text.replace(old,old.replace(position,attack+position,1),1))
        expected=('helper exit, discard or lane exchange in ' if i<5 else
                  'modified derivative or implicit LOD in ' if i<7 else
                  'unapproved gather or LOD in ')+owner
        try:
            guard(base,altered)
        except ValueError as exc:
            assert str(exc)==expected,(str(exc),expected)
            continue
        raise AssertionError(attack)
    return len(trials)


def check_period(base, after):
    """Native definition, arity, location, branch and call target must all survive."""
    original = base.unit.fns
    actual = after.unit.fns
    closure = reachable(after)
    for name in ('at_night','sunset','no_direct_sun','period_has'):
        if name not in actual:
            if name in closure or name in ('at_night','no_direct_sun'):
                raise ValueError('missing original '+name)
            continue  # slim companion may have discarded unreachable functions
        if actual[name].text != original[name].text:
            raise ValueError('changed native predicate '+name)
    if not {'at_night','no_direct_sun'}.issubset(closure):
        raise ValueError('native predicate not reached')
    native = 'at_night(g)' if original['at_night'].params() else 'at_night()'
    light = '    bool _e90 = no_direct_sun(g);'
    direct = '    bool _e60 = '+native+';\n    if (_e60) {'
    permitted={
        'f1_forward':'landscape','f1_landscape':'landscape','f1_opaque_core':'landscape',
        'f1_paving':'district_paving','f1_ground_radiance':'ground_radiance','f1_town_sun':'town_sun',
    }
    fields=r'\bg\s*\.\s*(?:sun\s*\.\s*w|canopy_origin\s*\.\s*w)\b'
    def uniforms(t):
        return Counter(s.strip() for s in t.splitlines() if re.search(fields,s))
    for name in set(actual)-set(original):
        if name!='f1_page_night' and ('night' in name or 'period' in name or
                                     'sunset' in name or 'direct_sun' in name):
            raise ValueError('shadow time helper '+name)
        if re.search(r'\bbool\s+'+re.escape(name)+r'\s*\(',actual[name].text):
            raise ValueError('new boolean helper '+name)
        text = after.bodies[name].t
        # Even an exact copy of a statement from another function is invalid.
        # Only the original owner can supply uniform reads, with no duplicates.
        origin=permitted.get(name)
        if uniforms(text)-(uniforms(base.bodies[origin].t) if origin else Counter()):
            raise ValueError('unexpected period uniform in '+name)
        if origin is None and any(n in ('at_night','sunset','no_direct_sun','period_has') for n,_,_ in after.bodies[name].calls):
            raise ValueError('unexpected time call in '+name)
    for name in ('f1_landscape','f1_opaque_core','landscape'):
        if name not in closure:
            continue
        body = after.bodies[name]
        t = body.t
        if t.count(direct) != 1 or t.count(light)!=1:
            raise ValueError('night or no_direct_sun call changed in '+name)
        if len(re.findall(r'(?<![\w.:])at_night\s*\(', t)) != 1:
            raise ValueError('noncanonical night call')
        target = 'f1_page_night' if name=='f1_opaque_core' else 'night_scene'
        order = ('district_normal(', 'metal::fwidth(', direct, '= '+target+'(', light, 'flight_sun(')
        if any(x not in t for x in order) or sorted(order,key=t.index)!=list(order):
            raise ValueError('time or derivative order '+name)
        for predicate in ('at_night','no_direct_sun'):
            if [flags for callee,flags,_ in body.calls if callee==predicate] != (
                [flags for callee,flags,_ in base.bodies['landscape'].calls if callee==predicate]
            ):
                raise ValueError('predicate control flow changed '+predicate)
    if 'f1_landscape' in closure:
        name = 'f1_paving' if 'f1_paving' in closure else 'district_paving'
        rx = r'(?<![\w.:])period_has\(([^)]+)\)'
        if name not in closure or re.findall(rx,after.bodies[name].t) != re.findall(rx,base.bodies['district_paving'].t):
            raise ValueError('lost original water period calls')
