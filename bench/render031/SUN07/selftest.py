#!/usr/bin/env python3
"""SUN07 CPU self-test. No Metal, cargo or GPU. Static and model checks only."""
import random, re, shutil, sys, difflib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import patch, decode

log = []
def ok(cond, msg):
    log.append(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        print('\n'.join(log)); raise SystemExit(1)

src = {n: (patch.AA / n).read_text() for n in patch.RT}
for n, s in src.items():
    ok(patch.sha(s) == patch.RT[n], f'{n} input sha')

for n, s in src.items():
    outs = {}
    for m in patch.MODES:
        t = patch.transform(s, m)
        ok(t == patch.transform(s, m), f'{n} {m} deterministic')
        ok(t.count('{') == t.count('}') and t.count('(') == t.count(')'), f'{n} {m} balanced')
        outs[m] = t
        if m != 'base':
            try:
                patch.transform(t, m); ok(False, f'{n} {m} re-apply refused')
            except patch.Drift:
                ok(True, f'{n} {m} re-apply refused')
    ok(outs['base'] == s, f'{n} base is identity')
    drift = s.replace('0.84 * limit_2', '0.85 * limit_2', 1)
    try:
        patch.transform(drift, 'lim'); ok(False, f'{n} drift refused')
    except patch.Drift:
        ok(True, f'{n} drift refused')
    # lim: single changed line, exact inverse
    d = [l for l in difflib.unified_diff(s.splitlines(), outs['lim'].splitlines(), lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
    ok(d[0] == '-' + patch.LIM_OLD.rstrip('\n') and d[2] == '+' + patch.LIM_NEW.rstrip('\n').split('\n')[1], f'{n} lim diff is the bound only')
    ok(sum(l.startswith('-') for l in d) == 1 and sum(l.startswith('+') for l in d) == 2, f'{n} lim touches one statement')
    ok(patch.revert_lim(outs['lim']) == s, f'{n} lim reverts byte-exact')
    # off: only town_sun body gains a return
    d = [l for l in difflib.unified_diff(s.splitlines(), outs['off'].splitlines(), lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
    ok(d == ['+    return 1.0; // SUN07 off: reference only, removes every city sun shadow'], f'{n} off adds one line')
    # split modes
    for m, (a, b, c) in patch.SPLIT.items():
        t = outs[m]
        i, j = patch.span(t, 'metal::float3 sun07_ground_radiance(')
        g = t[i:j]
        for name, on in (('direct', a), ('bounce', b), ('sky', c)):
            ok(f'float sun07_{name} = {"sun07_free" if on else "visibility_2"};' in g, f'{n} {m} {name} source')
        ok(len(re.findall(r'\bvisibility_2\b', g)) == 1 + [a, b, c].count(0), f'{n} {m} no stray visibility_2')
        i, j = patch.span(t, 'metal::float4 landscape(')
        L = t[i:j]
        ok(L.count('sun07_ground_radiance(') == 5 and L.count('/ sun07_town') == 5, f'{n} {m} five landscape consumers rerouted')
        ok(not re.search(r'(?<!sun07_)ground_radiance\(|land_radiance\(', L), f'{n} {m} no unrerouted landscape radiance call')
        i0, j0 = patch.span(s, 'metal::float3 ground_radiance(')
        ok(t.count(s[i0:j0]) == 1, f'{n} {m} original ground_radiance kept for other consumers')
    # probe / probe_inv
    p, q = outs['probe'], outs['probe_inv']
    d = [l for l in difflib.unified_diff(p.splitlines(), q.splitlines(), lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
    ok(d == ['+    c = 1.0f - c;'], f'{n} probe_inv differs only by inversion')
    calls = [l for l in p.split('\n') if 'town_sun(' in l and 'float town_sun(' not in l]
    ok(not calls, f'{n} every town_sun call probed')
    ok(p.count('sun07_town_probe(') == 7, f'{n} probe definition + 6 call sites')
    for name, code, k in patch.OTHER:
        i, j = patch.span(p, f'fragment {name}_fsOutput {name}_fs(')
        ok(p[i:j].count(f'sun07_code({code}u,') == k, f'{n} {name}_fs {k} coded returns')
    first = lambda tok: p.index(tok)
    ok(first('metal::float2 nativeHit(') < first('CityHit sun07_city_shadow(') < first('float sun07_town_probe(') < first('sun07_town_probe(p_72'), f'{n} probe definition order')
    ok(first('metal::float4 sun07_code(') < first('__attribute__((noinline)) metal::float4 sun07_landscape_core(') < first('metal::float4 landscape('), f'{n} core before wrapper')
    i, j = patch.span(p, 'CityHit sun07_city_shadow(')
    ok(p[i:j].count('nativeAny(') == 1 and p[i:j].count('nativeHit(') == 2, f'{n} probe issues the original queries plus one LIM audit query')

# decode codes through a simulated sRGB store: c -> linear -> hardware sRGB encode -> byte
def srgb(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)
vals = np.array([(s, st, ex) for s in range(1, 9) for st in decode.STAGES for ex in range(16)], dtype=np.float64)
for inv in (False, True):
    c = (vals * 14 + 22.5) / 255
    if inv:
        c = 1 - c
    lin = np.power((c + 0.055) / 1.055, 2.4).astype(np.float32).astype(np.float64)
    for err in (-1, 0, 1):
        byte = np.clip(np.floor(srgb(lin) * 255 + 0.5) + err, 0, 255).astype(np.int16)
        k, good = decode.code(255 - byte if inv else byte)
        ok(bool(good.all()) and bool((k == vals.astype(np.int16)).all()), f'code round trip inv={inv} err={err:+d}')
a = np.floor(srgb(np.power(((vals * 14 + 22.5) / 255 + 0.055) / 1.055, 2.4)) * 255 + 0.5)
b = np.floor(srgb(np.power(((1 - (vals * 14 + 22.5) / 255) + 0.055) / 1.055, 2.4)) * 255 + 0.5)
ok(bool((np.abs(a + b - 255) <= 1).all()), 'complement sum within 1 before hardware error')

# 1-D model of the LIM argument (not hardware evidence): hits on [0.58,1150]
rng = random.Random(7)
bad = 0; requery = 0
for trial in range(200000):
    hits = [round(rng.uniform(0.0, 1300.0), rng.choice((0, 1, 3))) for _ in range(rng.randint(0, 6))]
    hits += rng.sample(hits, min(len(hits), rng.randint(0, 2)))  # duplicates / coplanar pairs
    lo, hi = 0.58, 1150.0
    inside = [h for h in hits if lo <= h <= hi]
    if not inside:
        continue
    d_any = rng.choice(inside)
    if d_any <= 0.84 * hi:
        continue
    requery += 1
    d_orig = min(inside)
    for exclusive in (False, True):
        cand = [h for h in hits if lo <= h and (h < d_any if exclusive else h <= d_any)]
        d_lim = min(cand) if cand else d_any          # nativeHit miss returns rayBound = d_any
        bad += d_lim != d_orig
ok(bad == 0 and requery > 1000, f'LIM 1-D model: {requery} re-queries, {bad} mismatches (inclusive and exclusive bound)')

# apply on a private copy, refuse repeats and protected roots
tmp = patch.JOB / 'tmp' / 'apply_copy'
if tmp.exists():
    shutil.rmtree(tmp)
tmp.mkdir(parents=True)
for nme in list(patch.RT) + list(patch.PASS):
    shutil.copyfile(patch.AA / nme, tmp / nme)
res = patch.apply(tmp, 'lim')
ok(all(patch.sha((tmp / k).read_text()) == v[1] for k, v in res.items()), 'apply(lim) on private copy')
try:
    patch.apply(tmp, 'lim'); ok(False, 'second apply refused')
except patch.Drift:
    ok(True, 'second apply refused')
for root in (Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/lab'), patch.AA):
    try:
        patch.apply(root, 'lim'); ok(False, f'protected {root}')
    except PermissionError:
        ok(True, f'protected {root} refused')
shutil.rmtree(tmp)
for nme in list(patch.RT) + list(patch.PASS):
    ok(patch.sha((patch.AA / nme).read_bytes()) == {**patch.RT, **patch.PASS}[nme], f'AA {nme} unchanged')

for m in patch.MODES:
    out = patch.build(m)
    ok((out / 'diagnostic.json').is_file(), f'build {m} -> {out}')
print('\n'.join(log))
print(f'{sum(l.startswith("PASS") for l in log)} checks passed')
