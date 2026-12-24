"""Verify integrated phone touch points, isolate their files from the flight IDs."""
from pathlib import Path
import csv, json, re, sys, os, statistics as st
from PIL import Image
from pairs import table, write
build=int(sys.argv[2]) if len(sys.argv)>2 else 204
assert build in (204,207)
d=Path(sys.argv[1]); root=d/f'phone{build}'
ref=table(d/('roll205' if build==204 else 'roll208')/'roll.csv')
out=[]
for lane,name in enumerate(('runway','taxi','grass')):
    [run]=(root/f'strip{lane}').glob(f'touch-photos-{build}-*')
    cfg=json.loads((run/'run.json').read_text())
    assert cfg['lane']==lane and cfg['landing'] and cfg['weather']==0
    entries=re.findall(r'Touchdown T(\d+) tick=(\d+) speed=([.\d]+) agl=([.\d]+) ground=(\d+) nose=([.\d]+) left=([.\d]+) right=([.\d]+) end=(\w+)',(run/'launch.log').read_text())
    loc=root/name
    loc.mkdir(exist_ok=True)
    frames=table(run/'data/flight.csv')
    assert len(frames)==14 and all(r['scene']=='Touchdown' and r['rt']=='1' and r['quality']=='1' and r['status']=='4' for r in frames)
    for n,r in enumerate(frames,1):
        [e]=set(x for x in entries if int(x[0])==n)
        assert r['id']==str(14+n)
        src=run/'data'/(r['id']+'.png')
        dest=loc/f'T{n:02d}.png'
        if not dest.exists():os.link(src,dest)
        assert src.samefile(dest)
        with Image.open(dest) as im:
            assert im.size==(2853,2007)
            im.verify()
        assert e[-1]==('Landed' if n==14 else 'Flying')
        row=dict(zip('id tick speed agl grounded nose left right state'.split(),e))
        if n<14:
            [pose]=[p for p in ref if p['id']==str(1+lane) and p['tick']==row['tick']]
            for k in ('agl','grounded','nose','left','right','speed'):
                assert abs(float(row[k])-float(pose[k]))<0.001,(k,row[k],pose[k])
        out.append(dict(surface=name,**row,path=str(dest)))
        if n in (4,14):print(name,e)
write(root/'index.csv',out)
[stage]=(root/'phase').glob(f'touch-stages-{build}-*/data/summary.csv')
v=[float(r['fragment_ms']) for r in table(stage) if r['stage']=='Articulated aircraft sunlight']
assert len(v)==14
print('Sunlight fragment medians (ms)',min(v),st.median(v),max(v))
