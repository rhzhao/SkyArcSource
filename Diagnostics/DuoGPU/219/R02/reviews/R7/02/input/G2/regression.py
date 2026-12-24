"""R4 raw diagnostics vs R5 glass evidence. Synthetic fixtures only."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from unittest.mock import patch as substitute
import struct
import sys
import check
import hit_pair
import patch


def parent():
    path = patch.BASE / 'reviews/R4/02/input/G2/hit_pair.py'
    if sha256(path.read_bytes()).hexdigest() != '38ca4e26f6e011b5a4afe9ad9c374f8a36636907b216d59ea093b4669982fb0d':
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
        if module is hit_pair:
            check.raw_observation(planes, records, pose, empty=True)
        else:
            module.compare(planes, records, pose, allow_empty_night=True)
    except ValueError as err:
        return 'reject '+str(err)
    return 'accept'


def original_cases(old):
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
            after = exercise(hit_pair, pose, kind, primitive)
            assert (after == 'accept') == ok, name
            if old:
                with substitute.dict(old.SIZES,{1:(1,1)}):
                    before = exercise(old, pose, kind, primitive)
                assert (before == 'accept') == ok, (name,before)
            print(name, 'R4-format=' + ('accept' if ok else 'reject'), 'R5-format='+after)


def d_pixel(tag, kind, weight=None):
    # Hand encoding independent of the decoder. D's winner only identifies
    # aircraft as a class; E/C must still agree on the exact slot and ID.
    bits = 0xd0000000 | tag
    if tag in (32,37,63,59,108):
        bits |= 1<<9
    elif tag in (1,2,4,5):
        bits |= (1<<8) | (1<<9) | (1<<22)
    elif tag in (100,49,3):
        bits |= 1<<8
    if kind:
        bits |= (1<<10) | (1<<11)
    if kind in (2,3,4):
        bits |= (1<<18) | (1<<19)
    if kind == 5:
        bits |= (1<<12) | (1<<13) | (1<<15) | (1<<16) | (2<<19) | (1<<24)
    if kind == 6:
        bits |= (1<<17) | (3<<19)
    if weight is None:
        weight = 0.5 if kind >= 2 else 0.
    return struct.pack('<If',bits,weight)


def ec_pixel(key, kind):
    identity = key.endswith('E')
    prefix = 0xe0000000 if identity else 0xc0000000
    primitive = 13 if kind >= 2 else 0
    distance = 0x40c00000 if kind >= 2 else 0
    material = {0:0,1:0,2:0x48000000,3:0x48000000,4:0x48000000,5:0x47800000,6:0x40400000}[kind]
    return struct.pack('<II', prefix | (kind << 24) | primitive, distance if identity else material)


def sample(kinds, pixels, **updates):
    p = dict(check.fixture(), width=len(kinds), town=3, library=3, selection=[True,True,False,False])
    p.update(updates)
    def record(key, payload, hashes):
        return dict(plane=key, pose=p.copy(), variant='D' if key=='D' else 'GC3',
                    run='case-'+key, library_sha256=hashes[str(p['library'])],
                    town_sha256=hashes[str(p['town'])], payload_sha=sha256(payload).hexdigest())
    registry = hit_pair.manifest()
    planes = {k:b''.join(ec_pixel(k,v) for v in kinds) for k in hit_pair.KEYS}
    records = {k:record(k,v,registry[k]) for k,v in planes.items()}
    raw = b''.join(pixels)
    return dict(planes=planes,records=records,expected=p,receiver=raw,
                receiver_record=record('D',raw,hit_pair.receiver_manifest()))


def compare(case, **extra):
    p=case['expected']
    with substitute.dict(hit_pair.SIZES,{p['quality']:(p['width'],1)}):
        return hit_pair.compare(**case, **extra)


def insufficient(case, minimum=1):
    try:
        compare(case, min_city=minimum)
    except hit_pair.CoverageError as exc:
        r=exc.receipt
        assert not r['release'] and r['status']=='INSUFFICIENT_CITY_ON_GLASS'
        assert r['city_on_target'] < minimum
        return r
    raise AssertionError('empty or insufficient sample accepted')


def gate_cases(old):
    for kind in (2,3,4,6):
        case = sample([kind],[d_pixel(32,kind)])
        if old:
            with substitute.dict(old.SIZES,{1:(1,1)}):
                assert old.compare(case['planes'],case['records'],case['expected']) == {kind:1}
        r=insufficient(case)
        assert r['kinds'][kind]==1 and r['kinds'][5]==0
        print('PASS R5 rejected pure kind',kind,'city=0', 'R4 accepted' if old else '')
    for kind in (0,1):
        insufficient(sample([kind],[d_pixel(32,kind)]))
    for tag in (32,37,63,1,2,4,5):
        for pose in ({},dict(nora=False,shot=21),dict(nora=False,period=0,shot=7,
                       library=2,town=2,selection=[True,False,False,False]),
                     dict(quality=2,library=1,town=1,selection=[False]*4)):
            r=compare(sample([5],[d_pixel(tag,5)],**pose))
            assert r['city_by_receiver']=={tag:1} and r['positive_on_target']==1
            assert r['status']=='DIAGNOSTIC_ONLY' and r['release'] is False
    for serial in (550,565,579):
        r=compare(sample([5],[d_pixel(32,5)],serial=serial))
        assert r['serial']==serial and set(r['sources'])==set(hit_pair.KEYS)|{'D'}
    for serial in (549,580):
        check.reject(compare,sample([5],[d_pixel(32,5)],serial=serial))
    for tag in (59,100,108):
        r=insufficient(sample([5],[d_pixel(tag,5)]))
        assert r['kinds'][5]==1 and r['city_by_receiver']=={tag:1}
    for tag in (7,31,118,119,120):
        # Match an actual D water winner with an E/C no-ray. Never count it.
        r=compare(sample([0,5],[d_pixel(tag,5),d_pixel(32,5)]))
        assert r['city_on_target']==1 and r['city_by_receiver']=={32:1}
        check.reject(compare,sample([5],[d_pixel(tag,5)]))
    for tag in (0,3,49,121,122):
        check.reject(compare,sample([5],[d_pixel(tag,0)]))
    # The two planes have the right histograms but disagree at both coordinates.
    check.reject(compare,sample([5,0],[d_pixel(32,0),d_pixel(37,5)]))
    check.reject(compare,sample([5,6],[d_pixel(32,6),d_pixel(32,5)]))
    # True city winners on non-target panes cannot fill the target quota.
    case=sample([5,2,6,5,5,0,1],[d_pixel(32,5),d_pixel(2,2),d_pixel(37,6),
               d_pixel(100,5),d_pixel(4,5,0.),d_pixel(49,0),d_pixel(63,1)])
    r=compare(case,min_city=2)
    assert r['kinds']=={0:1,1:1,2:1,3:0,4:0,5:3,6:1}
    assert r['city_on_target']==2 and r['positive_on_target']==1
    assert insufficient(case,3)['city_on_target']==2
    for minimum in (False,True,0,-1,1.0,'1',None):
        check.reject(compare,case,min_city=minimum)
    print('PASS 7 glass tags x Nora/21/07/q2, 3 auxiliary panes, water/sky exclusions, coordinate swaps')
    print('PASS mixed kinds',r['kinds'],'city by tag',r['city_by_receiver'],'target=2 positive=1 threshold 2 accepted, 3 rejected')


def negative_controls():
    case=sample([5],[d_pixel(32,5)])
    for name in ('receiver','receiver_record'):
        check.reject(compare,{k:v for k,v in case.items() if k!=name})
    check.reject(compare,{k:v for k,v in case.items() if not k.startswith('receiver')})
    record=case['receiver_record']
    for key in record:
        check.reject(compare,dict(case,receiver_record={k:v for k,v in record.items() if k!=key}))
    for changes in [dict(run='case-G-E'),dict(plane='A-C'),dict(variant='GC3'),
                    dict(library_sha256='0'*64),dict(town_sha256='0'*64),dict(payload_sha='0'*64)]:
        check.reject(compare,dict(case,receiver_record=dict(record,**changes)))
    for change in (dict(trace='t5'),dict(serial=564),dict(camera=[1.,1.,3.]),
                   dict(inputs_sha256='f'*64),dict(resources='another'),
                   dict(snapshot='next',published={k:'next' for k in hit_pair.EFFECTS})):
        check.reject(compare,dict(case,receiver_record=dict(record,pose=dict(case['expected'],**change))))
    check.reject(compare,dict(case,receiver=d_pixel(37,5)))
    for bad in (b'',case['receiver'][:-1],case['receiver']+b'\0',d_pixel(32,0),
                d_pixel(32,1),d_pixel(32,2),d_pixel(32,6)):
        check.reject(compare,sample([5],[bad]))
    for weight in (-1.,1.1,float('nan'),float('inf')):
        check.reject(compare,sample([5],[d_pixel(32,5,weight)]))
    for tag,flag in [(32,28),(32,9),(32,10),(32,11),(32,12),(32,13),(32,15),(32,16),
                     (32,23),(1,8),(1,22),(1,21)]:
        bits,weight=struct.unpack('<If',d_pixel(tag,5))
        check.reject(compare,sample([5],[struct.pack('<If',bits^(1<<flag),weight)]))
    for key,kind in [('G-E',6),('G-C',2)]:
        bad=sample([5],[d_pixel(32,5)])
        bad['planes'][key]=ec_pixel(key,kind)
        bad['records'][key]['payload_sha']=sha256(bad['planes'][key]).hexdigest()
        check.reject(compare,bad)
    for shot in (46,49):
        cfg=dict(period=3,nora=False,shot=shot,library=4,town=4,selection=[False,False,True,False])
        clean=sample([0],[d_pixel(0,0)],**cfg)
        check.reject(compare,clean)
        r=compare(clean,allow_empty_night=True)
        assert r['status']=='NIGHT_NEGATIVE_ONLY' and r['city_on_target']==0 and not r['release']
        for kind in (1,2,5,6):
            check.reject(compare,sample([kind],[d_pixel(32,kind)],**cfg),allow_empty_night=True)
    print('PASS Nora east serial 550/565/579, adjacent 549/580 rejected, five receipt sources')
    print('PASS D independent run/source, pose, publication, payload hash, length, flags, finite weights, E/C mismatch, night controls')


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--against-r4']):
        raise SystemExit('optional argument --against-r4')
    old=parent() if sys.argv[1:] else None
    original_cases(old)
    gate_cases(old)
    negative_controls()
