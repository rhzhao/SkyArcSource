#!/usr/bin/env python3
"""A r2: main-facade libraries by uploaded material set. Text generation only.

  python3 -B gen.py          rebuild every .metal, diff, slot table and checksum

H = old town (wall 40/43), O = ordinary (Kovik 60), G = glass mix (paving 46).
Each library is frozen F plus one private chain in front of facade_fs:
  facade_fs -> q?_landscape -> q?_forward -> q?_paving [-> q?_wall | q?_kovik]
All F functions stay byte for byte, there is no function constant, and tests
that F makes on the raw interpolated key stay raw.

Source-level claim: if rint(paint.w) is in the class set, the private chain takes
the branches of F and evaluates the same expressions. Fast-math may still
regroup them; only the GPU image comparison answers that.
"""
import difflib, hashlib, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
R1 = HERE.parent / "r1"
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F")
SHA = {"daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
       "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"}
WIDE_SHA = {"daylight": "ec968893", "clear_dusk": "cc775f40"}      # r1 CUT, unchanged
KEEP = (0, 24, 25, 26, 32, 33, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 50, 57, 59, 60, 61, 62, 63, 65, 66, 67)
KEYS = {"H": (0, 32, 33, 37, 40, 43, 48), "O": (0, 32, 33, 37, 48, 60), "G": (0, 32, 33, 37, 46, 48)}
ANY = {"H": 40, "O": 60, "G": 46}
CHAIN = (("district_road", "metal::float3 district_road(\n", "road"),
         ("district_paving", "metal::float3 district_paving(\n", "paving"),
         ("wall_finish", "metal::float3 wall_finish(\n", "wall"),
         ("kovik_surface", "metal::float3 kovik_surface(\n", "kovik"),
         ("f1_forward", "inline F1Surface f1_forward(\n", "forward"),
         ("f1_landscape", "inline metal::float4 f1_landscape(\n", "landscape"))
ENTRY = "fragment facade_fsOutput facade_fs(\n"
CALL = "    metal::float4 _e5 = f1_landscape("
RET = "    return facade_fsOutput { _e5 };\n"


def one(t, a, b=""):
    if t.count(a) != 1: raise ValueError(f"anchor x{t.count(a)}: {a.strip()[:90]}")
    return t.replace(a, b)


def block(t, head):
    if t.count(head) != 1: raise ValueError(head)
    i = t.index(head); return t[i:t.index("\n}\n", i) + 3]


def cut(t, a, b, new=""):
    """Replace from the unique text a up to, not including, the next b."""
    if t.count(a) != 1: raise ValueError(f"cut x{t.count(a)}: {a.strip()[:90]}")
    i = t.index(a); return t[:i] + new + t[t.index(b, i + len(a)):]


def dedent(s, n): return "".join(l[n:] for l in s.splitlines(True))


# ---------- the cuts ----------
def fold(t):
    """f1_landscape for part == 3.5 only (facade_fs assigns that literal). No
    material assumption, so this part is legal for every key."""
    t = cut(t, "    float jet_1 = 1.0;\n", "    metal::float3 c_23 = {};\n")
    t = cut(t, "    float foam_1 = {};\n", "    metal::float4 _e5 = g.eye;\n")
    t = one(t, "(s_22.part == 3.5) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;", "s_22.local + (_e5.xyz + _e9.xyz);")
    t = one(t, "district_normal(s_22.n, s_22.local, s_22.part == 3.5, g)", "district_normal(s_22.n, s_22.local, true, g)")
    t = one(t, "((s_22.part == 3.5) && (s_22.paint.w >= 53.9))", "(s_22.paint.w >= 53.9)")
    # base_5 false; at_night() is a literal false in both libraries; no runway or hills for 3.5
    t = cut(t, "    bool base_5 = s_22.part < 0.5;\n", "    bool _e90 = no_direct_sun(g);\n")
    t = cut(t, "    float _e99 = n_27.y;\n", "    if (!(_e90)) {\n")
    t = cut(t, "        if (landing_1) {\n", "        float _e131 = crown_sun(")
    t = one(t, "vis_3 = (landing_1 ? 1.0 : _e128) * _e131;", "vis_3 = _e128 * _e131;")
    t = cut(t, "        if ((((((base_5 || (s_22.part == 1.0))", "        float _e163 = g.optics.x;\n")
    t = cut(t, "        if (((s_22.part == 7.0) || (s_22.part == 86.0)) || (s_22.part == 89.0)) {\n", "        bool _e199 = ")
    t = one(t, "architectural_surface(s_22.part)", "architectural_surface(3.5)")
    a = "                                    const F1Surface valueF1 = "
    i = t.index(a); call = dedent(t[i:t.index("                                } else {\n", i)], 32)
    t = cut(t, "    if (s_22.part == 7.0) {\n", "    if (landing_1) {\n        float _e3030 = ", call)
    t = cut(t, "    if (landing_1) {\n        float _e3030 = ", "    metal::float3 _e3031 = c_23;\n")
    t = one(t, "    float _e3038 = jet_1;\n    float _e3039 = contact_1;\n")
    t = one(t, "s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex)", "3.5, s_22.paint.xyz, 1.0, 1.0, g, height_tex)")
    return one(t, "(0.18 * (base_5 ? 0.0 : s_22.occlusion.y))", "(0.18 * s_22.occlusion.y)")


def paving(t, cls):                                  # default else: key 0 and a drifted 33
    t = one(t, "    metal::float2 uv_3 = {};\n")
    t = one(t, "    metal::float2 w = metal::float2(0.355, 0.313);\n    metal::float3 glass = {};\n")
    t = cut(t, "    if (k_6 == 50.0) {\n", "    if (k_6 == 48.0) {\n")
    if cls != "G": t = cut(t, "    if (k_6 == 46.0) {\n", "    if ((k_6 >= 24.0) && (k_6 <= 28.0)) {\n")
    t = cut(t, "    if ((k_6 >= 24.0) && (k_6 <= 28.0)) {\n", "    float near_2 = ")
    i = t.index("    float near_2 = "); j = t.index("                                float _e1137 = ", i)
    tail = dedent(t[j:t.index("                            }\n", j)], 28)
    return t[:i] + tail + t[t.index("    metal::float3 _e1156 = c_19;\n"):]


def wall(t):                                         # H: 40, 43 and the default brick (a drifted 40/43)
    t = one(t, "if ((k_2 == 43.0) || (k_2 == 44.0)) {", "if (k_2 == 43.0) {")
    t = one(t, "(k_2 == 44.0) ? q_18.yx : q_18;", "q_18;")
    t = one(t, "(k_2 == 44.0) ? 0.208 : 0.169;", "0.169;")
    t = cut(t, "    if (k_2 == 45.0) {\n", "    if (k_2 == 40.0) {\n")
    t = cut(t, "    if (k_2 == 41.0) {\n", "    float _e215 = ")
    return one(t, "((k_2 == 38.0) || (k_2 == 40.0))", "(k_2 == 40.0)")


def kovik(t):                                        # O: only the 60 body
    i = t.index("    if (k_5 == 60.0) {\n"); j = t.index("    }\n", i)
    return t[:i] + dedent(t[i:j].split("\n", 1)[1], 4) + "}\n"


def forward(t, cls):
    t = cut(t, "    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {\n", "    float material_1 = ")
    t = one(t, "(((s_22.paint.w == 33.0) || (s_22.paint.w == 34.0)) || (s_22.paint.w == 35.0))", "(s_22.paint.w == 33.0)")
    t = one(t, "            bool metal_ = s_22.paint.w == 33.0;\n")
    i = t.index("            if (metal_) {\n"); e = t.index("            } else {\n                if (s_22.paint.w == 35.0) {\n", i)
    t = t[:i] + dedent(t[i:e].split("\n", 1)[1], 4) + t[t.index("            metal::float3 _e2521 = finish;\n"):]
    a, b, c = ("        if (((s_22.paint.w >= 38.0)", "        if ((material_1 >= 54.0)", "        if (((material_1 == 32.0)")
    if cls == "H":
        t = one(t, "if (((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) || (material_1 == 64.0)) {", "if ((s_22.paint.w >= 38.0) && (s_22.paint.w <= 45.0)) {")
        t = one(t, "(material_1 == 64.0) ? 39.0 : s_22.paint.w", "s_22.paint.w")
    else: t = cut(t, a, b)
    if cls == "O": t = one(t, "((material_1 >= 54.0) && (material_1 <= 60.0))", "(material_1 == 60.0)")
    else: t = cut(t, b, c)
    t = one(t, "(((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0))", "((material_1 == 32.0) || (material_1 == 37.0))")
    old = "((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0))"
    t = one(t, old, "((s_22.paint.w == 46.0) || (s_22.paint.w == 48.0))" if cls == "G" else "(s_22.paint.w == 48.0)")
    return cut(t, "    float _e2559 = n_27.y;\n", "    return F1Surface { metal::float4(c_23, 0.0), false };\n")


def landscape(t, cls):
    t = fold(t)
    if cls == "O": return t                          # raw flip test stays: 60.1 .. 60.5 is not flipped in F
    return cut(t, "    metal::float3 _e44 = n_27;\n", "    metal::float3 _e54 = metal::fwidth(")


def parts(cls):                                      # which private functions a library carries
    if cls == "NULL": return tuple(n for n, _, _ in CHAIN)
    if cls == "P": return "f1_forward", "f1_landscape"
    return {"H": ("district_paving", "wall_finish"), "O": ("district_paving", "kovik_surface"), "G": ("district_paving",)}[cls] + ("f1_forward", "f1_landscape")


def chain(src, cls, pre):
    """Private functions in definition order. cls NULL = verbatim F, renamed."""
    have, out = parts(cls), []
    for name, head, short in CHAIN:
        if name not in have: continue
        b = block(src, head)
        if cls in KEYS:
            if name == "district_paving": b = paving(b, cls)
            if name == "wall_finish": b = wall(b)
            if name == "kovik_surface": b = kovik(b)
            if name == "f1_forward": b = forward(b, cls)
            if name == "f1_landscape": b = landscape(b, cls)
        elif cls == "P" and name == "f1_landscape": b = fold(b)
        if name == "f1_forward" and cls != "NULL": b = b.replace("s_22.part", "3.5")
        for n, _, s in CHAIN:
            if n in have: b = re.sub(rf"(?<!\w){n}\(", pre + s + "(", b)
        out.append(b)
    return "\n".join(out) + "\n"


# ---------- libraries and diagnostics ----------
def put(src, body, call, tail="", ret=None, note=""):
    ent = one(block(src, ENTRY), CALL, call)
    if ret: ent = one(ent, RET, tail + ret)
    i = src.index(ENTRY)
    return src[:i] + f"// Arc07-Q2 A r2 {note}\n" + body + ent + src[i + len(block(src, ENTRY)):]


def library(src, cls, null=False):
    pre = f"z{cls.lower()}_" if null else f"q{cls.lower()}_"
    return put(src, chain(src, "NULL" if null else cls, pre), CALL.replace("f1_", pre), note=f"{cls}{' NULL' if null else ''}")


MAGENTA, YELLOW, CYAN, GREEN = ("metal::float4(1.0, 0.0, 1.0, 1.0)", "metal::float4(1.0, 1.0, 0.0, 1.0)",
                                "metal::float4(0.0, 1.0, 1.0, 1.0)", "metal::float4(0.0, 1.0, 0.0, 1.0)")


def probe(lib, keys, kind, pos):
    """Diagnostics on a finished library. All tests that must survive fast-math
    use the bit pattern of the interpolated key.
    KEY   magenta: rint outside the set, NaN or Inf; yellow: 2^-6 or more from an
          integer, i.e. a triangle with mixed corners or gross error.
    DRIFT cyan: a raw test of F is missed by drift; green: any other drift.
    pos   same shader with the input falsified, so every code has to appear."""
    keep = " || ".join(f"(qd_key == {k}.0)" for k in keys if not (pos and kind == "KEY" and k == 33))
    raw = "varyings_50.paint.w"
    t = f"    float qd_raw = {raw};\n"
    if pos and kind == "KEY": t += "    if (metal::rint(qd_raw) == 37.0) { qd_raw = qd_raw + 0.25; }\n"
    if pos and kind == "DRIFT":
        t += "    if ((metal::rint(qd_raw) == 33.0) || (metal::rint(qd_raw) == 37.0)) { qd_raw = as_type<float>(as_type<uint>(metal::rint(qd_raw)) + 1u); }\n"
    t += "    uint qd_bits = as_type<uint>(qd_raw);\n    float qd_key = metal::rint(qd_raw);\n    metal::float4 qd_out = _e5;\n"
    if kind == "KEY":
        t += f"    bool qd_ok = ((qd_bits & 0x7f800000u) != 0x7f800000u) && ({keep});\n"
        t += f"    if (!(qd_ok)) {{\n        qd_out = {MAGENTA};\n    }} else {{\n        if (metal::abs(qd_raw - qd_key) >= 0.015625) {{ qd_out = {YELLOW}; }}\n    }}\n"
    else:
        r = [k for k in keys if k in (24, 25, 26, 33, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48)]
        hot = " || ".join(f"(qd_key == {k}.0)" for k in r)
        t += f"    if (qd_bits != as_type<uint>(qd_key)) {{\n        qd_out = ({hot}) ? {CYAN} : {GREEN};\n    }}\n"
    return one(lib, RET, t + "    return facade_fsOutput { qd_out };\n")


def equiv(src, cls, neg):
    """F and the cut in one fragment. Equal bits: F colour. At most 1/255 apart:
    green. More, or NaN: magenta. The two paths are optimised together here, so a
    pass shows the branch logic, not the colour of the separate library."""
    pre = f"q{cls.lower()}_"; body = chain(src, cls, pre)
    if neg:
        body = one(body, "((0.79 + (0.24 * _e126))", "((0.59 + (0.24 * _e126))")
        body = one(body, "((0.85 + (0.16 * _e1141))", "((0.65 + (0.16 * _e1141))")
    args = block(src, ENTRY); args = args[args.index(CALL) + len(CALL):]; args = args[:args.index("\n") + 1]
    tail = (f"    metal::float4 qe_cut = {pre}landscape({args}"
            "    metal::float4 qe_out = _e5;\n"
            "    if (metal::any(as_type<metal::uint4>(_e5) != as_type<metal::uint4>(qe_cut))) {\n"
            "        metal::float4 qe_gap = metal::abs(_e5 - qe_cut);\n"
            "        float qe_top = metal::max(metal::max(qe_gap.x, qe_gap.y), metal::max(qe_gap.z, qe_gap.w));\n"
            f"        qe_out = (qe_top <= 0.00392157) ? {GREEN} : {MAGENTA};\n    }}\n")
    return put(src, body, CALL, tail, "    return facade_fsOutput { qe_out };\n", f"{cls} EQUIV{' NEG' if neg else ''}")


# Deliberate faults for semantics.py. Each must be noticed on the class set.
MUTANTS = {"asphalt": ("HOG", "((0.79 + (0.24 * _e126))", "((0.78 + (0.24 * _e126))"),
           "default_paving": ("HOG", "((0.85 + (0.16 * _e1141))", "((0.84 + (0.16 * _e1141))"),
           "round_33": ("HOG", "if (s_22.paint.w == 33.0) {", "if (material_1 == 33.0) {"),
           "eclipse": ("HOG", "architectural_surface(3.5)", "architectural_surface(2.0)"),
           "occlusion": ("HOG", "(1.0 - (0.18 * s_22.occlusion.y));\n    metal::float3 _e3051", "(1.0 - (0.17 * s_22.occlusion.y));\n    metal::float3 _e3051"),
           "round_43": ("H", "if (k_2 == 43.0) {", "if (metal::rint(k_2) == 43.0) {"),
           "round_40": ("H", "(k_2 == 40.0) ? 0.44", "(metal::rint(k_2) == 40.0) ? 0.44"),
           "flip_edge": ("O", "(s_22.paint.w < 60.1)", "(s_22.paint.w < 60.6)"),
           "round_46": ("G", "((s_22.paint.w == 46.0) || ", "((material_1 == 46.0) || "),
           "drop_46": ("G", "    if (k_6 == 46.0) {\n", "    if (k_6 == 146.0) {\n")}


def mutants(src, cls):
    body = chain(src, cls, f"q{cls.lower()}_")
    return {n: one(body, a, b) for n, (who, a, b) in MUTANTS.items() if cls in who}


# ---------- static checks, text only ----------
def names(t): return set(re.findall(r"(?<![\w.])([A-Za-z_]\w*)", re.sub(r"//.*", "", t)))
LOCAL = r"(?:metal::(?:float|uint|int)[234]|float|bool|uint|F1Surface|Surface) ([A-Za-z_]\w*)\s*(?:=|;|,|\n|\))"


def check(src, text, cls, null=False):
    i = src.index(ENTRY); n = len(block(src, ENTRY))
    assert text[:i] == src[:i] and text.endswith(src[i + n:]), "F text outside the insertion changed"
    new = text[i:len(text) - len(src[i + n:])]
    for a, b in ("{}", "()", "[]"): assert new.count(a) == new.count(b), a
    assert "function_constant" not in text and text.count(ENTRY) == 1
    assert all((k in text) == (k in src) for k in ("g.sun.w", "g.climate.x", "g.atmosphere.x"))      # run.py check()
    pre = f"z{cls.lower()}_" if null else f"q{cls.lower()}_"
    code, stat = "", {}
    for name, head, short in CHAIN:
        if name not in parts("NULL" if null else cls): assert pre + short not in new; continue
        old = block(src, head); b = block(new, one(head, name, pre + short))
        extra = {x for x in names(b) - names(old) if not x.startswith(pre)}
        assert extra <= {"true"}, extra
        lost = set(re.findall(LOCAL, old)) - set(re.findall(LOCAL, b))        # declarations removed by the cut
        used = lost & names(b); assert not used, (name, used)
        for x in set(re.findall(r"(?<!\w)" + pre + r"\w+(?=\()", b)) - {pre + short}:
            assert new.index(f" {x}(\n") < new.index(b), x                      # defined before use
        code += b; stat[pre + short] = b.count("\n")
    if cls in KEYS and not null:
        assert "s_22.part" not in code and code.count("facade_glass(") == 1 and "water_radiance(" not in code
        live = {float(x) for x in re.findall(r"(?:paint\.w|material_1|k_6|k_2|k_5) (?:==|>=|<=|<) (\d+\.\d+)", code)}
        assert live == {"H": {32., 33., 37., 38., 45., 40., 43., 48.}, "O": {32., 33., 37., 48., 60., 53.9, 60.1}, "G": {32., 33., 37., 46., 48.}}[cls], live
    return stat


def load(lib):
    b = (F / f"{lib}.metal").read_bytes()
    if hashlib.sha256(b).hexdigest() != SHA[lib]: raise SystemExit(f"{lib}: not the frozen F")
    t = b.decode()
    for f in ("at_night", "no_direct_sun"): assert block(t, f"bool {f}(\n").endswith("{\n    return false;\n}\n")
    return t


def mask(ks): return sum(1 << k for k in ks)
def digest(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def main():
    sums, digests, stats = [], {}, {}
    def save(p, t):
        q = HERE / p; q.parent.mkdir(parents=True, exist_ok=True); q.write_text(t)
        digests[str(q)] = digest(t); sums.append(f"{digest(t)}  {p}")
    def delta(p, a, b, n): (HERE / p).write_text("".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), n, p[:-5])))
    for lib in SHA:
        s = load(lib)
        for c in "HOG":
            t = library(s, c); n = library(s, c, True)
            stats[f"{c}/{lib}"] = check(s, t, c); check(s, n, c, True)
            save(f"{c}/{lib}.metal", t); save(f"{c}/controls/{lib}-NULL.metal", n)
            delta(f"{c}/{lib}.diff", s, t, f"F/{lib}")
            delta(f"{c}/{lib}.cut-only.diff", chain(s, "NULL", f"q{c.lower()}_"), chain(s, c, f"q{c.lower()}_"), "verbatim F chain")
            for kind in ("KEY", "DRIFT"):
                for pos in (0, 1): save(f"{c}/controls/{lib}-{kind}{'-POS' if pos else ''}.metal", probe(t, KEYS[c], kind, pos))
            for neg in (0, 1): save(f"{c}/controls/{lib}-EQUIV{'-NEG' if neg else ''}.metal", equiv(s, c, neg))
            assert mutants(s, c)
        t = library(s, "P"); stats[f"P/{lib}"] = check(s, t, "P"); save(f"P/{lib}.metal", t); delta(f"P/{lib}.diff", s, t, f"F/{lib}")
        w = (R1 / f"{lib}.metal").read_text(); assert digest(w).startswith(WIDE_SHA[lib]); digests[str(R1 / f"{lib}.metal")] = digest(w)
        for kind in ("KEY", "DRIFT"):
            for pos in (0, 1): save(f"W/controls/{lib}-{kind}{'-POS' if pos else ''}.metal", probe(w, KEEP, kind, pos))
    # the two periods may differ only in the frozen light value
    for c in "HOGP":
        a, b = (chain(load(l), c, "q_") for l in SHA)
        assert a.replace("g.sun.w", "0.24f") == b, c
    # slot tables, exact mac_multi.rs format: name allow any sha256 entry path
    (HERE / "slots").mkdir(exist_ok=True); arms = {}
    def slots(tag, lib, rows):
        t = "".join(f"{n}\t{a:x}\t{y:x}\t{digests[str(p)]}\tfacade_fs\t{p}\n" for n, a, y, p in rows)
        p = HERE / f"slots/{lib}-{tag}.tsv"; p.write_text(t); sums.append(f"{digest(t)}  slots/{p.name}"); arms.setdefault(tag, {})[lib] = str(p)
    every = (1 << 128) - 1
    for lib in SHA:
        def three(at): return [(c.lower(), mask(KEYS[c]), 1 << ANY[c], at(c)) for c in "HOG"]
        slots("hog", lib, three(lambda c: HERE / c / f"{lib}.metal"))
        for c in "HOG": slots(c.lower(), lib, [r for r in three(lambda c: HERE / c / f"{lib}.metal") if r[0] == c.lower()])
        slots("hog-p", lib, three(lambda c: HERE / "P" / f"{lib}.metal"))
        slots("hog-w", lib, three(lambda c: R1 / f"{lib}.metal"))
        for k in ("NULL", "KEY", "KEY-POS", "DRIFT", "DRIFT-POS", "EQUIV", "EQUIV-NEG"):
            slots("hog-" + k.lower(), lib, three(lambda c: HERE / c / f"controls/{lib}-{k}.metal"))
        slots("w", lib, [("w", mask(KEEP), 0, R1 / f"{lib}.metal")])
        for k in ("KEY", "KEY-POS", "DRIFT", "DRIFT-POS"): slots("w-" + k.lower(), lib, [("w", mask(KEEP), 0, HERE / f"W/controls/{lib}-{k}.metal")])
        slots("p", lib, [("p", every, 0, HERE / f"P/{lib}.metal")])
    man = dict(entry="facade_fs", function_constant=None, vertex="facade_vs from frozen F", rule="mask != 0, mask subset of allow, mask & any != 0, every byte < 128, three corners of every indexed triangle equal; otherwise F",
               slots={c: dict(keys=KEYS[c], allow_hex=f"{mask(KEYS[c]):x}", any_key=ANY[c], any_hex=f"{1 << ANY[c]:x}") for c in "HOG"},
               wide=dict(keys=KEEP, allow_hex=f"{mask(KEEP):x}", any_hex="0", library=str(R1), replaces="variant.json no31"),
               part_fold=dict(allow_hex=f"{every:x}", any_hex="0"), private_lines=stats, arms=arms)
    (HERE / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    (HERE / "metal.sha256").write_text("\n".join(sums) + "\n")
    print(len(sums), "files"); print(json.dumps({k: sum(v.values()) for k, v in stats.items()})); print(json.dumps(man["slots"]))


if __name__ == "__main__": main()
