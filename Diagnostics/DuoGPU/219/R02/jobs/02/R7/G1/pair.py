"""Cross-check A-E, G-E, A-C and G-C with optional independent D at identical GP219 coordinates.
Diagnostic input agreement is not a substitute for independent publish records.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

import decode
from decode import check

DECODER_SHA256='5e53a66cfeadb429033dfd83ca215a758057d945c119559238e7c85d27bd9790'
AIR_BIAS_WORD=0x3d0f5c29  # FP32(0.035), airHit minimum plus nonnegative start
CITY_LIMIT_WORD=0x44898000  # 1100.0f
TARGET=frozenset(decode.GROUPS['curtain']+decode.GROUPS['window_wall'])
GLASS=TARGET | {59,100,108}
CITY_BIAS_WORD=struct.unpack('<I',struct.pack('<f',0.11))[0]
PLANES=('A-E','G-E','A-C','G-C')
KINDS=('no_ray','miss','air_0','air_1','air_2','city','terrain')


def comparator_hashes():
    loaded={name:hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for name,path in (('pair.py',__file__),('decode.py',decode.__file__))}
    check(loaded['decode.py']==DECODER_SHA256,'unexpected decoder version')
    return loaded


def value(bits):
    return struct.unpack('<f',struct.pack('<I',bits))[0]


def bounds(limits):
    check(type(limits) in (tuple,list) and len(limits)==3 and
          all(type(n) is int and 0<n<=1<<24 for n in limits),'missing or invalid AS limits')


def inspect(words,limits,receiver_bits=None):
    """Optional same-pixel D cross-check for offline callers. No run qualification."""
    bounds(limits)
    kind=_inspect(words,limits)
    if receiver_bits is not None:
        _receiver(kind,words[0][1],receiver_bits)
    return kind


def _receiver(kind,d,bits,weight=0.,period=None):
    """Apply scene-ray bounds only to the D path observed by the E/C glass probes."""
    check(type(bits) is int and 0<=bits<=0xffffffff,'invalid D word')
    tag,win,events=decode.classify(bits)
    check(0<=weight<=1 and (not weight or win),'invalid D weight')
    check(not events['night_path'] or period in (None,3),'unexpected D night path')
    emitted=bool(tag in GLASS and events['emitted'])
    check(emitted==bool(kind),'D glass emission differs from E/C')
    if not emitted:
        return tag
    marker='outer_sky' if tag==100 else 'facade_glass'
    check(events[marker] and events['city_issued'] and not events['night_path'],
          'missing D glass path')
    check(win==(0,0,1,1,1,2,3)[kind],'inconsistent D winner')
    if 2<=kind<=5 and events['terrain_issued']:
        check(value(d)>6.,'terrain issued behind near aircraft or city')
    # The overwritten city was strictly nearer than 1100. Even the short
    # max(bound,6.001f) expansion cannot make 1100 a valid relief distance.
    if kind==6 and events['accepted_city']:
        check(d<CITY_LIMIT_WORD,
              f'terrain after accepted city at or above 1100 m: D={bits:#010x} t={d:#010x}')
    return tag


def _inspect(words,limits):
    """Use raw words, preserving every integer bit and both FP32 encodings."""
    (ae,d),(ge,gd),(ac,m),(gc,gm)=words
    if ae>>28!=14 or ge>>28!=14 or ac>>28!=12 or gc>>28!=12:
        raise ValueError('wrong payload cookie')
    if ae!=ge or ac!=gc or ae^ac!=0x20000000:
        raise ValueError('receiver, winner or primitive mismatch')
    if gd!=d or gm!=m:
        raise ValueError('distance or material bits differ')
    kind=(ae>>24)&15
    if kind>=7:
        raise ValueError('overflow, non-glass or invalid winner')
    if kind<=1:
        if ae&0xffffff or d or m:
            raise ValueError('dirty no-ray/miss')
    else:
        v,tag=value(d),value(m)
        primitive=ae&0xffffff
        if not 0<v<=12600:
            raise ValueError('invalid winner distance')
        if kind==6:
            if primitive>=limits[1] or v<6 or tag not in (1.,2.,3.):
                raise ValueError('terrain ID, distance or branch out of range')
        else:
            if not (65536<=tag<2**24 and tag.is_integer()):
                raise ValueError('invalid packed surface')
            if kind==5 and (primitive>=limits[0] or d<CITY_BIAS_WORD or d>=CITY_LIMIT_WORD):
                raise ValueError('city ID or reach out of range')
            if kind<5 and d<AIR_BIAS_WORD:
                raise ValueError(f'aircraft distance below FP32 bias ({d:#010x})')
            if kind<5 and (int(tag)>>16!=2 or primitive>=limits[2]):
                raise ValueError('invalid aircraft primitive or finish')
    return kind


def compare_rows(files,w,h,checksums,limits,*,period=None):
    hits,_=_scan(files,w,h,checksums,limits,period)
    return hits


def _scan(files,w,h,checksums,limits,period):
    bounds(limits)
    n=len(files)
    check(n in (4,5) and len(checksums)==n and all(type(x) is int and x>0 for x in (w,h)),
          'missing planes or zero extent')
    if n==5:
        check(type(period) is int and period in range(4),'missing D period')
    crc=[0]*n
    cases=Counter()
    cities=Counter()
    for y in range(h):
        rows=[f.read(w*8) for f in files]
        check(all(len(row)==w*8 for row in rows),f'truncated row {y}')
        crc=[zlib.crc32(row,c) for row,c in zip(rows,crc)]
        for x, words in enumerate(zip(*(struct.iter_unpack('<II',r) for r in rows[:4]))):
            try:
                kind=_inspect(words,limits)
                if n==5:
                    bits,weight=struct.unpack_from('<If',rows[4],x*8)
                    tag=_receiver(kind,words[0][1],bits,weight,period)
                    if kind==5:
                        cities[tag]+=1
                cases[kind]+=1
            except ValueError as exc:
                raise ValueError(f'x={x}, y={y}: {exc}, {words}') from exc
    check(crc==checksums and all(f.read(5)==struct.pack('<I',c) for f,c in zip(files,crc)),
          'truncated footer, trailing bytes or mixed receipt CRC')
    if n==5 and period!=3:
        check(any(cities[t] for t in TARGET),'zero city winners on target glass')
    return {name:cases[i] for i,name in enumerate(KINDS)},dict(cities)


def identity(path,meta):
    base=path.parent.parent if path.parent.name in ('warmup','GP-East') else path.parent
    folder=path.parent if meta['cold'] else base
    f=decode.read_csv(folder/'flight.csv')[meta['serial']-1]
    camera=[f[k] for k in 'id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()]
    if meta['nora']:
        n=decode.read_csv(base/'nora.csv')[meta['serial']-1]
        camera += [n[k] for k in 'cx cy cz gear shot aircraft throttle planar'.split()]
        launch=json.loads((base/'nora219.json').read_text())
        deployment=[launch[k] for k in 'build gpu model os'.split()]
    else:
        launch=json.loads((base.parent/'run.json').read_text())
        check(launch['mode']=='photos' and launch['run']==meta['run'],'wrong survey build record')
        deployment=[launch['build']]
    check(meta['variant']==('D' if meta['plane']=='D' else 'GC3') and str(deployment[0]).isdecimal() and int(deployment[0])>=221,
          'GC3 requires a new build from 221 onwards')
    return (deployment,camera,[meta[k] for k in (
        'serial','shot','period','t','w','h','quality','cold','nora','resources',
        'library','town','streaming','planar','inputs_sha256','path_sha256','content',
        'trace_generation','install_serial','capture_rev','selector_sha256',
        'city_triangles','terrain_triangles','vehicle_triangles')])


def observation(m,hits,allow_empty_night=False):
    check(type(m['period']) is int and m['period'] in range(4)
          and type(m['shot']) is int and type(m['nora']) is int and m['nora'] in (0,1)
          and all(type(m[k]) is int and m[k]>0 for k in ('w','h'))
          and set(hits)==set(KINDS) and all(type(x) is int and x>=0 for x in hits.values())
          and sum(hits.values())==m['w']*m['h'],'invalid observation counts or metadata')
    winners=sum(hits[k] for k in KINDS[2:])
    if m['period']==3:
        check(allow_empty_night is True and not winners and not m['nora'] and m['shot'] in (46,49)
              and hits['no_ray']==m['w']*m['h'] and hits['miss']==0,
              'only explicit all-no-ray night controls 46/49 are supported')
        return 0,'NIGHT_NEGATIVE_ONLY'
    check(hits['city']>0,'zero city winners for this pose')
    return winners,'DIAGNOSTIC_ONLY'


def compare(paths,variant,build=None,allow_empty_night=False,selector=decode.policy.FROZEN):
    hashes=comparator_hashes()
    check(len(paths) in (4,5) and len({p.stem for p in paths})==1,'frame set mismatch')
    planes=PLANES+('D',) if len(paths)==5 else PLANES
    for path,plane in zip(paths,planes):
        decode.reject_failure(path,plane)
    with ExitStack() as stack:
        files=[stack.enter_context(p.open('rb')) for p in paths]
        meta=[decode.validate(p,decode.parse_header(f.readline(512),plane,variant),selector)
              for p,f,plane in zip(paths,files,planes)]
        if len(paths)==5:
            for path,plane,rec in zip(paths,planes,meta):
                plan=decode._rejection_identity(path,plane)
                check(all(rec[k]==(int(v) if type(v) is bool else v) for k,v in plan.items()),
                      'five-plane launch identity mismatch')
        first=identity(paths[0],meta[0])
        check(all(first==identity(p,m) for p,m in zip(paths,meta)), 'build, camera or input generation mismatch')
        for key in ('run','library_sha256','town_sha256'):
            check(len({m[key] for m in meta})==len(planes),'same run or diagnostic library reused')
        m=meta[0]
        selected=int(first[0][0])
        check(build is None or build==selected,'unexpected build')
        limits=m['city_triangles'],m['terrain_triangles'],m['vehicle_triangles']
        try:
            hits,cities=_scan(files,m['w'],m['h'],[r['payload_crc32'] for r in meta],limits,m['period'])
        except ValueError as exc:
            sources=[(r['plane'],r['run'],r['library_sha256'],r['payload_crc32']) for r in meta]
            raise ValueError(f'{exc}, sources={sources}') from exc
        report={'variant':variant,'shot':paths[0].stem,'serial':meta[0]['serial'],'inputs_sha256':meta[0]['inputs_sha256'],
                'status':'DIAGNOSTIC_ONLY','pixels':hits,'runs':[m['run'] for m in meta]}
        report.update(build=selected,selector_sha256=selector,device=first[0][1:],period=m['period'],quality=m['quality'],
                      resources=m['resources'],content=m['content'],library=m['library'],town=m['town'],
                      path_sha256=m['path_sha256'],trace_generation=m['trace_generation'],
                      install_serial=m['install_serial'],planes=[
                          {k:rec[k] for k in ('plane','library_sha256','town_sha256','seal','payload_crc32')}
                          for rec in meta])
        report['winners'],report['status']=observation(m,hits,allow_empty_night)
        # kind=5 identifies the hit, not the receiving facade. G2/M5 must
        # independently verify the receiver before any glass qualification.
        report.update(comparators=hashes,receiver_bound=len(planes)==5,
                      city_by_receiver=cities if len(planes)==5 else None,
                      city_samples=hits['city'],receiver_verified=False,
                      capture_rev=m['capture_rev'],failure_code=m['failure_code'])
        if not meta[0]['nora']:
            report['missing']='device identity and external publication records'
        else:
            report['missing']='external publication records'
        return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs=4,type=Path,help='A-E G-E A-C G-C, in that order')
    parser.add_argument('--receiver',type=Path,help='independent D run for same-pixel checks')
    parser.add_argument('--east',action='store_true')
    parser.add_argument('--variant',choices=('GC3',),required=True)
    parser.add_argument('--build',type=int)
    parser.add_argument('--allow-empty-night',action='store_true')
    parser.add_argument('--selector-scene',type=Path,help='independently trusted compiled scene.rs source')
    args=parser.parse_args()
    selector=decode.policy.digest(args.selector_scene.read_text()) if args.selector_scene else decode.policy.FROZEN
    comparator_hashes()
    inputs=list(zip(args.runs,PLANES))
    if args.receiver is not None:
        inputs.append((args.receiver,'D'))
    sets=[decode.select(p,args.east,plane) for p,plane in inputs]
    check(all(sets) and len({len(s) for s in sets})==1,'unequal frame counts')
    reports=[compare(paths,args.variant,args.build,args.allow_empty_night,selector) for paths in zip(*sets)]
    keys=('runs','build','device','quality','resources','content','period','library','town','trace_generation','install_serial','path_sha256')
    check(all(all(r[k]==reports[0][k] for k in keys) for r in reports),'mixed runs or object generations')
    check(all([v['seal'] for v in r['planes']]==[v['seal'] for v in reports[0]['planes']]
              for r in reports),'library set changed')
    for key in ('library_sha256','town_sha256'):
        check(all([v[key] for v in r['planes']]==[v[key] for v in reports[0]['planes']]
                  for r in reports),'changed main or town library')
    print(json.dumps(reports,indent=2))
    if not all(r['city_samples']>0 for r in reports):
        # Explicit negative controls are reportable but cannot pass a positive gate.
        sys.exit(2)


if __name__=='__main__':
    try:
        main()
    except (ValueError,TypeError,KeyError,IndexError,OSError,struct.error) as exc:
        sys.exit('GP219 pair rejected: '+str(exc))
