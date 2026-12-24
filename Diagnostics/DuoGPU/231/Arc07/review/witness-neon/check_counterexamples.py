"""Offline CPU self-check for Neon first review of Astra witness (W/C) and pilot."""
import hashlib, struct, sys
from pathlib import Path
import numpy as np

if not __debug__ or not sys.dont_write_bytecode:
    raise RuntimeError("python3 -B required")

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")

# 1. Verify locked SHA-256 digests
expected_shas = {
    "maclab/witness-lock.sha256": "a09ae407ac7528d3846256d99dcbe87779f097b6097bc505c42d473e86b13a0f",
    "tools/witness/measure.py": "3235cd4bed9664b19f9790b3a0a2eeb4c1f770f0dd2c23c2cf6c79e62af33fa5",
    "analysis/witness-pilot/results.sha256": "b0661aa3c543181d1b64b9b5465950d2fd338509d100d6ecdd7837839f49c493",
}
for rel, h in expected_shas.items():
    got = hashlib.sha256((D / rel).read_bytes()).hexdigest()
    assert got == h, (rel, got, h)
print("PASS: locked SHA-256 digests verified (3/3)")

# 2. Counterexample B1: stage() misattributes exposure/terrain change to 'first' when ordered converged
sys.path.insert(0, str(D / "tools/witness"))
import measure

bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
# Base word: glass=1, tag=32, page=9, prim=100, city first=200, ordered=199 (accepted), terrain=miss, exposure=0.5
w_left = [
    (1 << 31) | (32 << 25) | (9 << 20) | 100,
    bits(1100.0), bits(10.0), bits(20.0), bits(30.0),
    bits(0.0), bits(0.0), bits(1.0),
    200, 0x40000000 | 199, 0x80000000, bits(58.25), bits(58.25), bits(0.50),
]
# Right word: benign first-hit tie (first=201 -> same ordered=199 & same ordered_depth=58.25),
# BUT exposure actually changed (0.50 -> 0.25), which changes main colour!
w_right = w_left.copy()
w_right[8] = 201            # first hit differs
w_right[13] = bits(0.25)    # exposure differs (real colour cause; computed BEFORE reflection!)
reported = measure.stage(w_left, w_right)
assert reported == "first", reported
assert w_left[9] == w_right[9] and w_left[12] == w_right[12]
print(f"PASS B1 counterexample: ordered identical (0x{w_left[9]:08x}), exposure changed (0.50->0.25), yet measure.stage() returned {reported!r}")

# 3. Counterexample B2: mat 64..67 collision with glass mat 63 in real pilot data
for s, exp_ng63, exp_g63 in [(322, 62530, 19), (558, 82511, 0)]:
    a = np.fromfile(D / f"maclab/watch01-W/data/{s}-0000-a.bin", dtype="<u4").reshape(1081, 1536, 4)
    k = a[:, :, 0]
    ng63 = int(np.count_nonzero((k != 0) & ((k >> 31) == 0) & (((k >> 25) & 63) == 63)))
    g63 = int(np.count_nonzero((k != 0) & ((k >> 31) != 0) & (((k >> 25) & 63) == 63)))
    assert ng63 == exp_ng63 and g63 == exp_g63, (s, ng63, g63)
    print(f"PASS B2 pilot evidence s={s}: non_glass_tag63={ng63}, glass_tag63={g63}")

# 4. Counterexample B3: all 6 i02 rep=3 fluctuating pixels on frame 558 are city-miss -> terrain-hit (no terrain depth logged)
a558 = np.fromfile(D / "maclab/watch01-W/data/558-0000-a.bin", dtype="<u4").reshape(1081, 1536, 4)
c558 = np.fromfile(D / "maclab/watch01-W/data/558-0000-c.bin", dtype="<u4").reshape(1081, 1536, 4)
m_i02 = np.fromfile(D / "maclab/i02/main/558-0003.bgra", dtype="<u4").reshape(1081, 1536)
m_w = np.fromfile(D / "maclab/watch01-W/main/558-0000.bgra", dtype="<u4").reshape(1081, 1536)
ys, xs = np.nonzero(m_i02 != m_w)
assert len(xs) == 6
for y, x in zip(ys, xs):
    first, ordered, relief = int(c558[y, x, 0]), int(c558[y, x, 1]), int(c558[y, x, 2])
    assert first == 0x80000000 and ordered == 0x80000000 and (relief >> 30) == 1
print(f"PASS B3 pilot evidence s=558: all {len(xs)}/6 i02 rep=3 fluctuating pixels hit terrain after city miss (terrain depth unrecorded)")

# 5. Verify B3 synthetic distance-only terrain drift is invisible to measure.stage()
# Because terrain_depth is not in Log231W, same terrain primitive ID with different t produces identical 14-uint word -> 'unchanged'
w_ter = w_left.copy()
w_ter[8:13] = [0x80000000, 0x80000000, 0x4006bd2c, 0, 0]
assert measure.stage(w_ter, w_ter) == "unchanged"
print("PASS B3 synthetic: terrain distance-only drift on same primitive_id is unobservable ('unchanged')")
