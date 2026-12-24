#!/usr/bin/env python3
"""Static CPU self-test for MB217 patch.py on the five B libraries. Writes nothing
except the report path given as argv[1] (default: stdout). Never touches D/proof."""
import hashlib, importlib.util, itertools, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable")
OLD = Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render025/MB/patch.py")
LIBS = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


mb = load(HERE / "patch.py", "mb217")
lines = []
say = lines.append
fails = 0

for lib in LIBS:
    src = (P / f"{lib}.metal").read_text()
    sha = hashlib.sha256(src.encode()).hexdigest()
    say(f"## {lib} sha={sha[:16]} known={mb.B_SHA.get(sha)}")
    same = mb.apply(src, []) == src
    say(f"  keys=[] identical to B: {same}")
    fails += not same
    seen = {}
    for r in range(1, 5):
        for ks in itertools.combinations(mb.KEYS, r):
            out = mb.apply(src, list(ks))
            h = hashlib.sha256(out.encode()).hexdigest()
            seen[ks] = h
            try:
                mb.apply(out, list(ks), check_sha=False)
                say(f"  FAIL duplicate accepted {ks}"); fails += 1
            except ValueError:
                pass
            # region outside packet..swell must be byte-identical
            ps = src.index("metal::float3 packet(\n"); se = src.index("\n}\n", src.index("metal::float3 swell(\n")) + 2
            ok = out.startswith(src[:ps]) and out.endswith(src[se:])
            fails += not ok
            if r == 1 or r == 4:
                say(f"  {'+'.join(ks):45s} sha={h[:16]} outside-region-identical={ok} "
                    f"sincos={out.count('metal::sincos(')} helper={'mb_swell_waves(' in out} "
                    f"9.81-runtime={out[ps:len(out)-(len(src)-se)].count('9.81 *')}")
    say(f"  distinct outputs over 15 non-empty subsets: {len(set(seen.values()))}")
    try:
        mb.apply(src + " ", ["const_omega"]); say("  FAIL wrong-sha accepted"); fails += 1
    except ValueError as e:
        say(f"  wrong sha refused: {e}")
    try:
        mb.apply(src, ["bogus"]); fails += 1
    except ValueError:
        say("  unknown key refused")

say("\n## omega literals (f32 chain with 9.81->f32) vs 211 first draft (f64 chain) vs 211 MBfix")
old = load(OLD, "mb211")
for tag, p in (("A", mb.PKT_A), ("B", mb.PKT_B)):
    fix = old.folded(old.PKT_A if tag == "A" else old.PKT_B)
    for i, (x, z) in enumerate(zip(p["kx"], p["kz"])):
        o32, o64 = mb.omega(x, z), mb.omega_f64_bug(x, z)
        import math as _m; ulp = 2.0 ** (_m.frexp(o32)[1] - 24)
        say(f"  {tag}{i} om_f32={mb.lit(o32):>14s} f64bug={mb.lit(o64):>14s} d_ulp={(o64-o32)/ulp:+.0f} "
            f"211fix={mb.lit(fix['om'][i]):>14s} eq_fix={fix['om'][i]==o32} "
            f"akx_eq={fix['akx'][i]==mb.consts(p)['akx'][i]} akz_eq={fix['akz'][i]==mb.consts(p)['akz'][i]}")

say("\n## 211 vs B body identity (normalised SSA)")
src = (P / "hardware.metal").read_text()
say(f"  211 ORIG_PACKET == B packet: {old.ORIG_PACKET == mb.ORIG_PACKET}")
say(f"  211 ORIG_SWELL  == B swell : {old.ORIG_SWELL == mb.ORIG_SWELL}")
try:
    o211 = old.apply(src)
    full = mb.apply(src)
    say(f"  211 MBfix apply on B hardware: ok, equals MB217 full: {o211 == full}")
except Exception as e:
    say(f"  211 MBfix apply on B hardware: {type(e).__name__}: {e}")
say(f"\nFAILS={fails}")
txt = "\n".join(lines) + "\n"
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(txt)
print(txt)
sys.exit(1 if fails else 0)
