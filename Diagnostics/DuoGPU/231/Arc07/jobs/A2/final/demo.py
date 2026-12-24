#!/usr/bin/env python3
"""Shows what fix/airgraph.py misses and checks airfull.py. Edits text copies in tmp/ only; compiles nothing."""
import contextlib, io, json, random, re, sys
from pathlib import Path
J = Path(__file__).resolve().parent
sys.path[:0] = [str(J), str(J.parent / "fix")]
import airfull as N, airgraph as O
D = J.parents[2]; R = D / "tools/hlp/r2"
CP = ["facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass"]
MAP = {"hlp_" + n: n for n in CP}; ADD = list(MAP)
F, C = (R / "F.ll").read_text(), (R / "COPY.ll").read_text()
f = N.Module(text=F); ok = True; table = []


def want(name, x):
    global ok; ok &= bool(x); print("PASS" if x else "FAIL", name)


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()): return fn(*a)


def once(t, a, b):
    if t.count(a) != 1: raise ValueError(f"{t.count(a)} x {a[:80]}")
    return t.replace(a, b)


def raw(t, n):
    """The definition as written, comments included."""
    return re.search(rf'^define [^\n@]*@"?{re.escape(n)}"?\(.*?^\}}', t, re.M | re.S)[0]


def in_fn(t, name, fn):
    n = next(x for x in N.Module(text=t).fn if N.short(x) == name)
    b = raw(t, n); new = fn(b)
    if new == b: raise ValueError(f"no edit in {name}")
    return once(t, b, new)


def renumber(t, what, seed):
    """Numbers move, contents stay."""
    ids = sorted(set(re.findall(r"^attributes #(\d+)" if what == "#" else r"^!(\d+) =", t, re.M)), key=int)
    new = ids[:]; random.Random(seed).shuffle(new); p = dict(zip(ids, new))
    pat = r"(?<= )#(\d+)\b" if what == "#" else r'(?<![\w"])!(\d+)\b'
    return re.sub(r"^(?:define|declare|attributes|!|  |\d).*$", lambda m: re.sub(pat, lambda k: what + p[k[1]], m[0]), t, flags=re.M)


def group_of(t, line_pat):
    return re.search(r" #(\d+)", re.search(line_pat, t, re.M)[0])[1]


def drop(t, g, word):
    a = re.search(rf"^attributes #{g} = .*$", t, re.M)[0]
    return once(t, a, a.replace(word + " ", "", 1))


call_g, decl_g = group_of(C, r"^.*call .*@air\.fwidth\.v3f32\(.*$"), group_of(C, r"^declare .*@air\.fwidth\.v3f32\(.*$")
scope = lambda b: re.sub(r"!alias\.scope !(\d+)", lambda m: "!alias.scope !" + other[0], b, count=1)
m0 = N.Module(text=C); user = next(n for n in f.fn if len(set(re.findall(r"!alias\.scope !(\d+)", m0.fn[n]))) > 1)
s = re.findall(r"!alias\.scope !(\d+)", m0.fn[user]); other = [next(x for x in s if x != s[0])]
g1, g2 = call_g, group_of(C, r"^.*call .*@air\.intersect\.triangle_data\(.*$")
swap = lambda t: re.sub(rf"^attributes #({g1}|{g2}) =", lambda m: f"attributes #{g2 if m[1] == g1 else g1} =", t, flags=re.M)
entry = m0.entry["hlp_facade_fs"][1]
tex = next(i for i in N.MD.findall(m0.node[N.MD.findall(m0.node[entry])[1]]) if "ridge_mask" in m0.node[i])
other_fn = next(n for n in f.fn if n == "sea_fs")
glass = next(n for n in m0.fn if N.short(n) == "facade_glass"); hglass = next(n for n in m0.fn if N.short(n) == "hlp_facade_glass")
extra = raw(C, other_fn).replace("@sea_fs(", "@stray_fs(")
opt = re.search(r'"air\.compile\.fast_math_enable"', C)
# name, text, lib should be clean, chain should be clean
CASES = [
    ("unchanged COPY", C, 1, 1),
    ("drift: attribute numbers shuffled", renumber(C, "#", 1), 1, 1),
    ("drift: metadata numbers shuffled", renumber(C, "!", 2), 1, 1),
    ("drift: both shuffled again", renumber(renumber(C, "!", 3), "#", 4), 1, 1),
    (f"attribute #{call_g} at call sites loses convergent", drop(C, call_g, "convergent"), 0, 0),
    (f"attribute #{decl_g} on declarations loses convergent", drop(C, decl_g, "convergent"), 0, 0),
    (f"contents of #{g1} and #{g2} exchanged, numbers kept", swap(C), 0, 0),
    (f"{N.short(user)}, outside the chain: one alias scope points at another", in_fn(C, N.short(user), scope), 0, int(user not in m0.closure("hlp_facade_fs"))),
    ("private entry: texture slot of ridge_mask 4 -> 3", once(C, f"!{tex} = " + m0.node[tex], f"!{tex} = " + m0.node[tex].replace("i32 4, i32 1", "i32 3, i32 1", 1)), 0, 0),
    ("%struct.Bounce layout changed", re.sub(r"^(%struct\.Bounce = type \{ float, \[)12", r"\g<1>28", C, flags=re.M), 0, 0),
    ("private chain calls the original facade_glass", in_fn(C, "hlp_f1_forward", lambda b: b.replace("@" + hglass + "(", "@" + glass + "(")), 1, 0),
    ("extra: sea_fs, outside the chain, one fast flag removed", in_fn(C, "sea_fs", lambda b: b.replace("fmul fast", "fmul", 1)), 0, 1),
    ("extra: one unexpected function added", once(C, raw(C, other_fn), raw(C, other_fn) + "\n\n" + extra), 0, 1),
    ("extra: sea_fs and its entry record removed", re.sub(rf"(^!air\.fragment = .*?)!{m0.entry[other_fn][1]}, ", r"\1", C.replace(re.search(r"^define [^\n]*@sea_fs\(.*?^\}\n", C, re.M | re.S)[0], ""), flags=re.M), 0, 1),
    ("body: one fast flag removed in scene_ray", in_fn(C, "scene_ray", lambda b: b.replace("fmul fast", "fmul", 1)), 0, 0),
    ("target triple ios17 -> ios18", C.replace("apple-ios17.0.0", "apple-ios18.0.0"), 0, 0),
]
if opt: CASES.append(("module option fast math enable -> disable", once(C, opt[0], '"air.compile.fast_math_disable"'), 0, 0))
print(f"baseline F: {len(f.fn)} functions, facade_fs reaches {len(f.closure('facade_fs'))}")
want("F has 208 functions and 60 reachable bodies", len(f.fn) == 208 and len(f.closure("facade_fs")) == 60)
for i, (name, t, lib_ok, chain_ok) in enumerate(CASES):
    p = J / "tmp" / f"case{i}.ll"; p.write_text(t)
    old_lib = not quiet(O.everything, str(R / "F.ll"), str(p))
    d, o = quiet(O.same, str(R / "F.ll"), "facade_fs", str(p), "hlp_facade_fs", MAP); old_chain = not d and not o
    b = N.Module(text=t); L = N.lib(f, b, ADD); K = N.chain(f, "facade_fs", b, "hlp_facade_fs", MAP)
    new = (N.clean(L), N.clean(K))
    good = (lib_ok is None or new[0] == bool(lib_ok)) and new[1] == bool(chain_ok)
    missed = (old_lib and lib_ok == 0) + (old_chain and chain_ok == 0)
    row = dict(case=name, old_lib="same" if old_lib else "differs", old_chain="same" if old_chain else "differs", new_lib="same" if new[0] else "differs",
               new_chain="same" if new[1] else "differs", new_lib_changed=len(L["changed"]), new_chain_changed=len(K["changed"]), raw_text_differs=L["raw_text_differs"],
               detail={k: (v if len(v) < 9 else len(v)) for k, v in {**{"lib " + k: v for k, v in L.items()}, **{"chain " + k: v for k, v in K.items()}}.items() if isinstance(v, list) and v and "functions" not in k and k != "lib added"})
    table.append(row)
    want(f"{name}: old {row['old_lib']}/{row['old_chain']}, new {row['new_lib']}/{row['new_chain']}, raw text {row['raw_text_differs']}, changed {len(L['changed'])}/{len(K['changed'])}"
         + (f"  <- old tool missed {missed}" if missed else ""), good)
for name, t in (("missing attribute group", re.sub(rf"^attributes #{call_g} = .*\n", "", C, flags=re.M)), ("missing metadata node", re.sub(rf"^!{tex} = .*\n", "", C, flags=re.M)),
                ("same function defined twice", C + "\n" + raw(C, other_fn) + "\n"), ("entry record without a definition", C.replace(raw(C, other_fn), ""))):
    try: b = N.Module(text=t); N.lib(f, b, ADD); N.chain(f, "facade_fs", b, "hlp_facade_fs", MAP); want("rejects " + name, 0)
    except (KeyError, ValueError): want("rejects " + name, 1)
(J / "demo.json").write_text(json.dumps(table, indent=1, ensure_ascii=False)); print("ALL PASS" if ok else "FAILED"); sys.exit(not ok)
