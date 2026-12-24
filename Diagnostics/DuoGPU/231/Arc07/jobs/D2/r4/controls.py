"""Negative controls for run admission and signed comparison. Fixtures live in tmp only."""
import csv,shutil,tempfile,numpy as np,scan
from pathlib import Path
T=Path(tempfile.mkdtemp(dir='tmp'));n=0
def run(edit,src='d3cut01-f1'):
    d=Path(tempfile.mkdtemp(dir=T));[shutil.copy(p,d)for p in(scan.M/src).iterdir()if p.is_file()]
    edit(d);return scan.judge(d)[0]
def sub(name,a,b):
    def f(d):s=(d/name).read_text();assert a in s;(d/name).write_text(s.replace(a,b))
    return f
assert run(lambda d:None)==''
cases={'mode':sub('routes.csv','read,F,','read,HLP,'),'shader':sub('routes.csv','d9148967','d9148968'),'library sha':sub('observed.csv','d9148967','d9148968'),'one draw end':sub('draws.csv',(scan.M/'d3cut01-f1/draws.csv').read_text().splitlines()[1].split(',')[4]+',','999999,'),'alternate path':lambda d:(d/'draws.csv').write_text('\n'.join(l if i==0 else l[:-1]+'1'for i,l in enumerate((d/'draws.csv').read_text().splitlines()))),'camera':lambda d:(d/'observed.csv').write_text(''.join(','.join(c if i!=14 or k==0 else'1.5'for i,c in enumerate(l.split(',')))for k,l in enumerate((d/'observed.csv').read_text().splitlines(True)))),'no routes':lambda d:(d/'routes.csv').unlink(),'no image':lambda d:[p.unlink()for p in d.glob('*.bgra')],'variant':lambda d:(d/'switch.csv').write_text('serial,variant,aux,resolve,mask,applied,src\n490,D,true,true,true,1,x\n'),'RT off':sub('observed.csv',',true,true,',',false,true,')}
for k,f in cases.items():
    w=run(f);assert w,k;print('refused',k,'->',w);n+=1
for k in('xmotion01-D','r2c-hlp','r3a-true','x550c-B'):assert scan.judge(scan.M/k)[0];n+=1
# signed comparison on small synthetic images through the real routine
import os;os.chdir(T);scan.M=Path('.');scan.SIZE=dict(final=(6,8),main=(6,8),planar=(3,4));import hashlib
a=np.random.default_rng(7).integers(20,200,(6,8,4),'u1')
def go(ims):
    rows=[]
    for i,(name,im)in enumerate(ims):
        im.tofile(f'{name}.bin');rows.append(dict(run=name,layer='final',serial=1,rep=0,history='h',sha=hashlib.sha256(im.tobytes()).hexdigest(),path=f'{name}.bin'))
    rows+=[dict(r,serial=2)for r in rows[:2]]
    # a guaranteed point elsewhere keeps the writer non-empty
    z=a.copy();z[0,0,0]^=1;z.tofile('z.bin');rows+=[dict(rows[0],serial=3),dict(rows[0],serial=3,run='z',path='z.bin',sha=hashlib.sha256(z.tobytes()).hexdigest())]
    scan.points(rows);return[r for r in csv.DictReader(open('points.csv'))if r['serial']=='1']
b=a.copy();b[2,3,2]+=1;r=go([('p',a),('q',a),('r',b)]);assert[(x['x'],x['y'],x['signed_db_dg_dr_da'])for x in r]==[('3','2','0 0 1 0')]and r[0]['runs_other']=='r'
c=a.copy();c[2,3,2]-=1;assert go([('p',a),('q',a),('r',c)])[0]['signed_db_dg_dr_da']=='0 0 -1 0'
r=go([('p',a),('q',a),('r',b),('s',c)]);assert r[0]['values']=='3'and'|'in r[0]['signed_db_dg_dr_da']
d=a.copy();d[2,3,3]^=1;assert len(go([('p',a),('q',a),('r',d)]))==1
assert not go([('p',a),('q',a),('r',a.copy())]);sh=np.roll(a,1,1);assert len(go([('p',a),('q',a),('r',sh)]))>40;sw=a[...,[2,1,0,3]].copy();assert len(go([('p',a),('q',a),('r',sw)]))>40;n+=7
os.chdir('../..');shutil.rmtree(T);print('controls passed',n)
