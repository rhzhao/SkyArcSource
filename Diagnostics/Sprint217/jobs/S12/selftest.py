"""S12 lightweight CPU self-test. Run: cd D/jobs/S12 && TMPDIR="$PWD/tmp" python3 -B selftest.py
1) Copies the small shader tree (graphics/shaders/*.wgsl + src/apple/{lighting,condensation}.wgsl)
   from D/proof/M03stable/src into ./tree_<key>, applies K/S12/patch.py per key, checks re-apply
   and sha mismatch are rejected, and D/proof stays byte-identical.
2) CPU float32 model of noise3 (RG8Unorm seed table from vapour.rs, bilinear, mix) evaluated on
   cloud-layer sample sets; counts how often each stage culls, and asserts no stage culls a sample
   whose original bulk >= -.174 (lossless). CPU model only: not GPU bit-exact, no timing claim.
"""
import hashlib, importlib.util, json, pathlib, shutil, sys
import numpy as np

D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S12/patch.py")
SRC = D / "proof/M03stable/src"
HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("s12patch", K)
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)

def tree_sha(root):
    h = {}
    for f in sorted((root / "graphics/shaders").glob("*.wgsl")) + [root / "graphics/src/apple/lighting.wgsl", root / "graphics/src/apple/condensation.wgsl"]:
        h[str(f.relative_to(root))] = hashlib.sha256(f.read_bytes()).hexdigest()
    return h

proof_before = tree_sha(SRC)
report = {"apply": {}}
for key in P.KEYS:
    dst = HERE / ("tree_" + key)
    if dst.exists(): shutil.rmtree(dst)
    (dst / "graphics/shaders").mkdir(parents=True); (dst / "graphics/src/apple").mkdir(parents=True)
    for f in (SRC / "graphics/shaders").glob("*.wgsl"): shutil.copy2(f, dst / "graphics/shaders" / f.name)
    for n in ("lighting.wgsl", "condensation.wgsl"): shutil.copy2(SRC / "graphics/src/apple" / n, dst / "graphics/src/apple" / n)
    pre = tree_sha(dst)
    res = P.apply(dst, key)
    post = tree_sha(dst)
    changed = [k for k in pre if pre[k] != post[k]]
    assert changed == [P.REL], changed
    try: P.apply(dst, key); raise SystemExit("re-apply accepted")
    except ValueError as e: rej = str(e)
    for other in P.KEYS:
        try: P.transform((dst / P.REL).read_text(), other); raise SystemExit("stacking accepted")
        except ValueError: pass
    bad = (dst / P.REL).read_text().replace("fn sky_vs", "fn sky_vs ", 1)
    tmp = dst / "graphics/shaders/_bad"; tmp.mkdir(); (tmp / "x").write_text("")
    shutil.rmtree(tmp)
    report["apply"][key] = {"result": res, "changed": changed, "reapply": rej}
# sha-mismatch rejection on an altered copy
alt = HERE / "tree_alt";
if alt.exists(): shutil.rmtree(alt)
(alt / "graphics/shaders").mkdir(parents=True)
(alt / P.REL).write_text((SRC / P.REL).read_text() + "\n")
try: P.apply(alt); raise SystemExit("sha mismatch accepted")
except ValueError as e: report["sha_reject"] = str(e)
shutil.rmtree(alt)
assert tree_sha(SRC) == proof_before, "D/proof modified"
report["proof_untouched"] = True

# ---------------- CPU float32 model ----------------
f32 = np.float32
rng = 723899
seed = np.empty(65536, np.uint8)
for i in range(65536):
    rng = (rng * 1664525 + 1013904223) & 0xFFFFFFFF
    seed[i] = rng >> 24
idx = np.arange(65536)
ch1 = seed[(((idx // 256 + 17) % 256) * 256) + (idx + 37) % 256]
tex = np.stack([seed, ch1], -1).reshape(256, 256, 2).astype(f32) / f32(255)

def noise3(p):
    i = np.floor(p); f = p - i; a = f * f * (f32(3) - f32(2) * f)
    u = i[:, :2] + np.array([37, 17], f32) * i[:, 2:3] + a[:, :2]  # texel coords (+.5 center cancels)
    x0 = np.floor(u - 0).astype(np.int64); t = (u - x0).astype(f32)
    def at(dx, dy): return tex[(x0[:, 1] + dy) & 255, (x0[:, 0] + dx) & 255]
    row0 = at(0, 0) * (1 - t[:, :1]) + at(1, 0) * t[:, :1]
    row1 = at(0, 1) * (1 - t[:, :1]) + at(1, 1) * t[:, :1]
    v = (row0 * (1 - t[:, 1:2]) + row1 * t[:, 1:2]).astype(f32)
    return (v[:, 0] + (v[:, 1] - v[:, 0]) * a[:, 2]).astype(f32)

def wind(p, tw, drift=(0., 0.)):
    shear = (p[:, 1] - f32(2560)) * f32(.00034)
    dr = np.stack([f32(9.6) + shear * f32(5), np.full_like(shear, .25), np.full_like(shear, -3.2)], -1) * f32(tw)
    dr = dr - np.array([drift[0], 0, drift[1]], f32) * f32(1.54)
    return ((p + dr) * np.array([.00037, .00064, .00037], f32) + np.array([0, 42, 3.81], f32)).astype(f32)

def stages(p, tw, night, climate):
    q = wind(p, tw)
    n1, n2, n3 = noise3(q), noise3(q * f32(2.16)), noise3(q * f32(4.48))
    sel = f32(.536 if night else .576)
    prof = f32(.285) * ((p[:, 1] - f32(2660)) / f32(958)) ** 2
    W = f32(.052) * f32(climate)
    o1 = f32(.59) * n1; o12 = o1 + f32(.26) * n2
    bulk = (o12 + f32(.125) * n3) - sel - prof + W
    mass = (f32(.59) * n1 + f32(.26) * n2) + f32(.125) * n3          # original mass()
    bulk_orig = mass - sel - prof + W
    b1 = ((o1 + f32(.26)) + f32(.125)) - sel - prof + W
    b2 = (o12 + f32(.125)) - sel - prof + W
    return bulk_orig, bulk, b1, b2, max(n1.max(), n2.max(), n3.max())

def samples_ray(eye, dirs, n_mobile=True):
    LOW, HIGH = 1660., 3760.
    out = []
    for rd in dirs:
        rd = rd / np.linalg.norm(rd); dy = rd[1]
        inv = (1 if dy >= 0 else -1) / max(1e-5, abs(dy))
        a_, b_ = (LOW - eye[1]) * inv, (HIGH - eye[1]) * inv
        sx, sy = max(0., min(a_, b_)), min(max(a_, b_), 35600.)
        if sy <= sx: continue
        climb = np.clip((eye[1] - 1420) / 430, 0, 1); climb = climb * climb * (3 - 2 * climb)
        n = 23 + 15 * climb
        budget = 1 - .21 * np.clip((sy - sx - 1800) / 4400, 0, 1) ** 2 * (3 - 2 * np.clip((sy - sx - 1800) / 4400, 0, 1))
        a = sx
        for i in range(1, int(np.ceil(n * budget)) + 1):
            t0 = min(i / n, budget); u = min(1., t0 + (1 - budget) * (max(0., t0 - .38) / (budget - .38)) ** 2)
            b = sx + (sy - sx) * (u * (.18 + u * .82)); t = a + (b - a) * .5
            out.append(eye + rd * t); a = b
    return np.array(out, f32)

R = np.random.default_rng(217)
sets = {}
sets["uniform_layer"] = np.stack([R.uniform(-20000, 20000, 200000), R.uniform(1660, 3760, 200000), R.uniform(-20000, 20000, 200000)], -1).astype(f32)
az = R.uniform(0, 2 * np.pi, 3000)
def dirs(el_lo, el_hi, m):
    el = np.radians(R.uniform(el_lo, el_hi, m)); a = R.uniform(0, 2 * np.pi, m)
    return np.stack([np.cos(el) * np.cos(a), np.sin(el), np.cos(el) * np.sin(a)], -1)
sets["eye_below_206m_up_0to6deg(20-like)"] = samples_ray(np.array([0, 206.72, 0]), dirs(.3, 6, 3000))
sets["eye_in_layer_2600m_all(09/23-like)"] = samples_ray(np.array([2000, 2600, -3000]), dirs(-89, 89, 3000))
sets["eye_below_600m_up_1to20deg(28-like)"] = samples_ray(np.array([5000, 600, 1000]), dirs(1, 20, 3000))

cases = [("day", 0., False, 0), ("dusk_clear", 0., False, 0), ("night", 0., True, 0), ("day_t300", 300., False, 0),
         ("overcast_w1", 0., False, 1), ("overcast_w2", 120., False, 2)]
model = {}
viol = 0; maxn = 0.
for sname, pts in sets.items():
    for cname, tw, night, cl in cases:
        bo, bu, b1, b2, mx = stages(pts, tw, night, cl)
        maxn = max(maxn, float(mx))
        assert np.array_equal(bo.view(np.uint32), bu.view(np.uint32)), "bulk bits differ"
        keep = bo >= f32(-.174)
        v = int(np.sum(keep & ((b1 < f32(-.1745)) | (b2 < f32(-.1745)))))
        viol += v
        c1 = b1 < f32(-.1745); c2 = (~c1) & (b2 < f32(-.1745)); c3 = (~c1) & (~c2) & (~keep)
        N = len(pts)
        fetch = {"orig": 3.0,
                 "first": float(np.mean(np.where(c1, 1, 3))),
                 "pair": float(np.mean(np.where(c1 | c2, 2, 3))),
                 "staged": float(np.mean(np.where(c1, 1, np.where(c2, 2, 3))))}
        model[f"{sname}|{cname}"] = {"n": N, "orig_cull": round(float(np.mean(~keep)), 4),
            "cull_after_o1": round(float(np.mean(c1)), 4), "cull_after_o12_only": round(float(np.mean(c2)), 4),
            "survive_to_details": round(float(np.mean(keep)), 4),
            "mass_fetches_per_sample": {k: round(v_, 4) for k, v_ in fetch.items()}, "violations": v}
report["model"] = model
report["lossless_violations_total"] = viol
report["max_noise3"] = maxn
assert viol == 0 and maxn <= 1.0
(HERE / "selftest.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
for k, v in model.items():
    print(k, v["orig_cull"], v["cull_after_o1"], v["cull_after_o12_only"], v["mass_fetches_per_sample"])
print("violations", viol, "max_noise3", maxn, "OK")
