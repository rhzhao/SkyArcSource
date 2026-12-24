"""MF self-test: gate must accept a neutral in-module edit and reject three realistic mistakes."""
import pathlib, re, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import glassmap as G, verify as V
P = sys.argv[1]
def body_edit(name, fn):
    def apply(src):
        if "/*MF*/" in src: raise ValueError("stacked")
        m = [x for x in G.FN.finditer(src) if x["name"] == name]
        assert len(m) == 1
        return src[:m[0].start("body")] + fn(m[0]["body"], src) + src[m[0].end("body"):]
    return types.SimpleNamespace(apply=apply)
HW = G.parse((pathlib.Path(P) / "hardware.metal").read_text())
cases = {
 "neutral comment in facade_glass (expect PASS)": (body_edit("facade_glass", lambda b, s: "    /*MF*/\n" + b), ["facade_glass"]),
 "one hand-written body copied from hardware into all five (expect clear_dusk FAIL)":
     (body_edit("facade_glass", lambda b, s: "    /*MF*/\n" + HW["facade_glass"]["body"]), ["facade_glass"]),
 "hardware sky_from copied into all five (expect night arity FAIL)":
     (body_edit("sky_from", lambda b, s: "    /*MF*/\n" + HW["sky_from"]["body"]), ["sky_from"]),
 "sunColor cached in a literal for clear dusk only (expect count/derivation FAIL)":
     (body_edit("facade_glass", lambda b, s: "    /*MF*/\n" + (b.replace("g.sun.w", "0.24f") if "0.24f" not in b else b)), ["facade_glass"]),
 "edit leaks into landscape while only facade_glass is allowed (expect FAIL)":
     (body_edit("landscape", lambda b, s: "    /*MF*/\n" + b), ["facade_glass"]),
}
for name, (patch, allowed) in cases.items():
    out = V.run(P, patch, allowed)
    print("==", name, "->", "PASS" if not out else "FAIL")
    for x in out[:6]: print("   ", str(x)[:200])
