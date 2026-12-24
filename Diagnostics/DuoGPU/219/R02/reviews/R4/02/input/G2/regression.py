"""Optional differential fixture against the signed R3 G2 intake. No renderer."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from unittest.mock import patch as substitute
import struct
import check
import hit_pair
import patch


def parent():
    path = patch.BASE / 'reviews/R3/02/input/G2/hit_pair.py'
    if sha256(path.read_bytes()).hexdigest() != '508eba1b3344949ffdfd618ec86f32fba921f6286a6793dcdf5deb530d816881':
        raise ValueError('unexpected parent')
    spec = spec_from_file_location('frozen_g2', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exercise(module, pose, kind, primitive):
    registry = module.manifest()
    planes, records = {}, {}
    for key in module.KEYS:
        e = key.endswith('E')
        prefix = 0xe0000000 if e else 0xc0000000
        bits = (0x40c00000 if e else 0x48000000) if kind >= 2 else 0
        planes[key] = struct.pack('<II', prefix | kind << 24 | primitive, bits)
        records[key] = dict(plane=key, pose=pose.copy(), variant='GC3', run='case-'+key,
            library_sha256=registry[key]['4'], town_sha256=registry[key]['4'],
            payload_sha=sha256(planes[key]).hexdigest())
    try:
        module.compare(planes, records, pose, allow_empty_night=True)
    except ValueError as err:
        return 'reject '+str(err)
    return 'accept'


def main():
    old = parent()
    p = dict(check.fixture(), period=3, shot=46, nora=False, library=4, town=4,
             selection=[False,False,True,False])
    with substitute.dict(hit_pair.SIZES, {1:(1,1)}):
        for name, pose, kind, primitive, ok in [
                ('in-range', p, 2, 13, True), ('night-46', p, 0, 0, True),
                ('night-49', dict(p,shot=49), 0, 0, True),
                ('aircraft-N', p, 2, 14, False),
                ('missing-aircraft-count', {k:v for k,v in p.items() if k!='vehicle_triangles'}, 2, 0, False),
                ('old-build', dict(p,build=220), 2, 1, False),
                ('night-48', dict(p,shot=48), 0, 0, False), ('night-miss', p, 1, 0, False),
                ('wrong-loaded-night', dict(p,loaded_night=5), 2, 1, False),
                ('wrong-quality-size', dict(p,quality=2), 2, 1, False),
                ('unknown-quality-bool', dict(p,quality=True), 2, 1, False)]:
            before, after = (exercise(m, pose, kind, primitive) for m in (old, hit_pair))
            assert (before == 'accept') == (name != 'unknown-quality-bool') and (after == 'accept') == ok, name
            print(name, 'R3='+before, 'R4='+after)


if __name__ == '__main__':
    main()
