"""R7 offline G2 boundaries. No secondary comparator or hardware substitute."""
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch as substitute
import json
import struct
import sys

import hit_pair
import patch
from distance_cases import case_for, four_words, word
from regression import d_pixel, sample

CURRENT = '0e55d8bd20e63940496f7871b98d2d07b79f2b9ed19b691d3ba15b8633aa3b3d'
PARENT = 'cdb20664812eb474b5cd22286f92fd95f0a8beeae9f9ae17beed04a0deb9aa0d'
ROLES = ('A-E', 'G-E', 'A-C', 'G-C', 'D')
GLASS = (32, 37, 63, 1, 2, 4, 5, 59, 100, 108)


def parent():
    path = patch.BASE / 'reviews/R6/02/input/G2/hit_pair.py'
    if sha256(path.read_bytes()).hexdigest() != PARENT:
        raise ValueError('unexpected R6 parent')
    spec = spec_from_file_location('g2_frozen_r6', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def poses():
    for quality in (1, 2):
        for period in (0, 1):
            lib = 2 + period
            yield dict(quality=quality, period=period, nora=False, shot=7+period*14,
                       library=lib, town=lib, selection=[True, bool(period), False, False])
            yield dict(quality=quality, period=period, nora=True, shot=4, serial=565,
                       library=1, town=1, selection=[False]*4)


def evaluate(module, case, error=None):
    p = case['expected']
    with substitute.dict(module.SIZES, {p['quality']: (p['width'], p['height'])}):
        try:
            receipt = module.compare(**case)
        except module.CoverageError as exc:
            raise AssertionError('control city pixel missing') from exc
        except ValueError as exc:
            if error is None or error not in str(exc):
                raise
            return exc
    assert error is None, ('unexpected acceptance', error)
    assert receipt['status'] == 'DIAGNOSTIC_ONLY' and receipt['release'] is False
    assert receipt['city_on_target'] == 1 and set(receipt['sources']) == set(ROLES)
    return receipt


def terrain(tag, state, t, pose):
    # Bits 15 and 16 are distinct. Never infer acceptance from valid material.
    case = case_for(6, t, True, pose)
    flags, weight = struct.unpack('<If', d_pixel(tag, 6))
    if state in ('valid', 'accepted'):
        flags |= (1 << 12) | (1 << 13) | (1 << 15) | (1 << 24)
    if state == 'accepted':
        flags |= 1 << 16
    raw = case['receiver'][:8] + struct.pack('<If', flags, weight)
    case['receiver'] = raw
    case['receiver_record']['payload_sha'] = sha256(raw).hexdigest()
    return case


def sources(case):
    return {**case['records'], 'D': case['receiver_record']}


def check_conflict(exc, case, offset):
    assert isinstance(exc, hit_pair.ReceiverError)
    r = exc.receipt
    assert r['release'] is False and r['status'] == 'INVALID_RECEIVER'
    assert (r['pixel'], r['x'], r['y']) == (offset, offset % 2, offset // 2)
    assert r['d_bits'] == struct.unpack_from('<I', case['receiver'], offset*8)[0]
    assert r['distance_bits'] == struct.unpack_from('<I', case['planes']['A-E'], offset*8+4)[0]
    assert r['pose']['inputs_sha256'] == case['expected']['inputs_sha256']
    assert set(r['sources']) == set(ROLES)
    for k, record in sources(case).items():
        assert r['sources'][k] == {name: v for name, v in record.items() if name != 'pose'}
    return r


def terrain_cases(old):
    reach = word(1100.)
    short = word(6.0008)
    d_city = word(6.0002)
    hi = max(d_city, word(6. + struct.unpack('<f', struct.pack('<I',word(.001)))[0]))
    assert word(6.) < d_city < short <= hi == word(6.001) < reach
    print(f'PASS short clamp d_city={d_city:#010x} t={short:#010x} hi={hi:#010x}')
    values = (word(6.), short, word(6.001), reach-1, reach, reach+1, word(1200.), word(12600.))
    n = rejected = 0
    for pose in poses():
        for tag in GLASS:
            for state in ('accepted', 'valid', 'absent'):
                for t in values:
                    case = terrain(tag, state, t, pose)
                    assert four_words(case)  # E/C alone can't see an earlier city.
                    if old:
                        evaluate(old, case)
                    bad = state == 'accepted' and t >= reach
                    res = evaluate(hit_pair, case, 'after accepted city' if bad else None)
                    if bad:
                        detail = check_conflict(res, case, 1)
                        rejected += 1
                        if n == 4:
                            print('FIRST', json.dumps(detail, sort_keys=True))
                    if n < len(values) * 3:
                        print('tag', tag, state, f't={t:#010x}', 'reject' if bad else 'pass-this-gate')
                    n += 1
    assert (n, rejected) == (1920, 320)
    print('PASS terrain', n, 'rejected', rejected, 'controls', n-rejected, 'R6_executed', bool(old))

    # Two bad pixels. Preserve first in row-major order, even with good coverage.
    case = terrain(32, 'accepted', reach, {})
    case['expected'].update(width=2, height=2)
    for k, r in sources(case).items():
        r['pose'] = case['expected'].copy()
        raw = case['receiver'] if k == 'D' else case['planes'][k]
        raw = raw[:8] + raw[:8] + raw[8:] + raw[8:]
        r['payload_sha'] = sha256(raw).hexdigest()
        if k == 'D':
            case['receiver'] = raw
        else:
            case['planes'][k] = raw
    check_conflict(evaluate(hit_pair, case, 'after accepted city'), case, 2)
    print('PASS first of two conflicts at x=0 y=1')
    for tag in (7, 31, 118, 119, 120):
        # A displaced city in water D has no matching glass ray or t in E/C.
        d = terrain(tag, 'accepted', word(1200.), {})['receiver'][8:]
        evaluate(hit_pair, sample([5,0], [d_pixel(32,5),d]))
    print('PASS 5 water D controls paired with E/C no-ray')


def aircraft_cases(old):
    lo, hi = word(.035), word(12600.)
    tests = ((word(.01), False), (lo-1, False), (lo, True), (lo+1, True),
             (word(1100.), True), (hi-1, True), (hi, True), (hi+1, False))
    n = bad = 0
    for pose in poses():
        for slot in (2,3,4):
            for t, ok in tests:
                case = case_for(slot, t, False, pose)
                assert four_words(case) == ok
                error = None if ok else ('aircraft distance below' if t < lo else 'invalid winner distance')
                for module in ([old,hit_pair] if old else [hit_pair]):
                    evaluate(module, case, error)
                if n < 8:
                    print(f'air t={t:#010x}', 'pass-this-gate' if ok else 'reject')
                bad += not ok
                n += 1
    assert (n, bad) == (192, 72)
    print('PASS 3 aircraft slots', n, 'rejected', bad, 'R6_executed', bool(old))


def binding_cases():
    n = 0
    for pose in poses():
        original = terrain(32, 'accepted', word(1100.)-1, pose)
        evaluate(hit_pair, original)
        for key in ROLES:
            for foreign in ROLES:
                if foreign == key:
                    continue
                # Identical E words on A/G cannot substitute for plane identity.
                for field in ('plane','library_sha256','town_sha256','run'):
                    damaged = deepcopy(original)
                    rec = sources(damaged)
                    rec[key][field] = rec[foreign][field]
                    evaluate(hit_pair, damaged, 'reused capture' if field=='run' else 'wrong source')
                    n += 1
            for field, value in [('payload_sha','f'*64),('variant','D' if key!='D' else 'GC3'),
                                 ('pose',dict(original['expected'],trace='foreign'))]:
                damaged = deepcopy(original)
                sources(damaged)[key][field] = value
                evaluate(hit_pair, damaged, 'wrong source')
                n += 1
    assert n == 760
    print('PASS five-plane normalized source substitutions rejected', n)


def vectors():
    # Cross-author data only. Compare E/C and E/C+D independently. No G1 copy.
    def emit(case, ec, joint):
        p = case['expected']
        assert four_words(case) is ec
        with substitute.dict(hit_pair.SIZES, {p['quality']: (p['width'], p['height'])}):
            try:
                result = hit_pair.compare(**case)
            except hit_pair.CoverageError:
                raise
            except ValueError:
                assert not joint
            else:
                assert joint and not result['release']
        yield dict(words=[list(struct.unpack('<II', case['planes'][k][-8:])) for k in ROLES[:4]],
                   limits=[p[k+'_triangles'] for k in ('city','terrain','vehicle')],
                   D=struct.unpack('<I',case['receiver'][-8:-4])[0], ec=ec, joint=joint)
    for kind in (2,3,4):
        for t in (word(.01),word(.035)-1,word(.035),word(.035)+1,word(12600.)-1,word(12600.),word(12600.)+1):
            ok = word(.035) <= t <= word(12600.)
            yield from emit(case_for(kind,t,False,{}),ok,ok)
    for kind in (2,3,4,5):
        for t in (word(6.)-1,word(6.),word(6.)+1):
            yield from emit(case_for(kind,t,True,{}),True,t>word(6.))
    for state in ('accepted','valid','absent'):
        for t in (word(6.),word(6.0008),word(1100.)-1,word(1100.),word(1100.)+1,word(1200.)):
            yield from emit(terrain(32,state,t,{}),True,state!='accepted' or t<word(1100.))


if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in ([],['--against-r6'],['--vectors']):
        raise SystemExit('enable assertions and use [--against-r6 | --vectors]')
    local = Path(__file__).with_name('hit_pair.py').resolve()
    assert Path(hit_pair.__file__).resolve() == local and sha256(local.read_bytes()).hexdigest() == CURRENT
    if sys.argv[1:] == ['--vectors']:
        print(json.dumps(dict(g2_sha256=CURRENT, order=ROLES, cases=list(vectors())), indent=2))
        raise SystemExit
    old = parent() if sys.argv[1:] else None
    print('G2', CURRENT, 'Python', sys.version.split()[0], 'fixed FP32 words')
    if old:
        print('R6', PARENT)
    terrain_cases(old)
    aircraft_cases(old)
    binding_cases()
    generated = list(vectors())
    assert len(generated) == 51
    print('PASS shared raw vectors', len(generated), 'E/C reject', sum(not v['ec'] for v in generated),
          'E/C+D reject', sum(not v['joint'] for v in generated))
