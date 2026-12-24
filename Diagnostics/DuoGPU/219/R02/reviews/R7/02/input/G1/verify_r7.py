"""R7 CPU witnesses. No command execution, no actual images or device captures."""
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from unittest.mock import patch as mock
import zlib

import decode
import pair
from verify import HERE, sample_meta, require, word, payload, rejects

PLANES=('A-E','G-E','A-C','G-C','D')
LIMITS=(10,6,5)
AIR=0x3d0f5c29
TOP=0x44898000


def bits(n):
    return struct.unpack('<I',struct.pack('<f',n))[0]


def fail_with(action,*fragments):
    try:
        action()
    except ValueError as exc:
        require(all(f in str(exc) for f in fragments),'unexpected rejection '+str(exc))
        return
    raise AssertionError('invalid evidence accepted')


def static():
    require(bits(.035)==AIR==pair.AIR_BIAS_WORD and bits(1100.)==TOP==pair.CITY_LIMIT_WORD,'endpoint word')
    registry=json.loads((HERE/'gc3_deltas.json').read_text())
    calls=('float start_1 = metal::max(0.0, center_4 - 15.0);',
           'if (span_2 <= 0.035)', 'r, span_2, 0.035, nativeVehicle);','float d_9 = start_1 + _e87.x;')
    for lib,source in decode.manifest('D').items():
        raw=(Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1')/
             (source['lib']+'.metal')).read_bytes()
        require(hashlib.sha256(raw).hexdigest()==source['source'],'frozen A1 drift')
        text=raw.decode()
        air=text.split('metal::float2 airHit(',1)[1].split('\n}',1)[0]
        relief=text.split('metal::float2 reliefHit(',1)[1].split('\n}',1)[0]
        require(all(anchor in air for anchor in ('r.min_distance = rayBias;',
                'metal::max(rayBound, rayBias + 0.001f)','tracer.intersect(r, nativeVehicle)',
                'return metal::float2(hit.distance, float(hit.primitive_id));')),'airHit interval')
        require('metal::max(rayBound_4, rayBias_4 + 0.001f)' in relief,'relief expansion')
        require(all(anchor in text for anchor in (*calls,'metal::mix(500.0, 1100.0,',
                '_e43.d < limit_6','_e65 > 6.0','_e70, 6.0, nativeRelief)')),'scene gate')
        for plane in PLANES[:4]:
            key=registry['edits'][plane][lib][0][2]
            fragment=registry['lines'][key]
            require(hashlib.sha256(fragment.encode()).hexdigest()==key and
                    all(t in fragment for t in (*calls,'> as_type<uint>(12600.0f)')),
                    'probe airHit distance contract')
    active=pair.comparator_hashes()
    pinned={name:d for d,name in (row.split() for row in (HERE/'comparators.sha256').read_text().splitlines())}
    require(all(active[k]==pinned[k] for k in active),'not the G1 comparator')
    with mock.object(decode,'__file__',str(HERE/'pair.py')):
        fail_with(pair.comparator_hashes,'unexpected decoder version')
    print('STATIC 5 pinned A1 airHit/reliefHit & 20 archived E/C call sites, decoder drift rejected',active)


def ec(kind,d):
    index=(kind<<24)|(1 if kind>1 else 0)
    mat=bits(1. if kind==6 else 131073.) if kind>1 else 0
    return [(0xe0000000|index,d)]*2+[(0xc0000000|index,mat)]*2


def glass(tag=32,accepted=True,valid=True,win=3,weight=.375):
    flags={10,11}
    flags.update({8,9,22} if tag in (1,2,4,5) else {8} if tag==100 else {9})
    if valid:
        flags.update({12,13,15})
    if accepted:
        flags.add(16)
    if win==3:
        flags.add(17)
    if win==1:
        flags.add(18)
    return word(tag,*flags,win=win,n=int(valid),weight=weight)


def rows(kind,d,receiver,first=None):
    # Preserve an independent primary-class city at x=0 so coverage never
    # hides a bad word at x=1. Each stream has a matching receipt and CRC.
    a=ec(5,bits(12.))
    b=ec(kind,d)
    result=[struct.pack('<IIII',*x,*y) for x,y in zip(a,b)]
    return result+[(glass(37,win=2) if first is None else first)+receiver]


def scan(data,period=1):
    return pair.compare_rows([io.BytesIO(payload(row)) for row in data],2,1,
                             [zlib.crc32(row) for row in data],LIMITS,period=period)


def intervals():
    for k in (2,3,4):
        plane=glass(32,False,False,1)
        for n in (4,5):
            for d in (bits(.01),AIR-1):
                fail_with(lambda:scan(rows(k,d,plane)[:n]),'x=1, y=0','aircraft distance below')
            for d in (AIR,AIR+1,bits(12600.)-1,bits(12600.)):
                require(scan(rows(k,d,plane)[:n])[pair.KINDS[k]]==1,'aircraft endpoint')
            for d in (bits(12600.)+1,0,0x80000000,0x7f800000,0x7fc00001):
                fail_with(lambda:scan(rows(k,d,plane)[:n]),'invalid winner distance')
    print('CPU 3 aircraft parts x 4/5 planes, 0.01 and 0x3d0f5c28 rejected, bias/next and 12600 retained, above and nonfinite rejected')
    for tag in (32,37,63,1,2,4,5,59,100,108):
        plane=glass(tag)
        raw=struct.unpack_from('<I',plane)[0]
        for d in (TOP,TOP+1,bits(1200.),bits(12600.)):
            data=rows(6,d,plane)
            require(scan(data[:4])['terrain']==1,'four planes inferred a previous city')
            fail_with(lambda:scan(data),'x=1, y=0','terrain after accepted city',f'D={raw:#010x}',f't={d:#010x}')
            fail_with(lambda:pair.inspect(ec(6,d),LIMITS,raw),'terrain after accepted city')
        for d in (bits(6.),bits(6.0008),bits(6.001),TOP-1):
            require(scan(rows(6,d,plane))['terrain']==1,'legal relief distance lost')
        for valid in (False,True):
            require(scan(rows(6,bits(1200.),glass(tag,False,valid)))['terrain']==1,'unaccepted city constrained terrain')
    require(6 < pair.value(bits(6.0002)) < pair.value(bits(6.0008)) < pair.value(bits(6.001)),'short expansion witness')
    water=word(7,8,10,11,12,13,15,16,17,win=3,n=1,weight=.25)
    require(scan(rows(0,0,water))['no_ray']==1,'unrelated water rejected')
    fail_with(lambda:scan(rows(6,bits(1200.),water)),'glass emission differs')
    fail_with(lambda:scan(rows(6,TOP,glass(100))[:4]+[glass(37,win=2)+word(100,10,11,12,13,15,16,17,win=3)]),
              'missing D glass path')
    for t in (59,100,108):
        fail_with(lambda:scan(rows(6,bits(9.),glass(),glass(t,win=2))),'zero city winners on target')
    fail_with(lambda:scan(rows(6,bits(9.),glass(weight=float('nan')))),'invalid D weight')
    fail_with(lambda:scan(rows(6,bits(9.),glass(win=2))),'inconsistent D winner')
    fail_with(lambda:scan(rows(6,bits(9.),glass()),None),'missing D period')
    print('CPU 10 glass tags x accepted/valid-only/no city, t=6, short expansion 6.0002->6.0008, 1100 prev/pass exact+next/reject, 1200 without acceptance OK')
    print('CPU water on no-ray retained, water-as-glass, missing marker, non-target-only, NaN, wrong winner or missing period rejected')


def write_set(folder,q,data):
    paths=[]
    for plane,raw in zip(PLANES,data):
        source,m,line,tables,texts=sample_meta(plane,1,q,3 if q==1 else 1,True)
        root=folder/m['run']
        p=root/'data'/'warmup'/source.name
        p.parent.mkdir(parents=True,exist_ok=True)
        rec=texts[source.with_suffix('.gp219.json')]
        rec.update(capture_rev=5,failure_code=0,failure_reason='OK',payload_crc32=zlib.crc32(raw))
        args=['--quality',str(q),'--duo','photos','--run',m['run'],'--experiment219','GP','--only-shot','21']
        if plane!='D':
            args.extend(['--gp219-plane',plane])
        launch=dict(mode='photos',run=m['run'],arm='GP',build=9999,quality=q,period=1,ids=['21'],args=args)
        (root/'run.json').write_text(json.dumps(launch))
        for name in ('flight.csv','route218.csv'):
            row=tables[source.parent/name][0]
            with (p.parent/name).open('w',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
        p.write_bytes(line+payload(raw))
        p.with_suffix('.gp219.json').write_text(json.dumps(rec))
        # Only the PNG signature and extent prefix are consumed in validate().
        p.with_suffix('.png').write_bytes(b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II',*decode.SIZES[2]))
        paths.append(p)
    return paths


def binding():
    for quality in (1,2):
        with TemporaryDirectory(dir=HERE/'tmp') as tmp,mock.dict(decode.SIZES,{quality:(2,1)}):
            folder=Path(tmp)
            paths=write_set(folder,quality,rows(6,TOP-1,glass()))
            read=lambda:pair.compare(paths,'GC3')
            report=read()
            require(report['receiver_bound'] and not report['receiver_verified'] and
                    report['city_by_receiver']=={37:1} and len(set(report['runs']))==5 and
                    tuple(r['plane'] for r in report['planes'])==PLANES,'wrong binding')
            four=pair.compare(paths[:4],'GC3')
            require(not four['receiver_bound'] and four['city_by_receiver'] is None,'four attributed D')
            with mock.object(sys,'argv',['pair.py','--variant','GC3',*map(str,paths[:4]),'--receiver',str(paths[-1])]),redirect_stdout(io.StringIO()) as out:
                pair.main()
                require(json.loads(out.getvalue())[0]['receiver_bound'],'CLI lost fifth plane')
            for i in range(4):
                swap=paths.copy()
                swap[i],swap[-1]=swap[-1],swap[i]
                fail_with(lambda:pair.compare(swap,'GC3'),'not the expected GP plane')
            d=paths[-1]
            raw=d.read_bytes()
            d.write_bytes(raw[:-1])
            fail_with(read,'truncated footer')
            d.write_bytes(raw+bytes(1))
            fail_with(read,'truncated footer')
            d.write_bytes(raw)
            receipt=d.with_suffix('.gp219.json')
            launch=d.parents[2]/'run.json'
            for file,key,value,reason in ((launch,'build',9998,'generation mismatch'),
                                          (launch,'ids',['22'],'conflicting capture plan'),
                                          (receipt,'plane','A-E','mismatched GP receipt'),
                                          (receipt,'payload_crc32',0,'mixed receipt CRC')):
                original=file.read_text()
                file.write_text(json.dumps(dict(json.loads(original),**{key:value})))
                fail_with(read,reason)
                file.write_text(original)
            original=receipt.read_text()
            changed=json.loads(original)
            changed['inputs']['sources']['installed']['serial']+=1
            receipt.write_text(json.dumps(changed))
            fail_with(read,'generation mismatch')
            receipt.write_text(original)
            for t in (TOP,TOP+1):
                write_set(folder,quality,rows(6,t,glass()))
                fail_with(read,'x=1, y=0','terrain after accepted city',f't={t:#010x}',"('D', 'fixture-D'")
            reject=d.with_suffix('.gp219.failure.json')
            record=dict(schema='GP219-REJECT-R5',accepted=False,samples=0,failure_code=1,
                        failure_reason='UnmeasuredWriter',run='fixture-D',plane='A-E',
                        shot=21,serial=1,period=1,cold=True,nora=False)
            reject.write_text(json.dumps(record))
            fail_with(read,'invalid GP rejection source')
            reject.write_text(json.dumps(dict(record,plane='D')))
            fail_with(read,'GP219 failure 1 UnmeasuredWriter','plane=D')
            print('CPU full offline paths, q',quality,'2x1 synthetic five distinct receipts + CLI, D swap/CRC/tail/plan/build/generation/plane/sidecar and high-t rejected')


if __name__=='__main__':
    static()
    intervals()
    binding()
