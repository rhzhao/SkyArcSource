#!/usr/bin/env python3
"""A r3: does the private chain of an A library carry the light period of the locked F?
OFFLINE TEXT CHECK. It says nothing about what a host loads or what the GPU draws.

  python3 -B period_check.py            all r1/r2 libraries, slot tables, then the negative controls

Independent of r2/gen.py: only the two locked F files, the library, and the tables below are read.
A library passes when
 1 everything outside [private functions + facade_fs] is F of that period, byte for byte, and
   facade_fs is F's except that it calls the private landscape;
 2 the inserted region is nothing but known private functions, each once, all reached from facade_fs;
 3 undoing the reviewed EDITS, each private function is an ordered subset of the lines of its F
   original OF THAT PERIOD. A frozen or live value is a line F does not have;
 4 every time input of the F original is kept with all its uses, unless F's own enclosing condition
   is false for every material of the class at part 3.5.
Daylight is therefore judged against the locked daylight F, never against the dusk library.
Not covered: removal of a call that uses the period inside an F function. See fix/semantics.py.
"""
import hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; A = HERE.parent
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F")
LOCK = {"daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
        "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"}
LIVE = {"g.sun.w": "0.24f", "g.climate.x": "0.0f", "g.atmosphere.x": "0.0f"}
ENTRY = "fragment facade_fsOutput facade_fs(\n"
SHORT = {"road": "district_road", "paving": "district_paving", "wall": "wall_finish",
         "kovik": "kovik_surface", "forward": "f1_forward", "landscape": "f1_landscape"}
WIDE = (0, 24, 25, 26, 32, 33, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 50, 57, 59, 60, 61, 62, 63, 65, 66, 67)
KEYS = {"H": (0, 32, 33, 37, 40, 43, 48), "O": (0, 32, 33, 37, 48, 60), "G": (0, 32, 33, 37, 46, 48),
        "W": WIDE, "P": range(128), "NULL": range(128)}
# Reviewed by hand: private line -> the F line it replaces. None touches a time input.
EDITS = {
 "wall_finish": {
  "if (k_2 == 43.0) {": "if ((k_2 == 43.0) || (k_2 == 44.0)) {",
  "metal::float2 wood = q_18;": "metal::float2 wood = (k_2 == 44.0) ? q_18.yx : q_18;",
  "float spacing_1 = 0.169;": "float spacing_1 = (k_2 == 44.0) ? 0.208 : 0.169;",
  "float stagger = (k_2 == 40.0) ? ((0.5 * metal::fract(metal::floor(y_5) * 0.5)) * 2.0) : 0.0;":
  "float stagger = ((k_2 == 38.0) || (k_2 == 40.0)) ? ((0.5 * metal::fract(metal::floor(y_5) * 0.5)) * 2.0) : 0.0;"},
 "f1_forward": {
  "if (s_22.paint.w == 33.0) {": "if (((s_22.paint.w == 33.0) || (s_22.paint.w == 34.0)) || (s_22.paint.w == 35.0)) {",
  "metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, 3.5, _e2466, g, height_tex);":
  "metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);",
  "metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, 3.5, _e2394, g, height_tex);":
  "metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);",
  "metal::float3 _e2389 = wall_finish(s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);":
  "metal::float3 _e2389 = wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);",
  "if ((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) {": "if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {",
  "if ((material_1 == 32.0) || (material_1 == 37.0)) {": "if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)) {",
  "if (material_1 == 60.0) {": "if ((material_1 >= 54.0) && (material_1 <= 60.0)) {",
  "if (s_22.paint.w == 48.0) {": "@CUT", "if ((s_22.paint.w == 46.0) || (s_22.paint.w == 48.0)) {": "@CUT", "if (s_22.paint.w == 47.0) {": "@47"},
 "f1_landscape": {
  "metal::float3 p_72 = s_22.local + (_e5.xyz + _e9.xyz);": "metal::float3 p_72 = (s_22.part == 3.5) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;",
  "metal::float3 _e22 = district_normal(s_22.n, s_22.local, true, g);": "metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);",
  "vis_3 = _e128 * _e131;": "vis_3 = (landing_1 ? 1.0 : _e128) * _e131;",
  "bool _e199 = architectural_surface(3.5);": "bool _e199 = architectural_surface(s_22.part);",
  "metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, 3.5, s_22.paint.xyz, 1.0, 1.0, g, height_tex);":
  "metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);",
  "metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * s_22.occlusion.y));": "metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * (base_5 ? 0.0 : s_22.occlusion.y)));",
  "if (((s_22.paint.w >= 53.9) && (s_22.paint.w < 60.1)) && (metal::dot(_e44, s_22.local) > 0.0)) {":
  "if ((((s_22.part == 3.5) && (s_22.paint.w >= 53.9)) && (s_22.paint.w < 60.1)) && (metal::dot(_e44, s_22.local) > 0.0)) {"}}
CUT = "if ((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0)) {"
for t in EDITS.values():
    for k, v in t.items(): t[k] = {"@CUT": CUT, "@47": "if ((s_22.paint.w == 47.0) || (s_22.paint.w == 53.0)) {"}.get(v, v)


class Refused(Exception): pass
def need(ok, why):
    if not ok: raise Refused(why)
def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
def word(n): return rf"(?<![\w.]){re.escape(n)}(?!\w)"
def lines(t): return [s for s in (l.strip() for l in t.splitlines()) if s and not s.startswith("//")]
def dusk_of(t):
    for a, b in LIVE.items(): t = t.replace(a, b)
    return t


HEAD = re.compile(r"(?m)^(?![#/ \t{}(),;]|struct |typedef |using )[^\n;=(]*?(\w+)\(")
def functions(t):
    """name -> text, for every column-0 definition. Overloads are joined."""
    out, at = {}, 0
    while m := HEAD.search(t, at):
        e = t.find("\n}\n", m.start()); need(e > 0, f"unclosed function {m[1]}"); at = e + 3
        out[m[1]] = out.get(m[1], "") + t[m.start():at]
    return out


def reach(fns, start):
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n); todo += [c for c in set(re.findall(r"(?<![\w.:])(\w+)\(", fns[n])) if c in fns]
    return seen


ATOM = re.compile(r"\((s_22\.paint\.w|material_1|k_6|s_22\.part) (==|>=|<=|<|>) (\d+\.\d+)\)")
def impossible(head, keys):
    """True only if the F condition is false for every key, also slightly drifted, at part 3.5.
    Unknown comparisons count as true. Anything not understood counts as possible."""
    m = re.fullmatch(r"if (\(.*\)) \{", head)
    if not m or "!" in head: return False
    for k in keys:
        for d in (-1e-3, 0.0, 1e-3):
            t = ATOM.sub(lambda a: str(eval(f"{3.5 if a[1] == 's_22.part' else k + d} {a[2]} {a[3]}")), m[1])
            t = re.sub(r"\((?:[^()&|]|\([^()&|]*\))* (?:==|>=|<=|<|>) [^()&|]*\)", "True", t).replace("&&", "and").replace("||", "or")
            if not re.fullmatch(r"(?:True|False|and|or|[() ])+", t) or eval(t): return False
    return True


def enclosing(body, line):
    """The positive if-headers of F around a line. else-branches are skipped, i.e. taken as possible."""
    st = []
    for s in body:
        if s == line: return [x for x in st if x.startswith("if ")]
        if s.startswith("}"): st and st.pop()
        if s.endswith("{"): st.append(s)
    raise Refused(f"F has no line {line}")


def locked():
    t = {p: (F / f"{p}.metal").read_bytes() for p in LOCK}
    for p in LOCK: need(sha(t[p]) == LOCK[p], f"{p}: not the locked F")
    t = {p: b.decode() for p, b in t.items()}
    need(dusk_of(t["daylight"]) == t["clear_dusk"], "dusk F is not daylight F with three values frozen")
    need(not any(re.search(word(v), t["daylight"]) for v in LIVE.values()), "daylight F already has a frozen literal")
    return t


def check(text, period, cls, base):
    f = base[period]; fi = f.index(ENTRY); ff = functions(f); entry = ff["facade_fs"]
    need(text.count(ENTRY) == 1, "facade_fs is not unique")
    need(text[:fi] == f[:fi], f"text before the private chain is not the locked {period} F")
    ti = text.index(ENTRY); te = text.index("\n}\n", ti) + 3
    need(text[te:] == f[fi + len(entry):], f"text after facade_fs is not the locked {period} F")
    region = text[fi:ti]; mine = functions(region)
    left = region
    for b in mine.values(): left = left.replace(b, "", 1)
    need(not lines(left), f"extra text in the private region: {lines(left)[:1]}")
    pre = {re.fullmatch(r"([qz]\w+?_)(\w+)", n) for n in mine}; need(mine and None not in pre, f"unknown private function in {sorted(mine)}")
    need(len({m[1] for m in pre}) == 1 and {m[2] for m in pre} <= set(SHORT), f"unknown private function in {sorted(mine)}")
    pre = pre.pop()[1]
    def undo(t):
        for s, n in SHORT.items(): t = re.sub(word(pre + s) + r"(?=\()", n, t)
        return t
    ent = text[ti:te]; need(pre + "landscape(" in ent, "facade_fs does not call the private chain")
    need(undo(ent) == entry, "facade_fs differs from F")
    stat = {}
    for n, b in mine.items():
        o = SHORT[n[len(pre):]]; src = lines(ff[o]); got = lines(undo(b)); at = 0; table = EDITS.get(o, {})
        need(region.count(b) == 1, f"{n} is defined twice")
        for l in got:                                                   # rule 3
            want = l if l in src else table.get(l)
            need(want is not None, f"{n}: line not in locked {period} {o}: {l[:120]}")
            need(want in src[at:], f"{n}: out of F order: {l[:120]}"); at = src.index(want, at) + 1
        dayf = lines(functions(base["daylight"])[o]); kept = cut = 0    # rule 4, sites named by daylight F
        for l in dayf:
            m = re.fullmatch(r"float (\w+) = (g\.sun\.w|g\.climate\.x|g\.atmosphere\.x);", l)
            if not m: need(not any(k in l for k in LIVE), f"F reads a time input in an unknown form: {l}"); continue
            site = l if period == "daylight" else dusk_of(l); uses = lambda t: sorted(x for x in t if re.search(word(m[1]), x))
            if site in got: need(uses(got) == uses(src), f"{n}: {m[1]} ({m[2]}) is kept but not used as in F"); kept += 1
            else:
                need(not uses(got), f"{n}: {m[1]} ({m[2]}) is used without its F definition")
                need(any(impossible(h, KEYS[cls]) for h in enclosing(dayf, l)), f"{n}: {m[1]} ({m[2]}) removed from a branch that class {cls} can reach"); cut += 1
        stat[n] = dict(kept=kept, removed=cut)
    fns = functions(text); live = reach(fns, "facade_fs"); body = "".join(fns[n] for n in live)
    stray = [SHORT[n[len(pre):]] for n in mine if re.search(word(SHORT[n[len(pre):]]) + r"\(", region + ent)]
    need(not stray, f"the chain calls the F original: {stray}")          # shared F functions may call them
    need(set(mine) <= live, f"private function never called: {sorted(set(mine) - live)}")
    count = {k: len(re.findall(word(k if period == "daylight" else v), body)) for k, v in LIVE.items()}
    other = [v for k, v in LIVE.items()] if period == "daylight" else list(LIVE)
    need(not any(re.search(word(x), body) for x in other), "reached code holds a value of the other period")
    return dict(private=stat, reached_functions=len(live), reached_period_text=count)


def libraries():
    for p in LOCK:
        yield "W", p, A / f"r1/{p}.metal"
        for c in "HOGP": yield c, p, A / f"r2/{c}/{p}.metal"
        for c in "HOG": yield "NULL", p, A / f"r2/{c}/controls/{p}-NULL.metal"


def slots(done):
    n = 0
    for p in LOCK:
        for t in ("hog", "h", "o", "g", "hog-p", "p", "hog-w", "w", "hog-null"):
            for l in (A / f"r2/slots/{p}-{t}.tsv").read_text().splitlines():
                _, _, _, h, e, path = l.split("\t")
                need(done.get(path) == (p, h) and e == "facade_fs", f"{p}-{t}.tsv points to an unchecked library {path}"); n += 1
    return n


def one(t, a, b):
    assert t.count(a) == 1, (t.count(a), a); return t.replace(a, b)


def negatives(base):
    """(name, class, period, text, words the refusal must contain)."""
    text = {(c, p): f.read_text() for c, p, f in libraries() if c != "NULL"}
    def inside(t, a, b):                                                # edit the private chain only
        i, j = t.index(next(re.finditer(r"q\w_(?:road|paving|wall|kovik|forward|landscape)\(", t))[0]), t.index(ENTRY)
        return t[:i] + one(t[i:j], a, b) + t[j:]
    L, D = "float _e2486 = g.sun.w;", "float _e2486 = 0.24f;"
    line, outside = "line not in locked", "is not the locked"
    for c in "HOGPW":
        day, dusk = text[c, "daylight"], text[c, "clear_dusk"]; low = c.lower() if c != "W" else "a"
        frozen = inside(day, L, D); assert dusk_of(frozen) == dusk      # a day/dusk comparison cannot see this
        i, k = day.index(ENTRY), next(re.finditer(r"(?m)^// Arc07-Q2 A ", day)).start()
        chain = day[:k] + dusk_of(day[k:i]) + day[i:]; assert dusk_of(chain) == dusk
        at_use = "* rim_6) * _e2486)"
        yield "day-one-frozen", c, "daylight", frozen, line
        yield "dusk-one-live", c, "clear_dusk", inside(dusk, D, L), line
        yield "both-chains-frozen", c, "daylight", chain, line          # the dusk library is right, the pair agrees
        yield "both-files-frozen", c, "daylight", dusk, outside
        yield "both-files-live", c, "clear_dusk", day, outside
        yield "day-frozen-at-use", c, "daylight", inside(day, at_use, "* rim_6) * 0.24)"), line
        yield "day-frozen-plain-number", c, "daylight", inside(day, L, "float _e2486 = 0.24;"), line
        yield "day-second-assignment", c, "daylight", inside(day, L, L + " _e2486 = 0.24;"), line
        yield "day-use-dropped", c, "daylight", inside(day, "\n" + next(l for l in day[k:i].splitlines() if at_use in l), ""), "kept but not used"
        yield "day-definition-dropped", c, "daylight", inside(day, L, ""), "used without its F definition"
        yield "day-extra-function", c, "daylight", one(day, ENTRY, f"inline float q{low}_day(\n) {{\n    return 0.24f;\n}}\n" + ENTRY), "unknown private function"
        yield "day-climate-frozen-in-shared-F", c, "daylight", one(day, "float _e184 = g.climate.x;", "float _e184 = 0.0f;"), outside
        yield "day-air-frozen-in-shared-F", c, "daylight", one(day, "float _e47 = g.atmosphere.x;", "float _e47 = 0.0f;"), outside
        yield "day-macro", c, "daylight", one(day, ENTRY, "#define _e2486 0.24\n" + ENTRY), "extra text"
        yield "day-chain-not-called", c, "daylight", day[:i] + one(day[i:], f"q{low}_landscape(", "f1_landscape("), "does not call the private chain"
        yield "day-chain-leaves-early", c, "daylight", inside(day, f" q{low}_forward(s_22", " f1_forward(s_22"), "calls the F original"
    yield "class-H-text-as-W", "W", "daylight", text["H", "daylight"], "branch that class W can reach"


def main():
    base = locked(); done, rows, fail = {}, [], 0
    out, neg = HERE / "out", HERE / "tmp/neg"; out.mkdir(exist_ok=True); neg.mkdir(parents=True, exist_ok=True)
    for c, p, f in libraries():
        t = f.read_text(); r = dict(cls=c, period=p, path=str(f), sha256=sha(t), base_sha256=LOCK[p])
        try: r.update(ok=True, evidence=check(t, p, c, base)); done[str(f)] = (p, r["sha256"])
        except Refused as e: r.update(ok=False, reason=str(e)); fail += 1
        rows.append(r); s = r.get("evidence")
        print("PASS" if s else "FAIL", c, p, *( [ {k: (v["kept"], v["removed"]) for k, v in s["private"].items()}, s["reached_functions"], s["reached_period_text"]] if s else [r["reason"]]))
    try: links = slots(done); print("PASS slot rows", links)
    except Refused as e: links = 0; fail += 1; print("FAIL", e)
    bad = []
    for n, c, p, t, want in negatives(base):
        try: check(t, p, c, base); why = None; fail += 1
        except Refused as e:
            why = str(e)
            if want not in why: fail += 1; print("WRONG REASON", c, n, "|", why)
        bad.append(dict(name=n, cls=c, period=p, refused=why is not None, reason=why))
        if c == "H" or n.startswith("class") or why is None: print("refused" if why else "MISSED", c, n, "|", why)
        if c == "H" and n in ("day-one-frozen", "dusk-one-live", "both-files-frozen"): (neg / f"{p}-H-{n}.metal").write_text(t)
    (out / "period.json").write_text(json.dumps(dict(kind="offline text check, not a host or GPU result", checker=sha(Path(__file__).read_bytes()),
        libraries=rows, slot_rows=links, negatives=bad, ok=not fail), indent=1) + "\n")
    print(f"{len(rows)} libraries, {len(bad)} negatives, failures {fail}"); return bool(fail)


if __name__ == "__main__": sys.exit(main())
