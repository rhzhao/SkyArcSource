"""O10 · minimal positive / negative controls for the Ss2audit A:cross mismatch.

Static generator only.  Builds diagnostic MSL libraries by re-applying chosen
hunks of the exact AA -> Ss2audit text diff on top of AA, so every variant
differs from AA by a known, named subset.  Nothing here is a candidate and no
variant may enter a default or timing comparison.

Hunk classes (asserted counts per library):
  def    the solar31() helper definition                        (1 insert)
  plumb  ssData/ssCount parameters and call-site arguments       (rest)
  gate   AA height early-out -> table-direction gated early-out  (1 replace)
  cert   p31 / cert31 evaluation                                 (1 insert)
  atom   relaxed atomic counters                                 (1 insert)

Variants (all keep AA's gate unless named):
  null      {}                           must equal AA byte for byte
  full      all hunks                    must equal Ss2audit byte for byte
  plumb     def+plumb                    ABI / inlining only, no reads, no writes
  eval      def+plumb+cert, plus a never-taken return on cert31==7 (keeps the
            table read live without side effects)
  atom1     def+plumb+p31 + one unconditional atomic (side effect, no table read)
  audit     def+plumb+cert+atom          Ss2audit with the AA gate
  *_dfirst  same, plus the derivative-first rewrite of facade_clip_fs and
            mirror_land_fs: the below-water discard moves after landscape(), so
            district_normal()/fwidth never see discarded quad lanes.
            Use AA_dfirst vs <variant>_dfirst as the matched pair.

usage: python3 -B controls.py <proof dir> <out dir>   (out must not exist)
Variants containing ssCount need SS07_AUDIT=1 at run time, otherwise
Scene::ss_code bypasses them to proof/AA and the arm silently becomes A.
"""
import difflib
import sys
from pathlib import Path

LIBS = ("clear_dusk", "daylight", "hardware", "night", "nocturnal")
SAME = ("apple", "post")


def hunks(aa, au):
    a, b = aa.splitlines(keepends=True), au.splitlines(keepends=True)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        new = "".join(b[j1:j2])
        if "inline int solar31(" in new:
            kind = "def"
        elif "match31" in new:
            kind = "gate"
        elif "atomic_fetch_add_explicit" in new:
            kind = "atom"
        elif "int cert31" in new:
            kind = "cert"
        else:
            kind = "plumb"
            assert tag in ("insert", "replace") and ("ssData" in new or "ssCount" in new), new[:200]
        out.append((kind, i1, i2, b[j1:j2]))
    kinds = [h[0] for h in out]
    for k in ("def", "gate", "cert", "atom"):
        assert kinds.count(k) == 1, (k, kinds.count(k))
    return a, out


def build(a, hs, keep):
    lines = list(a)
    for kind, i1, i2, new in sorted(hs, key=lambda h: -h[1]):
        if kind in keep:
            lines[i1:i2] = keep[kind](new) if callable(keep[kind]) else new
    return "".join(lines)


def one(s, old, new):
    assert s.count(old) == 1, (old[:80], s.count(old))
    return s.replace(old, new)


def eval_only(new):
    text = "".join(new)
    assert text.count("int cert31") == 1
    return [text + "    if (cert31 == 7) return 0.5f; // never taken: cert31 is in {-1,0,1,2}\n"]


def p31_only(new):
    p = [l for l in new if "metal::float3 p31" in l]
    assert len(p) == 1
    return p


def atom_first(new):
    keep = [l for l in new if l.lstrip().startswith(("uint j31", "device metal::atomic_uint* c31"))
            or l.strip() == "metal::atomic_fetch_add_explicit(c31,1u,metal::memory_order_relaxed);"]
    assert len(keep) == 3, keep
    return keep


def dfirst(src):
    """Move the non-uniform discard after landscape() in the two mirror clip entries."""
    if "[[derivative-first-o10]]" in src:
        raise ValueError("dfirst already applied")
    for name in ("facade_clip_fs", "mirror_land_fs"):
        head = f"fragment {name}Output {name}("
        start = src.index(head)
        assert src.count(head) == 1
        end = src.index("\n}\n", start) + 3
        body = src[start:end]
        lo = body.index("    if (")
        hi = body.index("        metal::discard_fragment();\n    }\n", lo)
        cond = body[lo + len("    if ("):body.index(") {\n", lo)]
        assert body.count("metal::discard_fragment();") == 1 and "\n" not in cond
        block = body[lo:hi + len("        metal::discard_fragment();\n    }\n")]
        body = one(body, block, f"    const bool kill31 = {cond}; // [[derivative-first-o10]]\n")
        ret = f"    return {name}Output {{ "
        body = one(body, ret, "    if (kill31) {\n        metal::discard_fragment();\n    }\n" + ret)
        src = src[:start] + body + src[end:]
    return src


VARIANTS = {
    "null": {},
    "full": None,
    "plumb": {"def": True, "plumb": True},
    "eval": {"def": True, "plumb": True, "cert": eval_only},
    "atom1": {"def": True, "plumb": True, "cert": p31_only, "atom": atom_first},
    "audit": {"def": True, "plumb": True, "cert": True, "atom": True},
}


def transform(aa: str, ss2audit: str, variant: str) -> str:
    a, hs = hunks(aa, ss2audit)
    dfirst_on = variant.endswith("_dfirst")
    base = variant[:-7] if dfirst_on else variant
    if base == "AA":
        out = aa
    elif VARIANTS[base] is None:
        out = build(a, hs, {k: True for k in ("def", "plumb", "gate", "cert", "atom")})
    else:
        out = build(a, hs, {k: (lambda n: n) if v is True else v for k, v in VARIANTS[base].items()})
    return dfirst(out) if dfirst_on else out


def main():
    proof, out = Path(sys.argv[1]), Path(sys.argv[2])
    if out.exists():
        raise SystemExit(f"{out} exists; refusing to overwrite")
    names = list(VARIANTS) + [v + "_dfirst" for v in ("AA", "plumb", "eval", "atom1", "audit", "full")]
    made = {}
    for lib in LIBS:
        aa = (proof / "AA" / f"{lib}.metal").read_text()
        au = (proof / "Ss2audit" / f"{lib}.metal").read_text()
        for v in names:
            made.setdefault(v, {})[lib] = transform(aa, au, v)
        assert made["null"][lib] == aa, lib
        assert made["full"][lib] == au, lib
        assert "ssCount" not in made["AA_dfirst"][lib]
        assert made["eval"][lib].count("atomic_fetch_add_explicit") == 0
        assert made["atom1"][lib].count("atomic_fetch_add_explicit") == 1
        assert "match31" not in made["audit"][lib] and "solar31(" in made["audit"][lib]
        for v in names:
            assert made[v][lib].count("tracer.intersect(") == 5
    out.mkdir(parents=True)
    for v, libs in made.items():
        if v in ("null", "full"):
            continue
        d = out / v
        d.mkdir()
        for lib, s in libs.items():
            (d / f"{lib}.metal").write_text(s)
        for lib in SAME:
            (d / f"{lib}.metal").write_bytes((proof / "AA" / f"{lib}.metal").read_bytes())
        print(v, " ".join(f"{lib}:{len(s)}" for lib, s in libs.items()))


if __name__ == "__main__":
    main()
