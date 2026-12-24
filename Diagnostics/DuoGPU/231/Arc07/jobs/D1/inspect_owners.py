#!/usr/bin/env python3
"""Decode CPU-only single-sample ownership maps. No presentation or rendering."""
import collections,csv,os,struct,sys,zlib
from pathlib import Path
from run import ROOT,sha,require
from summarize import W,H,rows,table,values,select,BINS
from collections import Counter
owner=struct.Struct('<BBbBIf')
def inspect(sn,raw,dd,qq,regions):
    blob=zlib.decompress(Path(f'owner-{sn}.le.z').read_bytes())
    require(len(blob)==W*H*owner.size,'map size')
    draws={int(r['draw']):(int(r['page']),int(r['first_index']),int(r['end_index'])) for r in dd}
    actual=Counter(); identity=set(); masks=Counter()
    holes=0
    # Independently re-count winners and spatial profile from little-endian bytes.
    for y in range(0,H,2):
        for x in range(0,W,2):
            tri=set();tags=set();count=0
            for yy in range(y,min(y+2,H)):
                for xx in (x,x+1):
                    pg,k,tag,draw,ix,z=owner.unpack_from(blob,(yy*W+xx)*12)
                    if pg==0:
                        if k or tag or draw or ix or z: raise ValueError('nonzero background')
                        holes+=1
                        continue
                    dp,lo,hi=draws[draw]
                    if not (dp==pg and lo<=ix<hi and ix%3==0 and 2<=k<10 and 0<z<=1): raise ValueError('invalid winner')
                    count+=1
                    key=(pg,ix)
                    identity.add(key);tri.add(key);tags.add(tag)
                    actual[(pg,draw,tag,'cw' if k<6 else 'ccw',BINS[(k-2)%4])]+=1
            masks[(count,len(tri),len(tags),int(y==H-1))]+=1
    expected=Counter()
    for r in raw:
        key=(int(r['page']),int(r['draw']),int(r['material']),r['face'],r['bin'])
        if int(r['facade_only_pixels']):expected[key]+=int(r['facade_only_pixels'])
    require(actual==expected,'bad pixel ownership tallies')
    require(len(identity)==values(raw,'facade_only_winning_triangles'),'triangle totals')
    require(masks=={tuple(int(r[k]) for k in ['occupied_pixels','distinct_primitives','distinct_materials','last_row']):int(r['quads']) for r in qq},'2x2 mask mismatches')
    print(f'PASS {sn} ownership, all {W*H} records checked, facade-only occupied={W*H-holes} distinct_triangles={len(identity)} 2x2={sum(masks.values())}')
    details=[]
    for r in regions:
        by=Counter();unique=set()
        for y in range(int(r['y0']),int(r['y1'])):
            for x in range(int(r['x0']),int(r['x1'])):
                page,k,mat,draw,ix,z=owner.unpack_from(blob,(y*W+x)*12)
                if page:
                    unique.add((page,ix));by[(page,draw,mat)]+=1
        require(sum(by.values())==int(r['pixels']),'ROI count')
        for (pg,draw,mat),pts in by.most_common():
            details.append(dict(serial=sn,measure=r['measure'],rank=r['rank'],x0=r['x0'],y0=r['y0'],
                  x1=r['x1'],y1=r['y1'],all_pixels=r['pixels'],distinct_triangles=len(unique),page=pg,draw=draw,source_tag=mat,tag_pixels=pts))
    return details
def main():
    dest=(ROOT/sys.argv[1]).resolve()
    require(dest.parent==ROOT,'directory')
    os.chdir(dest)
    for p in ['outputs.sha256','tables.sha256']:
        for line in Path(p).read_text().splitlines():
            h,name=line.split('  ',1);require(sha(Path(name))==h,name)
    raw,draws,quads,regions=map(rows,['raw.csv','draws.csv','quads.csv','regions.csv'])
    detail=[]
    for sn in ('325','565','595','601','610'):
        detail.extend(inspect(sn,*(select(t,'serial',sn) for t in (raw,draws,quads,regions))))
    table('region_owners.csv',detail)
if __name__=='__main__':main()
