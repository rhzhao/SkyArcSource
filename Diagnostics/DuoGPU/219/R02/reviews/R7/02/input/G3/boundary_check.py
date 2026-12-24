"""Synthetic RG32 words only. No image files, device calls or renderer imports."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from unittest.mock import patch
import zlib

from author_fixtures import authors, manifest, sidecars, PLANES
from order_check import air_records, bits, f, neighbor, require, scene

ROOT = Path(__file__).resolve().parent
BIAS = 0x3de147ae
SIX = 0x40c00000
AIR = 0x3d0f5c29
REACH = 0x44898000
FAR = 0x4644e000


def value(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


def ec(key, kind, word):
    identity = key.endswith('-E')
    cookie = 0xe0000000 if identity else 0xc0000000
    if kind==0:
        return struct.pack('<II',cookie,0)
    material = {5: 65536., 6: 3.}.get(kind, 131072.)
    return struct.pack('<II', cookie | kind << 24 | 13, word if identity else bits(material))


def receiver(kind, issued, history=''):
    # Curtain 32, emitted city query. Independent encoding of D event bits.
    flags = [9, 10, 11]
    tag = 32
    if history=='lake':
        tag, kind, flags = 7, 6, [10, 11]
    if history=='wall':
        tag, flags = 4, [8, 9, 10, 11, 22]
    if history=='other':
        tag = 59
    if issued:
        flags.append(17)
    if kind == 5:
        flags += [12, 13, 15, 16, 20, 24]
    elif kind == 6:
        flags += [19, 20]
        if history in ('accepted','valid','lake','wall','other'):
            flags += [12, 13, 15, 24]
            if history!='valid':
                flags.append(16)
    else:
        flags += [18, 19]
    return struct.pack('<If', 0xd0000000 | tag | sum(1 << i for i in flags), .5)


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


    # Fixed expected answers, never an alternative payload reader.
    for k in (2,3,4):
        for key, word, expect in (
            ('short_01',bits(.01),'air_low'), ('bias_prev',AIR-1,'air_low'),
            ('bias',AIR,'ok'), ('bias_next',AIR+1,'ok'),
            ('far_prev',FAR-1,'ok'), ('far',FAR,'ok'), ('far_next',FAR+1,'ec')):
            yield f'air{k}_{key}',k,word,False,expect
    for key, word, history, expect in (
        ('six',SIX,'accepted','ok'), ('expanded',bits(6.0008),'accepted','ok'),
        ('prev',REACH-1,'accepted','ok'), ('at',REACH,'accepted','over_city'),
        ('next',REACH+1,'accepted','over_city'), ('far',bits(1200.),'accepted','over_city'),
        ('window_wall',REACH,'wall','over_city'), ('other_glass',REACH,'other','over_city'),
        ('valid_only',bits(1200.),'valid','ok'), ('no_city',bits(1200.),'','ok'),
        ('no_city_at',REACH,'','ok'), ('lake',bits(1200.),'lake','ok')):
        yield 'terrain_history_'+key,0 if history=='lake' else 6,word,True,expect,history
    for plane in PLANES:
        for issue in ('plane','source','payload','run','pose'):
            yield 'binding_'+plane+'_'+issue,5,SIX+1,True,'binding','',(plane,issue)


def outcome(fn):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return 'ok'


def exercise(pair, hp, name, kind, word, issued, result, history="", conflict=None):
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
    raw = b''.join(receiver(k, t, history if i==w-1 else '') for i,(k, _, t) in enumerate(samples))

    def record(key, blob, hashes):
        return dict(plane=key, pose=p.copy(), variant='D' if key=='D' else 'GC3',
                    run='case-'+key, library_sha256=hashes['3'], town_sha256=hashes['3'],
                    payload_sha=sha256(blob).hexdigest())

    registry = hp.manifest()
    records = {k:record(k, v, registry[k]) for k, v in planes.items()}
    dr = record('D', raw, hp.receiver_manifest())
    if name == 'stale_D':
        dr['pose']['snapshot'] = 'old'
    sources = {**records,'D':dr}
    if conflict:
        key, issue = conflict
        other = PLANES[(PLANES.index(key)+1)%len(PLANES)]
        if issue=='pose':
            sources[key]['pose']['snapshot']='stale'
        elif issue=='payload':
            sources[key]['payload_sha']='0'*64
        else:
            field = {'plane':'plane','run':'run','source':'library_sha256'}[issue]
            sources[key][field]=sources[other][field]
    data = [planes[key] for key in pair.PLANES]
    crc = [zlib.crc32(row) for row in data]
    limits = (45, 23, 14)

    def rows():
        files = [BytesIO(row + struct.pack('<I', c)) for row, c in zip(data, crc)]
        counts = pair.compare_rows(files, w, 1, crc, limits)
        if counts[pair.KINDS[kind]]!=1:
            raise AssertionError('wrong G1 winner count')

    def compare():
        # Only dimensions are mocked. The pose, bytes, hashes and D chain go
        # through the frozen reader's actual comparison entry.
        with patch.dict(hp.SIZES, {1:(w, 1)}):
            r = hp.compare(planes, records, p, receiver=raw, receiver_record=dr, min_city=1)
        if r['release'] is not False or r['status']!='DIAGNOSTIC_ONLY' or r['city_on_target']!=1:
            raise AssertionError('wrong diagnostic result')

    last = [struct.unpack_from('<II', row, 8*(w-1)) for row in data]
    d_word = struct.unpack_from('<I',raw,8*(w-1))[0]
    g1 = outcome(rows)
    require((outcome(lambda: pair.inspect(last,limits))=='ok')==(g1=='ok'), name)
    g2 = outcome(lambda: list(hp._kinds(planes,p)))
    five = outcome(compare)
    # G1's optional D is a word-only check. Never feed an untrusted D record,
    # or a water sample whose independent winner has no corresponding glass E.
    opt = None
    if not conflict and name!='stale_D' and history!='lake':
        opt = outcome(lambda: pair.inspect(last,limits,d_word))
    four_ok = result not in ('ec','bias','air_low')
    opt_ok = four_ok and result not in ('near','over_city','d')
    five_ok = opt_ok and result not in ('binding','coverage')
    expected = {'g1_ec':four_ok,'g2_ec':four_ok,'g2_five':five_ok}
    observed = {'g1_ec':g1,'g2_ec':g2,'g2_five':five}
    if opt is not None:
        expected['g1_optional_d']=opt_ok
        observed['g1_optional_d']=opt
    gaps = [k for k in expected if (observed[k]=='ok')!=expected[k]]
    # Never turn a known false acceptance into a success. Keep the observed
    # author result and the independent fixture expectation in separate fields.
    allowed = {'air_low':{'g1_ec','g1_optional_d'},
               'over_city':{'g1_optional_d','g2_five'}}.get(result,set())
    require(set(gaps)<=allowed, (name,observed,expected))
    if result=='near':
        require(five.startswith(f'pixel {w-1}: terrain issued'), name)
    if result=='bias':
        require('city ID or reach' in g1 and 'city distance below' in five, name)
    if result=='air_low':
        require('aircraft distance below' in five, name)
    if result=='coverage':
        require('insufficient city winners' in five, name)
    if result=='binding':
        key, issue = conflict
        reason = {'run':'reused capture', 'pose':'incomplete or stale publication'}.get(
            issue,'wrong source, pose, run or payload in '+key)
        require(five==reason, (name,five))
    row = dict(name=name,kind=kind,x=w-1,y=0,distance_bits='%08x'%last[0][1],
               d_bits='%08x'%d_word,expected_accept=expected,observed=observed,
               discrepancies=gaps,disposition='QUARANTINE' if gaps else 'FIXTURE_MATCH',
               payload_sha256=sha256(b''.join(data)+raw).hexdigest())
    if result in ('over_city','air_low') or history:
        row['sources']={k:{key:v[key] for key in ('run','library_sha256','town_sha256','payload_sha')}
                        for k,v in sources.items()}
        row['words']={k:planes[k][-8:].hex() for k in pair.PLANES}
        row['words']['D']=raw[-8:].hex()
        row['history']=history
    return row


def run(pair, hp, hashes):
    require(tuple(map(bits,(.11,.035,6.,1100.,12600.)))==(BIAS,AIR,SIX,REACH,FAR),
            'bad FP32 test constants')
    require((hp.CITY_MIN_BITS,hp.AIR_MIN_BITS)==(BIAS,AIR), 'author bias drift')
    prior = ROOT/'evidence/r6-payloads.sha256'
    require(sha256(prior.read_bytes()).hexdigest()=='ffff58a90fb02461e50772ef022e2b1b442a63f18b46023db76ae56f661e066a',
            'wrong parent inputs')
    records = [exercise(pair,hp,*item) for item in cases()]
    require(len({r['name'] for r in records})==len(records), 'duplicate case')
    require({r['name']:r['payload_sha256'] for r in records[:47]}==manifest(prior),
            'R6 input drift')
    blocked = [r['name'] for r in records if r['discrepancies']]
    require(len(records)==105,'missing control')
    return dict(revision='R7',author_revision='R6',author_hashes=hashes,
                synthetic_only=True,release=False,min_city=1,original_payloads=47,
                status='BLOCKED' if blocked else 'SYNTHETIC_ONLY',blocked=blocked,
                cases=records,sidecars=sidecars(pair))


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


def model_boundaries():
    # Independently exercise the original query order with a known bound.
    # No D payload alone gives the actual distance of a displaced city.
    for word in (AIR-1,AIR,AIR+1,FAR-1,FAR,FAR+1):
        result=outcome(lambda: scene(air=value(word),water=False))
        require((result=='ok')==(AIR<=word<=FAR), 'air envelope')
    require(outcome(lambda: air_records([(0.,value(AIR-1))]))=='bad local aircraft hit',
            'local bias')
    require(air_records([(0.,value(AIR))])==(0,value(AIR)), 'air endpoint')
    rows=[]
    for d,t,expect in ((6.0002,6.,True),(6.0002,6.0008,True),
                       (value(REACH-1),value(REACH-1),True),
                       (value(REACH-1),1100.,False),(value(REACH-1),value(REACH+1),False),
                       (1100.,1200.,True),(None,1200.,True)):
        city=None if d is None else (d,13,65536)
        def evaluate():
            return scene(city=city,water=False,reach=1100.,terrain=t)
        status=outcome(evaluate)
        require(status==('ok' if expect else 'out-of-model return'), (d,t,status))
        before=scene(city=city,water=False,reach=1100.)[0]
        if expect:
            require(evaluate()[1]==('terrain',f(t)), 'unexpected winner')
        rows.append(dict(city_input=d,retained=before,t=f(t),result=status))
    return rows


if __name__ == '__main__':
    require(sys.argv[1:] in ([],['--require-closed']), 'optional --require-closed only')
    result = run(*authors())
    result.update(model=model(),glass_queries=model_boundaries())
    if sys.argv[1:]:
        print(json.dumps({k:result[k] for k in ('status','release','blocked')},indent=2))
        sys.exit(2 if result['blocked'] else 0)
    print(json.dumps(result,indent=2))
