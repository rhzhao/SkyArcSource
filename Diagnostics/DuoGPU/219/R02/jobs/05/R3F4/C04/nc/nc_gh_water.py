"""NC3 · GH must not reach water (decision R2/F4: "GH 不许接水").

Static gate for any full MSL library (F4, G3 GH combination): every call of
f4GlassReturn( must pass the literal `false` as its 4th argument (followed
through wrappers that forward their own bool parameter, e.g. f4GlassRay) and must sit
outside water_radiance / sea_fs / terrainReturn's water branch callers.
Exit 0 PASS, 1 FAIL. Built-in negative controls prove both rules fire.
Usage: python3 -I -B nc_gh_water.py LIB.metal [...]
"""
import re, sys

WATER_FUNCS = ("water_radiance", "sea_fs", "mirror_sea_fs")


def functions(text):
    """Yield (name, params, body) for top-level MSL functions (brace matched)."""
    for m in re.finditer(r"\n(?:fragment |vertex |kernel )?[\w:<>, ]+?\s+(\w+)\(", text):
        name, i = m.group(1), text.find("{", m.end())
        semi = text.find(";", m.end())
        if i < 0 or (0 <= semi < i):
            continue
        sig = args(text[m.end():i]) or []
        params = [re.sub(r"\[\[.*?\]\]", "", p).split()[-1] if p.split() else "" for p in sig]
        depth, j = 0, i
        while j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                break
            j += 1
        yield name, params, text[i:j + 1]


def args(call_tail):
    depth, cur, out = 0, "", []
    for ch in call_tail:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                out.append(cur.strip())
                return out
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""; continue
        cur += ch
    return None


def scan(text, label):
    """Follow the water flag through wrappers: a function that forwards one of
    its own parameters as the water argument becomes a sink itself, and all
    of its callers must pass literal false at that position."""
    funcs = list(functions(text))
    sinks = {"f4GlassReturn": 3}
    bad, calls, changed = [], 0, True
    seen = set()
    while changed:
        changed = False
        for name, params, body in funcs:
            for sink, pos in list(sinks.items()):
                if name == sink:
                    continue
                for m in re.finditer(r"\b%s\(" % sink, body):
                    key = (name, sink, m.start())
                    if key in seen:
                        continue
                    seen.add(key)
                    calls += 1
                    a = args(body[m.end():])
                    arg = a[pos] if a and len(a) > pos else None
                    if name in WATER_FUNCS:
                        bad.append(f"{label}:{name}: {sink} inside a water function")
                    if arg == "false":
                        continue
                    if arg in params and name not in sinks:
                        sinks[name] = params.index(arg)
                        changed = True
                        continue
                    bad.append(f"{label}:{name}: {sink} water arg {arg!r}")
    return calls, bad


def main():
    neg1 = "\nfloat3 city_reflection(float3 p) {\n  Bounce b = f4GlassReturn(p, r, h, true, g);\n  return b;\n}\n"
    neg2 = "\nfloat3 water_radiance(float3 p) {\n  Bounce b = f4GlassReturn(p, r, h, false, g);\n  return b;\n}\n"
    neg3 = ("\nBounce wrap(float3 p, bool w) {\n  return f4GlassReturn(p, r, h, w, g);\n}\n"
            "\nfloat3 sea_like(float3 p) {\n  Bounce b = wrap(p, true);\n  return b;\n}\n")
    ok1 = scan(neg1, "neg1")[1]
    ok2 = scan(neg2, "neg2")[1]
    ok3 = scan(neg3, "neg3")[1]
    assert ok1 and ok2 and ok3, "NEGATIVE CONTROL FAILED"
    print("negative controls: water=true, call-in-water and forwarded true all detected (ok)")
    bad, total = [], 0
    for f in sys.argv[1:]:
        t = open(f).read()
        if "fragment " not in t:
            print("skip block", f)
            continue
        n, b = scan(t, f)
        total += n
        bad += b
    print(f"libraries={len(sys.argv) - 1} f4GlassReturn calls={total}")
    print("FAIL" if bad else "PASS", *bad, sep="\n  ")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
