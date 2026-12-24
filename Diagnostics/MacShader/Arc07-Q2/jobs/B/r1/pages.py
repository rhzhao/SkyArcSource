"""Rebuild the 22 facade uploads offline. Usage: pages.py OUT_DIR
Position, material byte and indices follow the frozen host decode. The index
CRC, vertex count and length must equal the values the Mac host logged from its
real GPU buffers. Normal, u and vw are not used by the selector and stay zero."""
import sys, zlib, re
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
sys.path.insert(0, str(D / "jobs/B2/ability"))
import replay
import json, hashlib
W = D / "work/lab5-fc/graphics/assets"
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
log = {}
for x in (D / "logs/r3a-copy.log").read_text().splitlines():
    if x.startswith("LAB_ROUTE,"):
        v = [int(k) for k in x.split(",")[1:]]
        assert log.setdefault(v[0], v[1:7]) == v[1:7]
pages = replay.load(); assert len(pages) == 22 == len(log)
for a, d in replay.LAYERS:                       # packs used by lab5-fc, not only by f230
    assert hashlib.sha256((W / a / f"{d}.z").read_bytes()).hexdigest() == replay.note["packs"][f"{a}/{d}"]
for p in pages:
    pts, face, idx = p["corners"]; lo, hi = int(face.min()), int(face.max()) + 1
    n = np.zeros(hi - lo, np.int64); np.maximum.at(n, face - lo, idx.max(1) + 1)
    base = np.cumsum(n) - n
    ix = (base[face - lo][:, None] + idx).astype("<u4").reshape(-1)
    mat = np.zeros(hi - lo, np.int8); mat[face - lo] = p["mat"]
    owner = np.repeat(np.arange(hi - lo), n); corner = np.arange(n.sum()) - base[owner]
    row = np.zeros((n.sum(), 24), np.uint8)
    row[:, :12] = pts[lo + owner, corner].astype("<f4").view(np.uint8).reshape(-1, 12)
    row[:, 15] = mat[owner].view(np.uint8)
    nv, n31, _, icrc, length, width = log[p["page"]]
    wire = ix.astype("<u2") if width == 2 else ix
    got = (len(row), int((mat[owner] == 31).sum()), zlib.crc32(wire.tobytes()), len(ix), p["width"])
    assert got == (nv, n31, icrc, length, width), (p["page"], got, log[p["page"]])
    (out / f"{p['page']:02}.v").write_bytes(row.tobytes()); (out / f"{p['page']:02}.i").write_bytes(ix.tobytes())
print("22 pages match the host-logged index CRC, count, length, width and material 31 count")
