"""Extra per-pose diagnostic only, downstream of G1/M5 receipt, CRC and source checks.
No RGB proxy, no variant inference from quality, and no data from an older arm.
"""
from collections import Counter
from hashlib import sha256
from functools import lru_cache
from pathlib import Path
import json
import math
import re
import struct

KEYS = ('A-E', 'A-C', 'G-E', 'G-C')
EFFECTS = {'main', 'shadow', 'mirror', 'as', 'hit', 'geometry', 'materials', 'lights'}
SIZES = {1: (1536, 1081), 2: (2853, 2007)}
PIXEL = struct.Struct('<II')
# Positive finite FP32 words are ordered as unsigned integers. In particular
# the rounded 0.11f endpoint is below the Python binary64 literal 0.11.
CITY_MIN_BITS = 0x3de147ae  # reflectedHit rayBias = 0.11f
AIR_MIN_BITS = 0x3d0f5c29   # nonnegative start + airHit distance >= 0.035f
PLANES = '0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a'


def manifest():
    blob = Path(__file__).with_name('gc3.json').read_bytes()
    if sha256(blob).hexdigest() != PLANES:
        raise ValueError('GC3 plane registry drift')
    return json.loads(blob)


def night_library(libs):
    """Normalize the two independently sealed lab.libs loaded states."""
    try:
        full, town = (libs[k]['loaded'] for k in ('nocturnal', 'night'))
    except (KeyError, TypeError) as exc:
        raise ValueError('missing night loads') from exc
    if type(full) is not bool or type(town) is not bool or full == town:
        raise ValueError('ambiguous night loads')
    return 4 if full else 5


def verify_pose(p):
    sizes = ('city_triangles', 'terrain_triangles', 'vehicle_triangles')
    positive = ('width', 'height', 'serial', 'library', 'town', 'quality', 'build',
                'shot', 'loaded_night', *sizes)
    required = {'camera', 'snapshot', 'published', 'period', 'package', 'resources',
                'weather', 'nora', 'trace', 'selection', 'inputs_sha256', *positive}
    if type(p) is not dict or not required <= p.keys():
        raise ValueError('missing trusted pose data')
    for key in positive:
        if type(p[key]) is not int or p[key] <= 0:
            raise ValueError('invalid '+key)
    if max(p[k] for k in sizes) > 1 << 24 or p['build'] < 221:
        raise ValueError('invalid AS size or package build')
    if SIZES.get(p['quality']) != (p['width'], p['height']):
        raise ValueError('wrong quality or dimensions')
    camera = p['camera']
    if (type(camera) is not list or len(camera) != 3
            or any(type(x) not in (float, int) or not -math.inf < x < math.inf for x in camera)):
        raise ValueError('missing finite camera coordinates')
    pub = p['published']
    if (type(pub) is not dict or not EFFECTS <= pub.keys()
            or any(type(t) is not type(p['snapshot']) or t != p['snapshot'] for t in pub.values())
            or any(not ((type(p[k]) is str and p[k].strip()) or (type(p[k]) is int and p[k] > 0))
                   for k in ('snapshot','trace','package','resources'))
            or type(p['inputs_sha256']) is not str
            or not re.fullmatch('[0-9a-f]{64}', p['inputs_sha256'])):
        raise ValueError('incomplete or stale publication')
    period, shot = p['period'], p['shot']
    if (type(period) is not int or period not in range(4) or type(p['nora']) is not bool
            or type(p['weather']) is not int or p['weather'] != 0
            or (p['nora'] and (period > 1 or shot > 5))
            or (not p['nora'] and (shot > 56 or (shot-1)//14 != period))):
        raise ValueError('wrong capture mode, shot, weather or period')
    if p['nora']:
        canonical = (211,325,490,565,610)[shot-1]
        if p['serial'] != canonical and not (shot == 4 and 550 <= p['serial'] < 580):
            raise ValueError('wrong Nora serial or east window pose')
    s = p['selection']
    if type(s) is not list or len(s) != 4 or not all(type(x) is bool for x in s):
        raise ValueError('missing actual selection')
    day, clear, night, mixed = s
    lib = 4 if night else 3 if clear else 2 if day else 1
    if (p['loaded_night'] not in (4, 5)
            or (night and p['loaded_night'] != 4) or (mixed and p['loaded_night'] != 5)
            or (day and period not in (0,1))
            or (clear and not (day and period==1 and p['weather']==0))
            or ((night or mixed) and period!=3) or (night and mixed)
            or p['library']!=lib or p['town']!=(5 if mixed else lib)):
        raise ValueError('route does not match actual frame and town selectors')


# Frozen GP219 D receiver schema and event decoder. These two excerpts
# are identical to R4 input/G1/decode.py. Only the pixel flags are cached.
GROUPS = {
    'curtain': (32, 37, 63), 'window_wall': (1, 2, 4, 5), 'soft_sky_49': (49,),
    'window_3': (3,), 'kovik_59': (59,), 'procedural': (100,), 'terminal': (108,),
    'still_lake': (7,), 'district_river': (31,), 'sea': (118,),
    'flowing_inland': (119,), 'cascade': (120,), 'deck_excluded': (121,),
    'air_skin_excluded': (122,), 'other': (0,),
}
CODES = {code: group for group, codes in GROUPS.items() for code in codes}
EVENTS = {
    8:'outer_sky', 9:'facade_glass', 10:'emitted', 11:'city_issued',
    12:'city_first_hit', 13:'rechecked', 14:'changed_id', 15:'valid_surface',
    16:'accepted_city', 17:'terrain_issued', 18:'aircraft_hit',
    21:'coated', 22:'mask_gt_025', 23:'night_path',
}
WIN = ('miss', 'aircraft', 'city', 'terrain')

def check(ok, msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(maxsize=4096)
def classify(bits):
    tag = bits & 255
    check(bits >> 28 == 13 and tag in CODES, f'bad GP cookie or receiver {bits:#010x}')
    b = {name: (bits >> n) & 1 for n, name in EVENTS.items()}
    emit, issued, first, narrow, changed, valid, accepted, relief, aircraft = (
        b[k] for k in ('emitted', 'city_issued', 'city_first_hit', 'rechecked', 'changed_id',
                       'valid_surface', 'accepted_city', 'terrain_issued', 'aircraft_hit'))
    win = (bits >> 19) & 3
    count = (bits >> 24) & 15
    ok = (first == narrow and changed <= narrow <= issued <= emit
          and accepted <= valid <= first and relief <= emit and aircraft <= emit
          and (not count or narrow) and (not changed or count)
          and (win == 3 and relief or win == (2 if accepted else 1 if aircraft else 0))
          and (not emit or tag != 0)
          and (tag not in (0, 3, 49) or not emit)
          and (tag in (1,2,3,4,5) or not (b['coated'] or b['mask_gt_025'])))
    if b['night_path']:
        ok &= not (b['facade_glass'] or b['outer_sky'] or relief or aircraft)
        ok &= not emit or tag in (7,31,119,120)
    else:
        if tag in (32,37,63,59,108):
            ok &= bool(b['facade_glass'])
        elif tag in (1,2,3,4,5):
            ok &= bool(b['outer_sky'])
            ok &= not b['facade_glass'] or (not b['coated'] and b['mask_gt_025'] and tag != 3)
            ok &= not emit or bool(b['facade_glass'])
        elif tag == 49:
            ok &= bool(b['outer_sky']) and not b['facade_glass']
        else:
            ok &= not b['facade_glass']
        if tag not in (7,31,118,119,120):
            ok &= issued == emit
    if tag in (121,122):
        ok &= bits == (0xd0000000 | tag)
    if tag == 0:
        ok &= (bits & ~((1<<23) | 0xd0000000)) == 0
    check(ok, f'inconsistent GP event chain {bits:#010x}')
    b.update(visible=1, no_ray=1-emit, sky_only_49=int(tag == 49 and b['outer_sky']),
             nested_sky=b['outer_sky'] & b['facade_glass'],
             recheck_candidates_lower_bound=count, rechecks_ge_15=int(count == 15),
             city_displaced=int(accepted and win != 2), aircraft_displaced=int(aircraft and win != 1))
    if emit:
        b['winner_' + WIN[win]] = 1
    return tag, win, b


D_HASHES = 'e9d4165b6320356d30efe215fdbfb40b08f71500f79e54c7b6540242ad56c479'
D_PIXEL = struct.Struct('<If')
TARGET = frozenset(GROUPS['curtain'] + GROUPS['window_wall'])
OTHER_GLASS = frozenset((59, 100, 108))
GLASS = TARGET | OTHER_GLASS
D_WINNER = (0, 0, 1, 1, 1, 2, 3)


def receiver_manifest():
    blob = Path(__file__).with_name('receiver_hashes.json').read_bytes()
    if sha256(blob).hexdigest() != D_HASHES:
        raise ValueError('D source registry drift')
    return {key: item['on'] for key, item in json.loads(blob).items()}


def _capture(k, payload, r, expected, hashes, runs):
    if not isinstance(r, dict) or type(payload) is not bytes or type(r.get('run')) is not str:
        raise ValueError('invalid capture record, payload or run in '+k)
    verify_pose(r.get('pose'))
    if (r.get('pose')!=expected or r.get('plane')!=k or r.get('variant')!=('D' if k=='D' else 'GC3')
            or r.get('library_sha256')!=hashes[str(expected['library'])]
            or r.get('town_sha256')!=hashes[str(expected['town'])]
            or len(payload)!=expected['width']*expected['height']*8
            or r.get('payload_sha')!=sha256(payload).hexdigest()
            or not re.fullmatch('[A-Za-z0-9-]{1,48}',r['run'])):
        raise ValueError('wrong source, pose, run or payload in '+k)
    if r['run'] in runs:
        raise ValueError('reused capture')
    runs.add(r['run'])


def _ec_runs(planes, records, expected):
    if (not isinstance(planes, dict) or not isinstance(records, dict)
            or set(planes)!=set(KEYS) or set(records)!=set(KEYS)):
        raise ValueError('need A and GC3 identity and material planes')
    verify_pose(expected)
    hashes = manifest()
    runs = set()
    for k in KEYS:
        _capture(k, planes[k], records[k], expected, hashes[k], runs)
    return runs


def _winners(planes, expected):
    """Validate the raw words. Kind alone carries no receiver identity."""
    for pos,(ae,ac,ge,gc) in enumerate(zip(*(PIXEL.iter_unpack(planes[k]) for k in KEYS))):
        if ae!=ge or ac!=gc:
            raise ValueError(f'pixel {pos}: differing winner, ID, distance or material')
        e,d = ae
        c,m = ac
        kind = (e>>24)&15
        prim = e&0xffffff
        if e>>28!=14 or c>>28!=12 or e^c!=0x20000000 or kind>=7:
            raise ValueError(f'pixel {pos}: invalid or mispaired E/C')
        v,tag = struct.unpack('<ff',PIXEL.pack(d,m))
        if kind<2:
            if prim or d or m:
                raise ValueError(f'pixel {pos}: dirty no-ray or miss')
        elif not 0<v<=12600:
            raise ValueError(f'pixel {pos}: invalid winner distance')
        elif kind == 5 and d < CITY_MIN_BITS:
            raise ValueError(f'pixel {pos}: city distance below FP32 bias ({d:#010x})')
        elif 2 <= kind <= 4 and d < AIR_MIN_BITS:
            raise ValueError(f'pixel {pos}: aircraft distance below FP32 bias ({d:#010x})')
        elif kind==6:
            if prim>=expected['terrain_triangles'] or v<6 or tag not in (1.,2.,3.):
                raise ValueError(f'pixel {pos}: invalid terrain branch')
        elif (not 65536<=tag<1<<24 or not tag.is_integer()
                or (kind<5 and (int(tag)>>16!=2 or prim>=expected['vehicle_triangles']))
                or (kind==5 and (prim>=expected['city_triangles'] or v>=1100))):
            raise ValueError(f'pixel {pos}: invalid city or aircraft hit')
        yield kind, v


def _kinds(planes, expected):
    """Format-only projection retained for the R5 wire fixtures."""
    return (kind for kind, _ in _winners(planes, expected))


def _receiver_at(pos, receiver, kind, distance, period):
    bits, weight = D_PIXEL.unpack_from(receiver, pos * D_PIXEL.size)
    tag, win, flags = classify(bits)
    if not (0 <= weight <= 1) or (weight and not win):
        raise ValueError(f'pixel {pos}: invalid D weight')
    if flags['night_path'] and period != 3:
        raise ValueError(f'pixel {pos}: unexpected D night path')
    # D also observes lake/sea and other non-glass paths. Their winners
    # are unrelated to E/C and must never satisfy a glass observation.
    emitted = bool(flags['emitted'] and tag in GLASS)
    if emitted != bool(kind) or (emitted and win != D_WINNER[kind]):
        raise ValueError(f'pixel {pos}: receiver emission or winner disagrees with E/C')
    # For a surviving city or aircraft, E retains the distance that gated
    # reliefHit. A terrain winner instead stores its own returned t, which
    # may equal 6 even when the pre-query bound was strictly greater.
    if 2 <= kind <= 5 and flags['terrain_issued'] and distance <= 6.0:
        raise ValueError(f'pixel {pos}: terrain issued at retained distance <= 6 m')
    if emitted:
        # Procedural panes call city_reflection directly. Facades enter
        # through facade_glass. Only curtain and window-wall count below.
        marker = 'outer_sky' if tag == 100 else 'facade_glass'
        if flags['night_path'] or not flags[marker] or not flags['city_issued']:
            raise ValueError(f'pixel {pos}: incomplete glass receiver path')
        # Accepted city d < min(previous, reach) <= 1100. A later
        # terrain hit may exceed d at the short clamp, but even
        # max(d, 6.001f) is strictly below 1100. Only a glass D event
        # proves that the city actually won before terrain replaced it.
        if kind == 6 and flags['accepted_city'] and distance >= 1100.0:
            raise ValueError(f'pixel {pos}: terrain at or beyond 1100 m after accepted city')
    return tag, weight


class ReceiverError(ValueError):
    """First D conflict after the five source records passed validation."""
    def __init__(self, reason, pos, receiver, planes, expected, evidence):
        x, y = pos % expected['width'], pos // expected['width']
        bits, weight = PIXEL.unpack_from(receiver, pos * PIXEL.size)
        _, distance = PIXEL.unpack_from(planes['A-E'], pos * PIXEL.size)
        self.receipt = dict(status='INVALID_RECEIVER', release=False, reason=reason,
                            pixel=pos, x=x, y=y, d_bits=bits, weight_bits=weight,
                            distance_bits=distance, sources=evidence,
                            pose={k: expected[k] for k in ('snapshot','trace','build',
                                  'inputs_sha256','shot','serial','period','quality','nora')})
        super().__init__(f'{reason} (x={x}, y={y}, D={bits:#010x}, t={distance:#010x})')


class CoverageError(ValueError):
    """Well-formed observations that cannot establish city-on-glass coverage."""
    def __init__(self, receipt):
        self.receipt = receipt
        super().__init__('insufficient city winners on target glass')


def compare(planes, records, expected, *, receiver=None, receiver_record=None,
            min_city=1, allow_empty_night=False):
    """One pose only. D must be an independent run of the same published inputs."""
    if type(allow_empty_night) is not bool:
        raise ValueError('explicit boolean night policy required')
    if type(min_city) is not int or min_city < 1:
        raise ValueError('positive integer city minimum required')
    runs = _ec_runs(planes, records, expected)
    night = expected['period'] == 3
    if not night or receiver is not None or receiver_record is not None:
        _capture('D', receiver, receiver_record, expected, receiver_manifest(), runs)

    sources = dict(records)
    if receiver is not None:
        sources['D'] = receiver_record
    evidence = {k: {field: r[field] for field in ('plane','variant','run','library_sha256','town_sha256','payload_sha')}
                for k, r in sources.items()}
    counts = Counter()
    by_tag = Counter()
    positive = Counter()
    for pos, (kind, distance) in enumerate(_winners(planes, expected)):
        counts[kind] += 1
        if receiver is not None:
            try:
                tag, weight = _receiver_at(pos, receiver, kind, distance, expected['period'])
            except ValueError as exc:
                raise ReceiverError(str(exc), pos, receiver, planes, expected, evidence) from exc
            if kind == 5:
                by_tag[tag] += 1
                positive[tag] += int(weight > 0)
    qualified = sum(by_tag[k] for k in TARGET)
    receipt = dict(status='INSUFFICIENT_CITY_ON_GLASS', release=False,
                   kinds={k: counts[k] for k in range(7)}, city_by_receiver=dict(by_tag),
                   positive_city_by_receiver=dict(positive), min_city=min_city,
                   city_on_target=qualified, positive_on_target=sum(positive[k] for k in TARGET),
                   sources=evidence, build=expected['build'], trace=expected['trace'],
                   inputs_sha256=expected['inputs_sha256'],
                   snapshot=expected['snapshot'], serial=expected['serial'], shot=expected['shot'],
                   nora=expected['nora'], period=expected['period'], quality=expected['quality'])
    if night:
        if not (allow_empty_night and not expected['nora'] and expected['shot'] in (46,49)
                and counts[0] == expected['width'] * expected['height'] and counts[1] == 0):
            raise ValueError('only explicit all-no-ray fixed night controls 46/49')
        receipt['status'] = 'NIGHT_NEGATIVE_ONLY'
    elif counts[5] < min_city or qualified < min_city:
        raise CoverageError(receipt)
    else:
        receipt['status'] = 'DIAGNOSTIC_ONLY'
    return receipt
