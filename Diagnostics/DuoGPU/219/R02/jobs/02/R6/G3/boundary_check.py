"""Synthetic RG32 words only. No image files, device calls or renderer imports."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from unittest.mock import patch
import zlib

from order_check import bits, f, neighbor, require, scene

ROOT = Path(__file__).resolve().parent
BIAS = 0x3de147ae
SIX = 0x40c00000
PARENT = ('a6a4361a7cdc6ce8adfc59d8e58d10e0204afd742b0011a02aa8da01c1f1998a',
          'b3ff627f82d3b1e2d15bc9dc2e50f56c60d2bb34118f77d6d2d133053e76ef95')


def value(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


def ec(key, kind, word):
    identity = key.endswith('-E')
    cookie = 0xe0000000 if identity else 0xc0000000
    material = {5: 65536., 6: 3.}.get(kind, 131072.)
    return struct.pack('<II', cookie | kind << 24 | 13, word if identity else bits(material))


def receiver(kind, issued):
    # Curtain 32, emitted city query. Independent encoding of D event bits.
    flags = [9, 10, 11]
    if issued:
        flags.append(17)
    if kind == 5:
        flags += [12, 13, 15, 16, 20, 24]
    elif kind == 6:
        flags += [19, 20]
    else:
        flags += [18, 19]
    return struct.pack('<If', 0xd0000020 | sum(1 << i for i in flags), .5)


def cases():
    # Each tuple gives name, kind, E distance bits, D terrain flag, expected outcome.
    for label, word, result in (
        ('one_sixteenth', bits(.0625), 'bias'), ('bias_prev', BIAS-1, 'bias'),
        ('bias', BIAS, 'ok'), ('bias_next', BIAS+1, 'ok'),
        ('reach_prev', bits(1100.)-1, 'ok'), ('reach', bits(1100.), 'ec'),
        ('reach_next', bits(1100.)+1, 'ec'), ('negative', bits(-1.), 'ec'),
        ('zero', 0, 'ec'), ('nan', 0x7fc00000, 'ec'), ('inf', 0x7f800000, 'ec'),
    ):
        yield 'city_'+label, 5, word, False, result
    for kind in (2, 3, 4, 5):
        for offset in (-1, 0, 1):
            for issued in (False, True):
                yield ('kind%d_six%+d_issued%d' % (kind, offset, issued), kind,
                       SIX+offset, issued, 'near' if issued and offset <= 0 else 'ok')
        if kind != 5:
            yield 'air%d_short' % kind, kind, bits(.0625), False, 'ok'
    yield 'terrain_prev', 6, SIX-1, True, 'ec'
    yield 'terrain_at_six', 6, SIX, True, 'ok'
    yield 'terrain_next', 6, SIX+1, True, 'ok'
    yield 'terrain_without_query', 6, SIX, False, 'd'
    for mutation in ('id', 'distance', 'material'):
        yield 'mismatch_'+mutation, 5, SIX+1, True, 'ec'
    yield 'stale_D', 5, SIX+1, True, 'd'
    yield 'air_only', 2, SIX, False, 'coverage'


def outcome(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return 'ok'


def exercise(pair, hp, name, kind, word, issued, result, parent):
    # Non-city controls include a separate legal city pixel, so min_city=1
    # cannot accidentally explain a near-winner rejection.
    samples = [(kind, word, issued)]
    if kind != 5 and name != 'air_only':
        samples.insert(0, (5, bits(8.), False))
    w = len(samples)
    p = dict(width=w, height=1, camera=[1., 1., 2.], snapshot='g6',
             published={k:'g6' for k in hp.EFFECTS}, period=1, quality=1, serial=565,
             package='fixture', resources='data', weather=0, shot=4, nora=True,
             trace='t6', build=221, inputs_sha256='a'*64, city_triangles=45,
             terrain_triangles=23, vehicle_triangles=14, loaded_night=4,
             library=3, town=3, selection=[True, True, False, False])
    planes = {key:b''.join(ec(key, k, d) for k, d, _ in samples) for key in hp.KEYS}
    if name.startswith('mismatch_'):
        # Keep both arms internally legal. Change G's ID on E and C together,
        # change only a distance ULP, or change the material to another integer.
        flips = {'mismatch_id':(('G-E', 0), ('G-C', 0)),
                 'mismatch_distance':(('G-E', 4),), 'mismatch_material':(('G-C', 5),)}
        for key, off in flips[name]:
            blob = bytearray(planes[key])
            blob[off] ^= 1
            planes[key] = bytes(blob)
        for arm in ('A', 'G'):
            e, c = (struct.unpack('<II',planes[arm+'-'+k]) for k in ('E','C'))
            require(pair.inspect([e,e,c,c], (45,23,14))==5, 'bad mismatch control')
    raw = b''.join(receiver(k, t) for k, _, t in samples)

    def record(key, blob, hashes):
        return dict(plane=key, pose=p.copy(), variant='D' if key=='D' else 'GC3',
                    run='case-'+key, library_sha256=hashes['3'], town_sha256=hashes['3'],
                    payload_sha=sha256(blob).hexdigest())

    registry = hp.manifest()
    records = {k:record(k, v, registry[k]) for k, v in planes.items()}
    dr = record('D', raw, hp.receiver_manifest())
    if name == 'stale_D':
        dr['pose']['snapshot'] = 'old'
    data = [planes[key] for key in pair.PLANES]
    crc = [zlib.crc32(row) for row in data]
    limits = (45, 23, 14)

    def rows():
        files = [BytesIO(row + struct.pack('<I', c)) for row, c in zip(data, crc)]
        counts = pair.compare_rows(files, w, 1, crc, limits)
        require(counts[pair.KINDS[kind]] == 1, 'wrong G1 winner count')

    def compare():
        # Only dimensions are mocked. The pose, bytes, hashes and D chain go
        # through the frozen reader's actual comparison entry.
        with patch.dict(hp.SIZES, {1:(w, 1)}):
            r = hp.compare(planes, records, p, receiver=raw, receiver_record=dr, min_city=1)
        require(r['release'] is False and r['status']=='DIAGNOSTIC_ONLY'
                and r['city_on_target']==1, 'wrong diagnostic result')

    last = [struct.unpack_from('<II', row, 8*(w-1)) for row in data]
    errors = [outcome(lambda: pair.inspect(last, limits)), outcome(rows),
              outcome(lambda: list(hp._kinds(planes, p))), outcome(compare)]
    ec_ok = result != 'ec' and (parent or result != 'bias')
    d_ok = ec_ok and result not in ('d', 'coverage') and (parent or result != 'near')
    require([x=='ok' for x in errors] == [ec_ok, ec_ok, ec_ok, d_ok], (name, errors))
    if result == 'near' and not parent:
        require(errors[3].startswith(f'pixel {w-1}: terrain issued'), name)
    if result == 'bias' and not parent:
        require('city ID or reach' in errors[1] and 'invalid city' in errors[3], name)
    if result == 'coverage':
        require('insufficient city winners' in errors[3], name)
    return dict(name=name, kind=kind, primitive=13, distance_bits='%08x'%word,
                terrain_issued=issued, x=w-1, g1_ec=errors[1], g2_ec=errors[2], g2_d=errors[3],
                payload_sha256=sha256(b''.join(data)+raw).hexdigest())


def run(pair, hp, parent=False):
    digests = tuple(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (pair, hp))
    require((digests == PARENT) == parent, 'wrong comparator revision')
    require(bits(.11)==BIAS and value(BIAS)<.11 and bits(6.)==SIX, 'bad FP32 test constants')
    records = [exercise(pair, hp, *item, parent) for item in cases()]
    return dict(revision='R5' if parent else 'R6', comparator_sha256=digests,
                synthetic_only=True, min_city=1, cases=records)


def model():
    for word in (bits(.0625), BIAS-1, BIAS, BIAS+1):
        trial = lambda: scene(city=(value(word), 13, 65536), water=False)
        if word < BIAS:
            require(outcome(trial)=='returned city below FP32 bias', 'invalid city input')
        else:
            require(trial()[1]==('city/13',value(word)), 'legal endpoint dropped')
    # Counterfactual values bypass the model's bounds filter only in this
    # separate arithmetic witness. No statement about actual hardware returns.
    d, ry = f(7.), f(.03)
    exponent_sum = sum((bits(x)>>23)&255 for x in (d, ry))
    require(exponent_sum==250, 'wrong exponent stratum')
    tests = []
    hi = max(d, f(6.001))
    for t, expected in ((hi, False), (neighbor(hi,1), False), (2*hi, True), (12600., True)):
        rise = f(f(t)*ry)
        gate = rise > f(.26)   # py = 0, separate FP32 multiplication
        require(gate==expected, 'counterfactual gate')
        accepted = outcome(lambda: scene(city=(d,13,65536), terrain=t, ry=ry))
        require(accepted==('ok' if t<=hi else 'out-of-model return'), 'bounds filter')
        tests.append(dict(t=t, rise=rise, shore_pass=gate, scene_input=accepted))
    return dict(city_boundaries=4, water_only=True, d=d, ry=ry, py=0, exponent_sum=exponent_sum,
                upper_bound=hi, conditional_counterexamples=tests)


if __name__ == '__main__':
    sys.path[:0] = [str(ROOT/'G1'), str(ROOT/'G2')]
    import pair
    import hit_pair
    print(json.dumps(dict(run(pair, hit_pair), model=model()), indent=2))
