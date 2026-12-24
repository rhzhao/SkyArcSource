"""R6 N02-R5-01. Synthetic raw E/C and D only, no intersection simulation."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import struct
import sys
from unittest.mock import patch as substitute

import audit
import hit_pair
import pair_words
import patch
from regression import d_pixel, sample


def word(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def parent():
    path = patch.BASE / 'reviews/R5/02/input/G2/hit_pair.py'
    if sha256(path.read_bytes()).hexdigest() != 'b3ff627f82d3b1e2d15bc9dc2e50f56c60d2bb34118f77d6d2d133053e76ef95':
        raise ValueError('unexpected R5 parent')
    spec = spec_from_file_location('g2_frozen_r5', path)
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    return old


def case_for(kind, distance, issued, pose):
    # Keep one independent city pixel ahead of every non-city witness. This
    # prevents a coverage error from hiding a bad aircraft or terrain record.
    prefix = [] if kind == 5 else [5]
    flags, weight = struct.unpack('<If', d_pixel(32, kind))
    if issued:
        flags |= 1 << 17
    if kind == 6:
        # A formerly accepted city was displaced by terrain. Its retained
        # distance cannot be recovered from the final terrain t.
        flags |= (1<<12) | (1<<13) | (1<<15) | (1<<16) | (1<<24)
    pixels = [d_pixel(37, 5)] * len(prefix) + [struct.pack('<If', flags, weight)]
    case = sample(prefix+[kind], pixels, **pose)
    for key in ('A-E','G-E'):
        payload = case['planes'][key][:-4] + struct.pack('<I', distance)
        case['planes'][key] = payload
        case['records'][key]['payload_sha'] = sha256(payload).hexdigest()
    return case


def result(module, case):
    p = case['expected']
    with substitute.dict(module.SIZES,{p['quality']:(p['width'],1)}):
        try:
            r = module.compare(**case)
        except module.CoverageError as exc:
            raise AssertionError('test witness lost its control city pixel') from exc
        except ValueError as exc:
            return str(exc)
    assert r['status']=='DIAGNOSTIC_ONLY' and not r['release'] and r['city_on_target']==1
    return 'accept'


def four_words(case):
    # G1 reads A-E, G-E, A-C, G-C. D is intentionally absent at this layer.
    words = [struct.unpack('<II',case['planes'][k][-8:]) for k in ('A-E','G-E','A-C','G-C')]
    p=case['expected']
    try:
        kind = pair_words.inspect(words, (p['city_triangles'],p['terrain_triangles'],p['vehicle_triangles']))
    except ValueError:
        return False
    assert kind == (words[0][0] >> 24) & 15
    return True


def replay_city(distance):
    # An independent raw city recheck has no scene-ray acceptance or reach test.
    raw = audit.ROW.pack(13,distance,audit.MISS,0,13,distance,word(65536),0,17,17,211,45)
    ref = bytes(16) + raw[16:]
    try:
        observed = audit.audit(raw,ref,45,trace_gen=17,frame=211,count=1)
    except ValueError:
        return False
    return observed['hits']==1


def witnesses():
    # Expected status for R5, for R6's independent E/C word check, and for
    # R6 E/C+D. The floats used to generate inputs are rounded once to f32.
    city, air, six, reach = map(word,(.11,.035,6.,1100.))
    for d in (word(.0625),city-1):
        yield 5,d,False,True,False,'city distance below'
    for d in (city,city+1,reach-1):
        yield 5,d,False,True,True,'accept'
    for d in (reach,reach+1):
        yield 5,d,False,False,False,'invalid city or aircraft hit'
    for d in (0,0x80000000,0x7f800000,0x7fc00001,word(-.0625)):
        yield 5,d,False,False,False,'invalid winner distance'
    for kind in (2,3,4):
        yield kind,air-1,False,True,False,'aircraft distance below'
        for d in (air,air+1,word(.0625)):
            yield kind,d,False,True,True,'accept'
    for kind in (2,3,4,5):
        for d in (six-1,six,six+1):
            yield kind,d,False,True,True,'accept'
            yield kind,d,True,True,True,'terrain issued' if d<=six else 'accept'
    yield 6,six-1,True,False,False,'invalid terrain branch'
    for d in (six,six+1,word(6.001)):
        yield 6,d,True,True,True,'accept'
    # A miss stores zero but the retained pre-terrain bound was 12600.
    yield 1,0,True,True,True,'accept'


def main(old):
    if not __debug__:
        raise ValueError('run with assertions enabled')
    print('Python',sys.version.split()[0], 'deterministic boundary words, no sampling')
    for f in ('distance_cases.py','hit_pair.py','pair_words.py','regression.py'):
        print(f, sha256(Path(__file__).with_name(f).read_bytes()).hexdigest())
    assert hit_pair.CITY_MIN_BITS == word(.11) and hit_pair.AIR_MIN_BITS == word(.035)
    assert pair_words.value(word(.11)) < .11
    for d,ok in [(word(.0625),False),(word(.11)-1,False),(word(.11),True),(word(.11)+1,True)]:
        assert replay_city(d)==ok
    print('PASS raw replay audit agrees on 0.0625 and FP32(0.11) -1/0/+1 ULP')
    poses = [
        dict(nora=False,shot=21), # q1 clear dusk
        dict(nora=False,shot=7,period=0,library=2,town=2,selection=[True,False,False,False]),
        dict(quality=2,period=0,library=1,town=1,selection=[False]*4),
        dict(quality=2,period=1,library=1,town=1,selection=[False]*4),
    ]
    total = rejected = changes = 0
    for kind,d,issued,before,ec,expected in witnesses():
        for i,pose in enumerate(poses):
            case=case_for(kind,d,issued,pose)
            if old is not None:
                prior = result(old,case)
                assert (prior=='accept') == before,(kind,d,issued,prior)
            assert four_words(case) == ec,(kind,d,issued)
            actual=result(hit_pair,case)
            if expected=='accept':
                assert actual=='accept',(kind,d,issued,actual)
            else:
                assert expected in actual,(kind,d,issued,expected,actual)
                assert actual.startswith('pixel '+('0' if kind==5 else '1')+':'),actual
            total+=1
            rejected+=actual!='accept'
            changes+=before and actual!='accept'
            if i==0:
                print(f'kind={kind} d=0x{d:08x} terrain_issued={int(issued)}',
                      ('R5=' if old else 'R5_expected=')+('accept' if before else 'reject'),
                      'EC='+('accept' if ec else 'reject'),'R6='+actual)
    print('PASS 4 poses (07, 21, Nora-04 day/dusk), total',total,'rejected',rejected,
          'new rejections',changes,'parent_executed',old is not None)


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--against-r5']):
        raise SystemExit('optional argument --against-r5')
    main(parent() if sys.argv[1:] else None)
