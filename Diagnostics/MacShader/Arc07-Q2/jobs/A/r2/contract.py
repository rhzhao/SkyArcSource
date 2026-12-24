"""Take capability_mac from the live host source and one key byte per triangle from
the shipped packs, for contract.rs. Writes tmp only."""
import re, sys, zlib
from pathlib import Path
import gen
HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"; TMP.mkdir(exist_ok=True)
g = (HERE.parents[2] / "work/host2/graphics/src/apple/geometry.rs").read_text()
i = g.index("fn capability_mac("); (TMP / "capability.rs").write_text(g[i:g.index("\n}\n", i) + 3])
sys.path.insert(0, "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability")
import replay
blob = b""
for a, d in replay.LAYERS:
    for mat, *_ in replay.decode(zlib.decompress((gen.F.parents[3] / "assets" / a / f"{d}.z").read_bytes())): blob += len(mat).to_bytes(4, "little") + mat.astype("u1").tobytes()
(TMP / "materials.bin").write_bytes(blob); print("materials", len(blob))
