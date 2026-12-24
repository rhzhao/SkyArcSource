from pathlib import Path
import json,csv,statistics as st
root=Path(__file__).resolve().parents[2]/'run'
motion,stage,timing=[root/('Checked-'+s) for s in ('motion-2-base','stages-2-base','time-2-cal')]
def read(p,name='raw.csv'):
    with open(p/name) as f:return list(csv.DictReader(f))
def save(name,data):
    with open(Path(__file__).parent/name,'w') as f:
        out=csv.DictWriter(f,fieldnames=list(data[0]));out.writeheader();out.writerows(data)
def select(rows,**kw):return [r for r in rows if all(r[k]==str(v) for k,v in kw.items())]
def median(rows,col='gpu_ms'):return round(st.median(float(r[col]) for r in rows),4) if rows else ''
for p in [motion,stage,timing]:
    x=json.loads((p/'inputs.json').read_text())
    assert all(x[k]==json.loads((motion/'inputs.json').read_text())[k] for k in ['binary','sources','control','left_sea','right_sea'])
    for r in read(p):
        assert [r[k] for k in ['heat','lib','quality','weather','vis','pending']]==['1','hardware','2','0','0','false']
m,s,t=map(read,[motion,stage,timing]);diff=read(motion,'diff.csv');stages=read(stage,'stages.csv')
poses=[];summary=[];windows=[]
for i in dict.fromkeys(r['id'] for r in m):
    a,b,c,d=[select(rows,id=i) for rows in [m,s,t,diff]]
    assert len(b)==16 and len(c)==128
    fix=int(b[0]['ms'])
    assert {int(r['ms']) for r in b+c}=={fix}
    ticks=range(234,274) if i=='28' else range(round(fix*.03)-8,round(fix*.03)+8)
    assert list(dict.fromkeys(int(r['ms']) for r in a))==[round(k*1000/30) for k in ticks]
    for k in ticks:
        ms=round(k*1000/30)
        aa=select(a,ms=ms);dd=select(d,ms=ms)
        assert ''.join(r['arm'] for r in aa)=='ABBA' and [r['slot'] for r in aa]==list('0123')
        assert [r['pair'] for r in dd]==['AA','BB','AB','AB2']
        poses.append(dict(id=i,tick30=k,ms=ms,match=int(ms==fix),serial=aa[0]['serial'],**{key:float(r['gpu_ms']) for key,r in zip(['A1','B1','B2','A2'],aa)},**{r['pair']+'_peak':int(r['peak']) for r in dd}))
    point=select(a,ms=fix)
    out=dict(id=i,fix=fix,n=len(ticks),first=ticks[0],last=ticks[-1],matches=len(point)//4,peak8poses=len(set(r['ms'] for r in d if int(r['peak'])>8)))
    for j,name in enumerate(['A1','B1','B2','A2']):
        out[name+'_all']=median(select(a,slot=j));out[name+'_fix']=median(select(point,slot=j))
    for arm in 'AB':
        sb=select(b,arm=arm)
        f=[r for r in stages if r['id']==i and r['repeat'] in {x['serial'] for x in sb}]
        out[arm+'_time64']=median(select(c,arm=arm));out[arm+'_stage8']=median(sb)
        for label in ['Survey and flight','Planar reflection','Condensation']:
            rows=select(f,stage=label);assert len(rows) in [0,8]
            out[arm+'_'+label+'_frag']=median(rows,'f_ms')
    summary.append(out)
p=select(poses,id='28')
for j in range(11):
    windows.append(dict(start=j+234,end=j+263,**{k:round(sum(x[k] for x in p[j:j+30]),6) for k in ['A1','B1','B2','A2']}))
save('poses.csv',poses);save('fixed.csv',summary);save('windows.csv',windows)
