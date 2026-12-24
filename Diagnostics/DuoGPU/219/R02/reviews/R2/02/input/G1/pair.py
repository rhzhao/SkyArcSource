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

PLANES=('A-E','G-E','A-C','G-C')
KINDS=('no_ray','miss','air_0','air_1','air_2','city','terrain')


def value(bits):
    return struct.unpack('<f',struct.pack('<I',bits))[0]


def inspect(words,limits):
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
            if kind==5 and (primitive>=limits[0] or v>=1100):
                raise ValueError('city ID or reach out of range')
            if kind<5 and int(tag)>>16!=2:
                raise ValueError('invalid aircraft finish')
    return kind


def compare_rows(files,w,h,checksums,limits):
    crc=[0]*4
    cases=Counter()
    for y in range(h):
        rows=[f.read(w*8) for f in files]
        check(all(len(row)==w*8 for row in rows),f'truncated row {y}')
        crc=[zlib.crc32(row,c) for row,c in zip(rows,crc)]
        for x, words in enumerate(zip(*(struct.iter_unpack('<II',r) for r in rows))):
            try:
                cases[inspect(words,limits)] += 1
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
    if meta['variant']=='GI':
        check(str(deployment[0])=='220','GI requires Build 220')
    return (deployment,camera,[meta[k] for k in (
        'serial','shot','period','t','w','h','quality','cold','nora','resources',
        'library','town','streaming','planar','inputs_sha256')])


def compare(paths,variant):
    check(len(paths)==4 and len({p.stem for p in paths})==1,'frame set mismatch')
    with ExitStack() as stack:
        files=[stack.enter_context(p.open('rb')) for p in paths]
        meta=[decode.validate(p,decode.parse_header(f.readline(512),plane,variant))
              for p,f,plane in zip(paths,files,PLANES)]
        first=identity(paths[0],meta[0])
        check(all(first==identity(p,m) for p,m in zip(paths,meta)), 'build, camera or input generation mismatch')
        for key in ('run','library_sha256','town_sha256'):
            check(len({m[key] for m in meta})==4,'same run or diagnostic library reused')
        limits=meta[0]['city_triangles'],meta[0]['terrain_triangles']
        check(all(0<n<=1<<24 for n in limits),'AS outside 24-bit ID range')
        hits=compare_rows(files,meta[0]['w'],meta[0]['h'],[m['payload_crc32'] for m in meta],limits)
        report={'variant':variant,'shot':paths[0].stem,'serial':meta[0]['serial'],'inputs_sha256':meta[0]['inputs_sha256'],
                'status':'DIAGNOSTIC_ONLY','pixels':hits,'runs':[m['run'] for m in meta]}
        if not meta[0]['nora']:
            report['missing']='device identity and external publication records'
        else:
            report['missing']='external publication records'
        return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs=4,type=Path,help='A-E G-E A-C G-C, in that order')
    parser.add_argument('--east',action='store_true')
    parser.add_argument('--variant',choices=('G','GI'),required=True)
    args=parser.parse_args()
    sets=[decode.select(p,args.east) for p in args.runs]
    check(len({len(s) for s in sets})==1,'unequal frame counts')
    reports=[compare(paths,args.variant) for paths in zip(*sets)]
    check(all(r['runs']==reports[0]['runs'] for r in reports),'mixed runs')
    check(any(sum(r['pixels'][key] for key in KINDS[2:]) for r in reports),
          'no winning glass hit observed; cannot validate an empty comparison')
    print(json.dumps(reports,indent=2))


if __name__=='__main__':
    try:
        main()
    except (ValueError,TypeError,KeyError,IndexError,OSError,struct.error) as exc:
        sys.exit('GP219 pair rejected: '+str(exc))
