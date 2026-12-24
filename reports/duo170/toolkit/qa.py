#!/usr/bin/env python3
"""Validate the numbered native captures, stage contrasts and the Mac replay."""
import csv,hashlib,statistics as st
from pathlib import Path

base=Path(__file__).resolve().parents[1]
data=base/'evidence'
qa=base/'checks'

def read(name):
    with name.open() as f:return list(csv.DictReader(f))

def save(name, rows):
    with name.open('w', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def contrast():
    runs=['off171','on171','on2_171','off2_171']
    stages=[]
    heat=[]
    for i,run in enumerate(runs):
        trace=read(data/run/'flight.csv')
        assert len(trace)==504
        assert all(r['full_mirror']==('1' if i in [0,3] else '0') and r['mist_test']=='0' for r in trace)
        stages.append({r['id']:float(r['fragment_ms']) for r in read(data/run/'summary.csv') if r['stage']=='Planar reflection' and r['samples']=='8'})
        heat.append({(r['id'],r['thermal']) for r in trace})
    result=[]
    for n in sorted(stages[0]):
        assert all(n in x for x in stages)
        a,b,c,d=[x[n] for x in stages]
        state=[''.join(sorted(x for k,x in rows if k==n)) for rows in heat]
        good=[i for i in (1,2) if state[i]==state[0] and len(state[0])==1]
        result.append(dict(id=n,thermal='/'.join(state),A1=a,B1=b,B2=c,A2=d,
          A_mean=round((a+d)/2,4),B_mean=round((b+c)/2,4),
          diff_pct=round((1-(b+c)/(a+d))*100,2),same_state_reference=a if good else '',
          same_state_on=round(st.mean([a,b,c,d][i] for i in good),4) if good else ''))
    save(qa/'mirror.csv',result)
    print('Planar views',len(result),'paired and matching',sum(r['same_state_reference']!='' for r in result))

def pictures():
    rows=read(base/'shots.csv')
    old=read(base.parent/'duo166/proof169/shots.csv')
    assert len(rows)==len(old)==56
    for i,(r,ref) in enumerate(zip(rows,old),1):
        assert r['id']==ref['id']==f'{i:02}'
        assert r['path']==f'images/{i:02}.png'
        assert all(r[k]==ref[k] for k in ref if k not in ['sha256','path'])
        f=(base/r['path']).read_bytes()
        assert hashlib.sha256(f).hexdigest()==r['sha256']
        assert f[:8]==b'\x89PNG\r\n\x1a\n'
        assert [int.from_bytes(f[a:a+4],'big') for a in (16,20)]==[2853,2007]
    print('Matched all 56 poses, speeds, dimensions, timestamps, names, paths and file hashes.')

def pixels():
    rows=read(qa/'compare172.csv')
    key=lambda r:(r['id'],r['ms'])
    metadata={key(r):r for r in read(qa/'fixed172.csv')}
    def shock(r):
        m=metadata[key(r)]
        return max(float(m['strength']),float(m['shed']))>.007
    totals=[]
    for path in ['pair171','repeat','repeatmask','dye','sun','condense172','total172','static172','compare172','phone']:
        if not (qa/(path+'.csv')).exists(): continue
        cells=read(qa/(path+'.csv'))
        groups=[('all',cells)]
        if path=='phone':
            assert [z['id'] for z in cells]==[f'{n:02}' for n in range(1,57)]
            groups=[('shock' if flag else 'no shock',[r for r in cells if (int(r['id'])%14==0)==flag]) for flag in (False, True)]
        if path=='compare172':
            assert len(metadata)==len(cells)==71
            groups=[('shock' if flag else 'no shock',[r for r in cells if shock(r)==flag]) for flag in (0,1)]
        for phase,entries in groups:
            diffs=[int(r.get('pix',r.get('pixels'))) for r in entries]
            totals.append(dict(test=path,phase=phase,count=len(diffs),same=diffs.count(0),changed_pixels=sum(diffs),
             gt8=sum(int(r['gt8']) for r in entries),peak=max(int(r['max']) for r in entries),peak_mean=max(float(r.get('avg',r.get('mean'))) for r in entries)))
    save(qa/'pixels.csv',totals)

if __name__=='__main__':
    contrast()
    pixels()
    if (base/'shots.csv').exists():pictures()
