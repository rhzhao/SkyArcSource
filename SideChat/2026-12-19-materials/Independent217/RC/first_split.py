"""Offline design draft. One JSON document per pair and invocation, stdin -> stdout."""
import json
import re
import sys

SIGN, INF, FRAC = 1 << 31, 0x7f800000, 0x007fffff
UNIT = 1 << 149
CONTEXT = "freeze snapshot frame view quality invocation math plan".split()
ARITY = {"input": 0, "mad": 3, "power": 2, "flag": None, "read": None, "alu": None}
OPS = {"mad": {"fma", "mul_add", "mad_unknown"}, "power": {"pow", "powr"}}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def token(x):
    return isinstance(x, str) and x.strip() == x and x not in ("", "?", "unknown")


def mapping(obj, label, keys=None):
    require(isinstance(obj, dict) and obj and all(token(k) and token(v)
            for k, v in obj.items()), f"missing identity in {label}")
    if keys is not None:
        require(set(obj) == set(keys), f"wrong fields in {label}")
    return obj


def word(x):
    return f"{x:08x}"


def kind(x):
    v = x & ~SIGN
    if v > INF:
        return "qNaN" if v & 0x400000 else "sNaN"
    if v == INF:
        return "-inf" if x & SIGN else "+inf"
    if v == 0:
        return "-0" if x else "+0"
    return "subnormal" if v <= FRAC else "normal"


def finite(x):
    return (x & ~SIGN) < INF


def rank(x):
    # For finite operands only. Zero signs have a separate comparison.
    return -(x & ~SIGN) if x & SIGN else x


def units(x):
    # Integer multiples of 2^-149 for a finite binary32.
    e = (x >> 23) & 255
    m = x & FRAC
    if e:
        m = ((1 << 23) | m) << (e - 1)
    return -m if x & SIGN else m


def round32(n, zero_sign=0):
    # Exact input n * 2^-298, rounded once to nearest, ties to even.
    sign = SIGN if n < 0 else (zero_sign if n == 0 else 0)
    n = abs(n)
    shift = max(149, n.bit_length() - 24)
    q, r = divmod(n, 1 << shift)
    if r > 1 << (shift - 1) or (r == 1 << (shift - 1) and q & 1):
        q += 1
    if q == 1 << 24:
        q >>= 1
        shift += 1
    if q < 1 << 23:
        return sign | q
    exponent = shift - 148
    if exponent >= 255:
        return sign | INF
    return sign | (exponent << 23) | (q & FRAC)


def models(a, b, c):
    # Finite inputs. Exact cancellation is +0 except for -0 plus -0.
    product = units(a) * units(b)
    addend = units(c) * UNIT
    ps = (a ^ b) & SIGN
    fused = round32(product + addend, ps & c if not product and not addend else 0)
    p = round32(product, ps)
    separate = (round32(units(p) * UNIT + addend,
                        p & c if not units(p) and not addend else 0)
                if finite(p) else p)
    return fused, separate


def describe(family, x, y, args, changed):
    out = {"classes": [kind(x), kind(y)]}
    if family == "flag":
        return {"value": "CONTROL"}
    if any((z & ~SIGN) > INF for z in (x, y)):
        out["value"] = ("NAN_BITS" if all((z & ~SIGN) > INF for z in (x, y))
                        else "NAN_ONE_SIDE")
    elif not (finite(x) and finite(y)):
        out["value"] = "INFINITY"
    elif {x, y} == {0, SIGN}:
        out["value"] = "SIGNED_ZERO"
    else:
        out.update(value="FINITE", ulp=abs(rank(x) - rank(y)))
    if changed:
        out.update(site="UPSTREAM", changed_args=changed)
    elif family == "mad" and all(map(finite, args)):
        f, s = models(*args)
        out["rne"] = {"fused": word(f), "separate": word(s)}
        out["site"] = ("FMA_PATTERN" if f != s and {x, y} == {f, s}
                       else "MAD_UNRESOLVED")
    elif family == "power":
        a, b = args
        out["site"] = ("POWER_SAME_ARGS" if all(map(finite, args))
                       and rank(a) > 0 and rank(b) > 0 else "POWER_EDGE")
    else:
        out["site"] = {"input": "INPUT", "read": "READ", "flag": "CONTROL",
                       "mad": "MAD_SPECIAL"}.get(family, "ALU")
    return out


def get_plan(rows):
    require(isinstance(rows, list) and rows, "empty plan")
    plan = {}
    for row in rows:
        require(isinstance(row, list) and len(row) == 3, "bad plan row")
        name, family, deps = row
        require(token(name) and name not in plan and token(family) and family in ARITY,
                f"bad or repeated node {name}")
        require(isinstance(deps, list) and all(token(d) and d in plan for d in deps),
                f"invalid dependency order at {name}")
        require(len(deps) == ARITY[family] if ARITY[family] is not None
                else bool(deps), f"bad arity at {name}")
        require(family not in OPS or all(plan[d][0] != "flag" for d in deps),
                f"flag used as float at {name}")
        plan[name] = family, deps
    return plan


def decode(rows, plan, side):
    require(isinstance(rows, list), f"missing trace {side}")
    values, ops = {}, {}
    for row in rows:
        require(isinstance(row, list) and len(row) == 4, f"bad trace row {side}")
        name, op, deps, bits = row
        require(token(name) and name in plan and name not in values,
                f"extra or repeated node {side}/{name}")
        family, expected = plan[name]
        require(deps == expected and token(op) and op in OPS.get(family, {family}),
                f"operation or dependency mismatch {side}/{name}")
        require(isinstance(bits, str) and re.fullmatch("[0-9a-fA-F]{8}", bits),
                f"bad word {side}/{name}")
        values[name], ops[name] = int(bits, 16), op
        require(family != "flag" or values[name] in (0, 1), f"bad flag {name}")
    require(values.keys() == plan.keys(), f"missing nodes {side} {sorted(plan.keys()-values.keys())}")
    return values, ops


def compare(doc):
    require(isinstance(doc, dict) and doc.get("schema") == "rc1", "bad schema")
    ctx = mapping(doc["context"], "context", CONTEXT)
    resources = mapping(doc["resources"], "resources")
    routes = mapping(doc["routes"], "routes", ("ref", "rust"))
    require(routes["ref"] != routes["rust"], "identical route IDs")
    sides = ("ref", "rust")
    for side in sides:
        arm = doc[side]
        require(isinstance(arm, dict) and arm["complete"] is True, f"incomplete {side}")
        if arm["route"] != routes[side]:
            return {"status": "ROUTE_MISMATCH", "side": side}
        got = mapping(arm["context"], side, CONTEXT)
        if got != ctx:
            return {"status": "SAMPLE_MISMATCH", "side": side,
                    "fields": [k for k in ctx if ctx[k] != got[k]]}
    bad = []
    for side in sides:
        actual = mapping(doc[side]["resources"], side)
        for k in sorted(resources.keys() | actual.keys()):
            if resources.get(k) != actual.get(k):
                bad.append([side, k, resources.get(k), actual.get(k)])
    if bad:
        return {"status": "RESOURCE_MISMATCH", "bindings": bad}
    plan = get_plan(doc["nodes"])
    (a, opa), (b, opb) = [decode(doc[s]["trace"], plan, s) for s in sides]
    diffs, local, hazards, variants = [], [], [], []
    first_float = None
    first_control = None
    for name, (family, deps) in plan.items():
        x, y = a[name], b[name]
        if opa[name] != opb[name]:
            variants.append([name, opa[name], opb[name]])
        if not finite(x) or not finite(y):
            hazards.append([name, word(x), word(y)])
        if x == y:
            continue
        if family == "flag":
            if first_control is None:
                first_control = name
        elif first_float is None:
            first_float = name
        changed = [d for d in deps if a[d] != b[d]]
        if not changed:
            local.append(name)
        diffs.append(dict(node=name, bits=[word(x), word(y)], ops=[opa[name], opb[name]],
                          args=[[d, word(a[d]), word(b[d])] for d in deps],
                          **describe(family, x, y, [a[d] for d in deps], changed)))
    return {"status": "DIFF" if diffs else ("NONFINITE" if hazards else "OBSERVED_EQUAL"),
            "first": diffs[0]["node"] if diffs else None, "first_float": first_float,
            "first_control": first_control, "same_input_sites": local,
            "differences": diffs, "nonfinite": hazards, "op_changes": variants}


if __name__ == "__main__":
    try:
        result = compare(json.load(sys.stdin, object_pairs_hook=unique))
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        result = {"status": "INVALID", "reason": str(error)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit({"OBSERVED_EQUAL": 0, "DIFF": 1, "NONFINITE": 1}.get(result["status"], 2))
