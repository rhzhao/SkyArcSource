"""MA217 static self-test. CPU only, no compile, no GPU. Reads D/proof read-only."""
import hashlib
import importlib.util
import itertools
import pathlib
import re
import sys

PROOF = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/MA/patch.py")
OUT = pathlib.Path(__file__).resolve().parent / "variants"
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")

spec = importlib.util.spec_from_file_location("ma_patch", K)
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

log = []
def ok(c, msg):
    log.append(("PASS " if c else "FAIL ") + msg)
    if not c:
        print("\n".join(log)); sys.exit(1)


def funcs(text):
    return re.findall(r"^[A-Za-z][\w:<>, ]* (\w+)\(\n", text, re.M)


def entry_points(text):
    return re.findall(r"^(?:vertex|fragment|kernel) .*$", text, re.M)


def func_body(text, name):
    m = re.search(rf"^[A-Za-z][\w:<>, ]* {name}\(\n(?:.*\n)*?}}\n", text, re.M)
    return m.group(0) if m else None


src = {n: (PROOF / f"{n}.metal").read_text() for n in LIBS}
OUT.mkdir(exist_ok=True)
combos = [None] + [(k,) for k in P.KEYS]
res = {}
for n in LIBS:
    s = src[n]
    for keys in combos:
        tag = "all" if keys is None else keys[0]
        out = P.apply(s, keys)
        res[(n, tag)] = out
        (OUT / f"{n}.{tag}.metal").write_text(out)
        ok(entry_points(out) == entry_points(s), f"{n}/{tag} entry points/ABI identical")
        ok([out.count(t) for t in P.CLEAR_TOKENS] == [s.count(t) for t in P.CLEAR_TOKENS],
           f"{n}/{tag} clear-read counts {[s.count(t) for t in P.CLEAR_TOKENS]}")
        added = set(funcs(out)) - set(funcs(s))
        removed = set(funcs(s)) - set(funcs(out))
        ok(not removed, f"{n}/{tag} no function removed")
        exp = set()
        if keys is None or "sky" in keys or "pane_sky" in keys:
            exp |= {"sky_from_fgcore", "window_sky_fg"}
        if keys is None or "ridge" in keys:
            exp |= {"bed_fg"}
        ok(added == exp, f"{n}/{tag} added helpers {sorted(added)}")
        # functions untouched outside the module
        touched = {"facade_glass", "sky_from", "window_sky", "bed", "district_paving", "landscape"}
        for f in set(funcs(s)) - touched:
            if func_body(out, f) != func_body(s, f):
                ok(False, f"{n}/{tag} untouched function {f} changed")
        ok(func_body(out, "window_sky") == func_body(s, "window_sky"), f"{n}/{tag} window_sky kept for other callers")
        ok(func_body(out, "bed") == func_body(s, "bed"), f"{n}/{tag} bed kept for other callers")
        ok(out.count("scene_ray(") == s.count("scene_ray(") + (1 if keys is None or "view" in keys else 0) - (0),
           f"{n}/{tag} scene_ray call sites (inlined copy only)")
        ok(out.count("window_sky_fg(") == {None: 4, "view": 0, "sky": 2, "ridge": 0, "pane_sky": 3}[None if keys is None else keys[0]],
           f"{n}/{tag} window_sky_fg sites")
        try:
            P.apply(out, keys); ok(False, f"{n}/{tag} stacking accepted")
        except ValueError:
            ok(True, f"{n}/{tag} second application refused")
    for bad in ("", ("glass",), ("sky", "sky")):
        try:
            P.apply(s, bad); ok(False, f"{n} bad keys {bad!r} accepted")
        except ValueError:
            ok(True, f"{n} bad keys {bad!r} refused")
    try:
        P.apply(s + "\n", None); ok(False, f"{n} wrong SHA accepted")
    except ValueError:
        ok(True, f"{n} wrong SHA refused")

# pipeline.rs identity: clear == daylight.replace(...) must survive every variant
for keys in combos:
    tag = "all" if keys is None else keys[0]
    d = res[("daylight", tag)].replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f")
    ok(d == res[("clear_dusk", tag)], f"pipeline.rs clear==daylight.replace holds for {tag}")
    ok(res[("hardware", tag)] != res[("nocturnal", tag)] and res[("daylight", tag)] != res[("nocturnal", tag)]
       and res[("hardware", tag)] != res[("daylight", tag)] and res[("hardware", tag)] != res[("night", tag)],
       f"pipeline.rs inequalities hold for {tag}")

# Per-key isolation: single-key output differs from pristine only inside the module.
for n in LIBS:
    for k in P.KEYS:
        ok(res[(n, k)] != src[n], f"{n}/{k} produces a change")

for f in sorted(OUT.glob("*.metal")):
    log.append("SHA256 %s %s" % (hashlib.sha256(f.read_bytes()).hexdigest(), f.name))
for n in LIBS:
    log.append("SHA256 %s input %s" % (hashlib.sha256(src[n].encode()).hexdigest(), n))
log.append("ALL PASS")
(pathlib.Path(__file__).resolve().parent / "static.log").write_text("\n".join(log) + "\n")
print("ALL PASS", len(log))
