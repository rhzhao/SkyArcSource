#!/usr/bin/env python3
"""A probe: clear_dusk joint-fragment diagnostics for R2E. Text only; r2 is read, never written.
   python3 -B gen.py

Every library evaluates two paths a, b in one fragment.
  FF F, renamed verbatim F      CC cut, renamed cut      FC F, cut      CF cut first, then F
LEVEL colours (FF CC FC CF), on the largest channel gap of the linear shader output:
  equal bits: F colour | <= 0.00015 blue | <= 1/255 green | more: magenta | NaN/Inf: yellow
GAP: F colour up to 0.00015, above that magenta, NaN/Inf yellow. GAPneg: same with the r2 fault.
0.00015 is under half an 8-bit sRGB code at the steepest slope (0.5 / 255 / 12.92 = 0.0001518).
"""
import hashlib, runpy, sys
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent; R2 = HERE.parent / "r2"
GEN = "a3bb0a500dcf3136f2e81595327a8f5a00c14b7a502c710d39ab9c2b98dcd46c"
assert hashlib.sha256((R2 / "gen.py").read_bytes()).hexdigest() == GEN, "r2/gen.py changed"
g = runpy.run_path(str(R2 / "gen.py"))
LIB, CALL, one, block = "clear_dusk", g["CALL"], g["one"], g["block"]
BLUE = "metal::float4(0.0, 0.0, 1.0, 1.0)"
ARMS = ("FF", "CC", "FC", "CF", "GAP", "GAPneg")


def tail(a, b, level):
    small = BLUE if level else a
    big = f"((pd_top <= 0.00392157) ? {g['GREEN']} : {g['MAGENTA']})" if level else g["MAGENTA"]
    return (f"    metal::float4 pd_out = {a};\n"
            f"    metal::uint4 pd_a = as_type<metal::uint4>({a});\n    metal::uint4 pd_b = as_type<metal::uint4>({b});\n"
            "    if (metal::any(pd_a != pd_b)) {\n"
            f"        metal::float4 pd_gap = metal::abs({a} - {b});\n"
            "        float pd_top = metal::max(metal::max(pd_gap.x, pd_gap.y), metal::max(pd_gap.z, pd_gap.w));\n"
            f"        pd_out = (pd_top <= 0.00015) ? {small} : {big};\n    }}\n"
            "    if (metal::any((pd_a & metal::uint4(0x7f800000u)) == metal::uint4(0x7f800000u)) || "
            "metal::any((pd_b & metal::uint4(0x7f800000u)) == metal::uint4(0x7f800000u))) {\n"
            f"        pd_out = {g['YELLOW']};\n    }}\n")


def build(src, cls, arm):
    args = block(src, g["ENTRY"]); args = args[args.index(CALL) + len(CALL):]; args = args[:args.index("\n") + 1]
    call = lambda v, fn: f"    metal::float4 {v} = {fn}_landscape({args}"
    q, z, r = f"q{cls.lower()}", f"z{cls.lower()}", f"r{cls.lower()}"
    cutb = g["chain"](src, cls, q + "_")
    if arm == "GAPneg":                                    # the fault of r2 EQUIV-NEG
        cutb = one(cutb, "((0.79 + (0.24 * _e126))", "((0.59 + (0.24 * _e126))")
        cutb = one(cutb, "((0.85 + (0.16 * _e1141))", "((0.65 + (0.16 * _e1141))")
    if arm == "FF": body, code = g["chain"](src, "NULL", z + "_"), call("_e5", "f1") + call("pd_x", z)
    elif arm == "CC": body, code = cutb + g["chain"](src, cls, r + "_"), call("_e5", q) + call("pd_x", r)
    elif arm == "CF": body, code = cutb, call("pd_x", q) + call("_e5", "f1")
    else: body, code = cutb, call("_e5", "f1") + call("pd_x", q)
    line = CALL + args                                      # put() swaps the text up to the open bracket
    t = g["put"](src, body, CALL, tail("_e5", "pd_x", not arm.startswith("GAP")), "    return facade_fsOutput { pd_out };\n", f"probe {cls} {arm}")
    i = t.index(g["ENTRY"]); return t[:i] + one(t[i:], line, code)


def check(src, t):
    i = src.index(g["ENTRY"]); n = len(block(src, g["ENTRY"]))
    assert t[:i] == src[:i] and t.endswith(src[i + n:]), "F text changed"
    new = t[i:len(t) - len(src[i + n:])]
    assert all(new.count(a) == new.count(b) for a, b in ("{}", "()", "[]"))
    assert t.count(g["ENTRY"]) == 1 and "function_constant" not in t
    assert not any(k in t for k in ("g.sun.w", "g.climate.x", "g.atmosphere.x")), "not a dusk text"
    ent = block(t, g["ENTRY"]); assert ent.count("_landscape(") == 2 and "return facade_fsOutput { pd_out };" in ent


def main():
    src = g["load"](LIB); (HERE / "slots").mkdir(exist_ok=True)
    for arm in ARMS:
        rows = ""
        for c in "HOG":
            t = build(src, c, arm); check(src, t)
            p = HERE / c / f"{LIB}-{arm}.metal"; p.parent.mkdir(exist_ok=True); p.write_text(t)
            rows += f"{c.lower()}\t{g['mask'](g['KEYS'][c]):x}\t{1 << g['ANY'][c]:x}\t{g['digest'](t)}\tfacade_fs\t{p}\n"
        (HERE / f"slots/{LIB}-{arm}.tsv").write_text(rows)
        ref = [l.split("\t")[:3] for l in (R2 / f"slots/{LIB}-hog.tsv").read_text().splitlines()]
        assert [l.split("\t")[:3] for l in rows.splitlines()] == ref, "route differs from R2C"
    print(len(ARMS) * 3, "libraries,", len(ARMS), "slot tables, static checks ok")


if __name__ == "__main__": main()
