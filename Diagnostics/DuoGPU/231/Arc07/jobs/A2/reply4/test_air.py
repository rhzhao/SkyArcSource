#!/usr/bin/env python3
"""T4: replays each counterexample of review/lab4-neon against the old and the strict tool, then more negatives. In memory only."""
import json, random, re, sys
from pathlib import Path
J = Path(__file__).resolve().parent; sys.path[:0] = [str(J), str(J.parent / "final")]
import airstrict as S, airfull as O
D = J.parents[2]; R = D / "tools/hlp/r2"
CP = ["facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass"]
MAP = {"hlp_" + n: n for n in CP}; ADD = list(MAP)
F, C = (R / "F.ll").read_text(), (R / "COPY.ll").read_text(); f = S.Module(text=F); of = O.Module(text=F); rows = []; ok = True


def strict(a, b):
    try:
        x = f if a is F else S.Module(text=a); y = S.Module(text=b)
        l, c = S.problems(S.lib(x, y, ADD, ["hlp_facade_fs"])), S.problems(S.chain(x, "facade_fs", y, "hlp_facade_fs", MAP))
        return ("same" if not l else "different"), ("same" if not c else "different"), {**{"lib " + k: v for k, v in l.items()}, **{"chain " + k: v for k, v in c.items()}}
    except S.Unrecognised as e:
        return "refused", "refused", str(e)


def old(a, b):
    try:
        x = of if a is F else O.Module(text=a); y = O.Module(text=b)
        return tuple("same" if O.clean(r) else "different" for r in (O.lib(x, y, ADD), O.chain(x, "facade_fs", y, "hlp_facade_fs", MAP)))
    except Exception as e:
        return "refused", "refused"


def case(name, b, want_lib, want_chain, a=F):
    global ok
    if b == C and "unchanged" not in name: raise ValueError(f"{name}: no edit")
    o, s = old(a, b), strict(a, b); good = s[:2] == (want_lib, want_chain); ok &= good
    rows.append(dict(case=name, old=o, strict=s[:2], why=s[2])); w = json.dumps(s[2], ensure_ascii=False)
    print("OK  " if good else "BAD ", f"{name}: old {'/'.join(o)}, strict {'/'.join(s[:2])}", "" if w == "{}" else w[:150])


def once(t, a, b):
    if t.count(a) != 1: raise ValueError(f"{t.count(a)} x {a[:70]}")
    return t.replace(a, b)


def raw(t, n): return re.search(rf'^define [^\n@]*@"?{re.escape(n)}"?\(.*?^\}}', t, re.M | re.S)[0]
def full(n, m=None): return next(k for k in (m or f).fn if S.short(k) == n)
def edit(t, n, fn): b = raw(t, n); return once(t, b, fn(b))


def shuffle(t, what, seed):
    ids = sorted(set(re.findall(r"^attributes #(\d+)" if what == "#" else r"^!(\d+) =", t, re.M)), key=int); new = ids[:]; random.Random(seed).shuffle(new); p = dict(zip(ids, new))
    pat = r"(?<= )#(\d+)\b" if what == "#" else r'(?<![\w"])!(\d+)\b'
    return "\n".join(re.sub(pat, lambda k: what + p[k[1]], l) if l[:1] in "da! " or l[:1].isdigit() else l for l in t.split("\n"))


c = S.Module(text=C); sea = raw(C, "sea_fs"); rec = c.entry["hlp_facade_fs"][1]; free = str(max(map(int, c.node)) + 1)
print("-- must stay equal"); case("unchanged COPY", C, "same", "same")
case("attribute numbers shuffled", shuffle(C, "#", 1), "same", "same"); case("metadata numbers shuffled", shuffle(C, "!", 2), "same", "same")
case("comment added after an instruction and a type", once(C, "%struct._sampler_t = type opaque\n", '%struct._sampler_t = type opaque ; "x" !9 #4\n'), "same", "same")
zl = lambda t: t.replace("_Z12facade_glass", "_ZL12facade_glass").replace("_Z16hlp_facade_glass", "_ZL16hlp_facade_glass")
case("CE-A5 facade_glass with _ZL names in both", zl(C), "same", "same", zl(F))
print("-- review counterexamples")
case("CE-A1 second !air.fragment record for hlp_facade_fs", re.sub(r"(!air\.fragment = !\{\s*)", rf"\1!{free}, ", C + f"\n!{free} = !{{ptr @hlp_facade_fs, !{{}}, !{{}}}}\n", count=1), "refused", "refused")
case("CE-A2 unreferenced @llvm.global_ctors", C + "\n@llvm.global_ctors = appending global [1 x { i32, ptr, ptr }] [{ i32, ptr, ptr } { i32 65535, ptr @hlp_facade_fs, ptr null }]\n", "different", "different")
cls = lambda t, n: re.sub(rf"(define [^\n]*@{n}\([^{{]*\{{\n)", r"\1  %ce = alloca %class.RayCfg, align 4\n", t, count=1)
A3 = lambda t, body: cls(t + f"\n%class.RayCfg = type {body}\n", "facade_fs")
case("CE-A3 %class.RayCfg layout changes", cls(A3(C, "{ i64, double }"), "hlp_facade_fs"), "different", "different", A3(F, "{ i32, float }"))
case("CE-A3 control, same layout", cls(A3(C, "{ i32, float }"), "hlp_facade_fs"), "same", "same", A3(F, "{ i32, float }"))
print("-- anything not recognised is refused")
for n, x in (("alias", "@x = alias float, float* @y"), ("comdat", "$x = comdat any"), ("module asm", 'module asm "nop"'), ("use-list order", "uselistorder i32 0, { 1, 0 }"), ("unknown named metadata", "!air.mesh = !{!0}"),
             ("free text", "hello"), ("second type of one name", "%struct.Bounce = type { float }"), ("second attribute group", "attributes #0 = { nounwind }"), ("orphan metadata node", f"!{free} = !{{i32 1}}"),
             ("second list of one name", "!air.version = !{!0}"), ("second target", 'target triple = "x"'), ("numbered type", "%7 = type { float }")):
    case(n, C + x + "\n", "refused", "refused")
case("unknown % name in a body", edit(C, "sea_fs", lambda b: b.replace("{\n", "{\n  %q = add i32 0, %nowhere\n", 1)), "refused", "refused")
case("unknown @ name in a body", edit(C, "sea_fs", lambda b: b.replace("{\n", "{\n  call void @nowhere()\n", 1)), "refused", "refused")
case("function twice", C + sea + "\n", "refused", "refused"); case("function not closed", C + sea[:-1], "refused", "refused")
case("entry record names no function", re.sub(rf"^!{rec} = .*$", f"!{rec} = !{{i32 0}}", C, flags=re.M), "refused", "refused")
print("-- content changes")
g = re.search(r"@air\.fwidth\.v3f32\([^\n]* #(\d+)\n", re.search(r"^define.*?@_Z\d+hlp_f1_landscape.*?^\}", C, re.M | re.S)[0])[1]
case("convergent dropped, number kept", re.sub(rf"^(attributes #{g} = \{{ )convergent ", r"\1", C, flags=re.M), "different", "different")
case("struct layout gains a field", once(C, "%struct.F1Surface = type { <4 x float>, i8, [15 x i8] }", "%struct.F1Surface = type { <4 x float>, i8, [15 x i8], float }"), "different", "different")
case("unused type and unused global added", C + "%class.New = type { i32 }\n@k = internal constant i32 3\n", "different", "different")
case("unused declaration added", C + "declare void @air.new()\n", "different", "different")
case("fast math option off", once(C, '"air.compile.fast_math_enable"', '"air.compile.fast_math_disable"'), "different", "different")
case("compiler version differs", re.sub(r'!"Apple metal version [^"]*"', '!"Apple metal version 1"', C), "different", "different")
case("private chain calls the original facade_glass", edit(C, full("hlp_f1_forward", c), lambda b: b.replace("@" + full("hlp_facade_glass", c) + "(", "@" + full("facade_glass", c) + "(")), "same", "different")
case("sea_fs, outside the chain, loses a fast flag", edit(C, "sea_fs", lambda b: b.replace("fmul fast", "fmul", 1)), "different", "same")
case("one extra function", C + sea.replace("@sea_fs(", "@stray_fs(") + "\n", "different", "same")
extra = C + sea.replace("@sea_fs(", "@stray_fs(") + f"\n!{free} = " + c.node[c.entry["sea_fs"][1]].replace("@sea_fs", "@stray_fs") + "\n"
case("one extra entry", re.sub(r"(!air\.fragment = !\{)", rf"\1!{free}, ", extra), "different", "same")
missed = [r["case"] for r in rows if "same" in r["old"] and any(o == "same" and s != "same" for o, s in zip(r["old"], r["strict"]))]
print(f"{len(rows)} cases, old tool accepted {len(missed)} that the strict tool refuses or reports, at least in one of lib/chain"); (J / "test_air.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
print("CASES AS EXPECTED" if ok else "UNEXPECTED RESULT"); sys.exit(not ok)
