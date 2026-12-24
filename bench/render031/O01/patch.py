"""O01 · independent correctness entry for the Metal217 meter (correctness only, no timing).

apply(root): root is a PRIVATE copy of D/meter (e.g. `cp -cR D/meter D/jobs/O01/meter`).
Changes exactly two files under root/graphics/src/apple:
  meter.rs    += meter_check.rs    (new ignored test `apple::ray::meter::correctness`)
  meter.metal += meter_check.metal (kernel `checkTrace`, only compiled under METER_CHECK)
`standalone`, its kernels, sizes, orders, submit modes and parameters are byte-for-byte unchanged,
and the timing library compiles to the same functions (the new block is preprocessed away).
Raises on: master/frozen trees, anchor drift (pinned SHA-256), repeat application, fragment drift,
or native ray functions that differ from D/proof/AA. Never touches anything outside root.
"""
from pathlib import Path
import hashlib

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
HERE = Path(__file__).resolve().parent
MARK = 'O01 correctness'
PIN = {  # current D/meter sources (meter.metal = K/M01 template with NATIVE217 expanded)
    'meter.rs': '07a10099e4ac2d7d35afad1bf163b0a103f6f6371291f16d47fa45dfbb4fc774',
    'meter.metal': '9c821260a0cb4bbc29d3875caa85e396b549a7abd203d25635e7d5e99f13d538',
}
FRAG = {  # fragments shipped next to this file
    'meter_check.rs': '04d00dcdd4532e1b9d327deb38506251933985e9989e38bd1e527e8f38e64e67',
    'meter_check.metal': 'bda67020e5329c4759fb611f899fe82bc5d5325e28a563172f97a22c8ef3bf87',
}
MASTERS = ('meter', 'lab', 'frozen', 'template', 'proof', 'stock')
ANCHOR = '#[cfg(all(test,target_os="macos"))]\n#[path="meter.rs"] mod meter;'


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _frag(name: str) -> str:
    b = (HERE / name).read_bytes()
    if _sha(b) != FRAG[name]:
        raise RuntimeError(f'O01 fragment drift: {name}')
    return b.decode()


def _native() -> str:
    src = (D / 'proof/AA/hardware.metal').read_text()
    raw = src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
    if raw.count('nativeHit(') != 1 or raw.count('reflectedHit(') != 1:
        raise RuntimeError('O01: native block in proof/AA/hardware.metal changed shape')
    return raw


def transform(source: str) -> str:
    """MSL: append the guarded correctness kernel. Pure; checks its anchors."""
    if MARK in source:
        raise RuntimeError('O01 already applied to meter.metal')
    if _native() not in source:
        raise RuntimeError('O01 anchor drift: meter.metal native functions differ from D/proof/AA')
    tail = 'TRACE(narrowSpread,reflectedHit,true)\n'
    if not source.endswith(tail) or source.count('kernel void checkTrace') != 0:
        raise RuntimeError('O01 anchor drift: meter.metal tail')
    return source + _frag('meter_check.metal')


def transform_rs(source: str) -> str:
    if MARK in source:
        raise RuntimeError('O01 already applied to meter.rs')
    if source.count('fn standalone()') != 1 or not source.endswith('});\n}\n') or 'fn correctness()' in source:
        raise RuntimeError('O01 anchor drift: meter.rs')
    return source + _frag('meter_check.rs')


def apply(root) -> None:
    root = Path(root).resolve()
    if 'Sprint217' in root.parts or any(root == (D / m).resolve() for m in MASTERS):
        raise RuntimeError(f'O01 refuses master tree {root}; use a private copy of D/meter')
    apple = root / 'graphics/src/apple'
    rs, msl, ray = apple / 'meter.rs', apple / 'meter.metal', apple / 'ray.rs'
    for p in (rs, msl, ray):
        if not p.is_file():
            raise RuntimeError(f'O01 missing {p}')
    old_rs, old_msl = rs.read_bytes(), msl.read_bytes()
    if MARK.encode() in old_rs or MARK.encode() in old_msl:
        raise RuntimeError('O01 already applied')
    if _sha(old_rs) != PIN['meter.rs'] or _sha(old_msl) != PIN['meter.metal']:
        raise RuntimeError('O01 anchor drift: meter sources differ from the pinned D/meter copy')
    if ray.read_text().count(ANCHOR) != 1:
        raise RuntimeError('O01 anchor drift: ray.rs no longer declares the meter test module')
    new_rs, new_msl = transform_rs(old_rs.decode()), transform(old_msl.decode())
    for p, text in ((rs, new_rs), (msl, new_msl)):
        tmp = p.with_name(p.name + '.o01tmp')
        tmp.write_text(text)
        tmp.replace(p)


if __name__ == '__main__':
    import sys
    apply(sys.argv[1])
    print('O01 applied to', sys.argv[1])
