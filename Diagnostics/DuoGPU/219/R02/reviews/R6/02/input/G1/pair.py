"""Cross-check A-E, G-E, A-C and G-C at identical GP219 receiver coordinates.
Diagnostic input agreement is not a substitute for independent publish records.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import struct
import sys
import zlib

import decode
from decode import check

CITY_BIAS_WORD=struct.unpack('<I',struct.pack('<f',0.11))[0]
PLANES=('A-E','G-E','A-C','G-C')
KINDS=('no_ray','miss','air_0','air_1','air_2','city','terrain')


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
        check(type(receiver_bits) is int,'invalid D word')
        _,win,events=decode.classify(receiver_bits)
        check(events['emitted']==int(kind!=0) and win==(0,0,1,1,1,2,3)[kind],
              'inconsistent D winner')
        if 2<=kind<=5 and events['terrain_issued']:
            check(value(words[0][1])>6.,'terrain issued behind near aircraft or city')
    return kind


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
            if kind==5 and (primitive>=limits[0] or d<CITY_BIAS_WORD or v>=1100):
                raise ValueError('city ID or reach out of range')
            if kind<5 and (int(tag)>>16!=2 or primitive>=limits[2]):
                raise ValueError('invalid aircraft primitive or finish')
    return kind


def compare_rows(files,w,h,checksums,limits):
    bounds(limits)
    check(len(files)==4 and len(checksums)==4 and all(type(x) is int and x>0 for x in (w,h)),
          'missing planes or zero extent')
    crc=[0]*4
    cases=Counter()
    for y in range(h):
        rows=[f.read(w*8) for f in files]
        check(all(len(row)==w*8 for row in rows),f'truncated row {y}')
        crc=[zlib.crc32(row,c) for row,c in zip(rows,crc)]
        for x, words in enumerate(zip(*(struct.iter_unpack('<II',r) for r in rows))):
            try:
                cases[_inspect(words,limits)] += 1
            except ValueError as exc:
                raise ValueError(f'x={x}, y={y}: {exc}, {words}') from exc
    check(crc==checksums and all(f.read(5)==struct.pack('<I',c) for f,c in zip(files,crc)),
          'truncated footer, trailing bytes or mixed receipt CRC')
    return {name:cases[i] for i,name in enumerate(KINDS)}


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
    check(meta['variant']=='GC3' and str(deployment[0]).isdecimal() and int(deployment[0])>=221,
          'GC3 requires a new build from 221 onwards')
    return (deployment,camera,[meta[k] for k in (
        'serial','shot','period','t','w','h','quality','cold','nora','resources',
        'library','town','streaming','planar','inputs_sha256','path_sha256')])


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
    check(len(paths)==4 and len({p.stem for p in paths})==1,'frame set mismatch')
    for path,plane in zip(paths,PLANES):
        decode.reject_failure(path,plane)
    with ExitStack() as stack:
        files=[stack.enter_context(p.open('rb')) for p in paths]
        meta=[decode.validate(p,decode.parse_header(f.readline(512),plane,variant),selector)
              for p,f,plane in zip(paths,files,PLANES)]
        first=identity(paths[0],meta[0])
        check(all(first==identity(p,m) for p,m in zip(paths,meta)), 'build, camera or input generation mismatch')
        for key in ('run','library_sha256','town_sha256'):
            check(len({m[key] for m in meta})==4,'same run or diagnostic library reused')
        m=meta[0]
        selected=int(first[0][0])
        check(build is None or build==selected,'unexpected build')
        limits=m['city_triangles'],m['terrain_triangles'],m['vehicle_triangles']
        hits=compare_rows(files,meta[0]['w'],meta[0]['h'],[m['payload_crc32'] for m in meta],limits)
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
        report.update(city_samples=hits['city'],receiver_verified=False,
                      capture_rev=m['capture_rev'],failure_code=m['failure_code'])
        if not meta[0]['nora']:
            report['missing']='device identity and external publication records'
        else:
            report['missing']='external publication records'
        return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs=4,type=Path,help='A-E G-E A-C G-C, in that order')
    parser.add_argument('--east',action='store_true')
    parser.add_argument('--variant',choices=('GC3',),required=True)
    parser.add_argument('--build',type=int)
    parser.add_argument('--allow-empty-night',action='store_true')
    parser.add_argument('--selector-scene',type=Path,help='independently trusted compiled scene.rs source')
    args=parser.parse_args()
    selector=decode.policy.digest(args.selector_scene.read_text()) if args.selector_scene else decode.policy.FROZEN
    sets=[decode.select(p,args.east,plane) for p,plane in zip(args.runs,PLANES)]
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
