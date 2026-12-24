"""C05 R3 · write the decompressed atlas152/06 packet for dyn219 tests (read only input).
Usage: python3 -B raw06.py <220 src root> <out file inside this job's tmp>"""
from pathlib import Path
import hashlib, sys, zlib
src, out = Path(sys.argv[1]) / 'graphics/assets/atlas152/06.z', Path(sys.argv[2]).resolve()
job = Path(__file__).resolve().parents[2]
if job / 'tmp' not in out.parents or out.exists():
    raise SystemExit(f'{out}: must be a new file under {job / "tmp"}')
b = zlib.decompress(src.read_bytes())
with open(out, 'xb') as f:
    f.write(b)
print(len(b), hashlib.sha256(b).hexdigest())
