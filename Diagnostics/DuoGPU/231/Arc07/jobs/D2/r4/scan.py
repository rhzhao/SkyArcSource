"""Register every real same-code F readback, then compare content classes. Read-only on maclab.
usage: scan.py [--freeze]   --freeze writes runs.txt once, later runs reuse that list."""
import csv,hashlib,sys,numpy as np
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
H=Path(__file__).resolve().parent;D=H.parents[2];M=D/'maclab'
assert H.parts[-3:]==('jobs','D2','r4')
SHA='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
rd=lambda p:list(csv.DictReader(open(p)))
SIZE=dict(final=(1081,1536),main=(1081,1536),planar=(541,768))
view={r['serial']:r for r in rd(H.parent/'r2/views.csv')};K='eye_x eye_y eye_z px py pz'.split()
exp=defaultdict(list)
for r in rd(D/'jobs/D3/r2/expected_f.csv'):exp[r['serial']].append(tuple(r[k]for k in('page','first_index','end_index','index_bytes')))
def judge(d):
    """Return (reason or '', rows). A run counts as F only when every witness says so."""
    need=[d/k for k in('observed.csv','routes.csv','draws.csv')]
    if not all(p.exists()for p in need):return 'missing route or draw record',[]
    if (d/'pilot.csv').exists():return 'replay pilot, first encode is not a plain F process',[]
    obs,rt,dr=map(rd,need);sw={r['serial']:r for r in rd(d/'switch.csv')}if(d/'switch.csv').exists()else{}
    R={(r['serial'],r['rep']):r for r in rt};G=defaultdict(list)
    for r in dr:G[r['serial'],r['rep']].append((tuple(r[k]for k in('page','first_index','end_index','index_bytes')),r['alternate']))
    keep=[]
    for i,o in enumerate(obs):
        k=o['serial'],o['rep'];r=R.get(k)
        if r is None:return 'route row missing',[]
        if o['library']!='2':return 'not daylight library',[]
        if r['mode']!='F'or r['active_draws']!='0'or o['sha']!=SHA or r['shader']!=SHA:return 'mode '+r['mode'],[]
        if sw and(sw[o['serial']]['variant']!='F'or sw[o['serial']]['applied']!='0'):return 'variant '+sw[o['serial']]['variant'],[]
        if o['rt']!='true'or o['planar']!='true'or o['origin']!='F':return 'RT, mirror or origin',[]
        if o['serial']in view and any(np.float32(o[q])!=np.float32(view[o['serial']][q])for q in K):return 'camera differs',[]
        if (d/f"{o['serial']}-{int(o['rep']):04}.bgra").exists():
            if G[k]!=[(x,'0')for x in exp[o['serial']]]:return 'draw list differs',[]
            if o['role']!='read':return 'role',[]
            keep.append((i,o))
    if not keep:return 'no image',[]
    return '',[(i,o,obs)for i,o in keep]
def main():
    lst=H/'runs.txt'
    if '--freeze'in sys.argv:
        assert not lst.exists();lst.write_text('\n'.join(sorted(d.name for d in M.iterdir()if d.is_dir()))+'\n')
    names=lst.read_text().split();rows=[];audit=[];jobs=[];clock={}
    for n in names:
        why,k=judge(M/n);dup=''
        if not why:
            t=(k[0][2][0]['gpu_start'],k[0][2][0]['gpu_end']);dup=clock.setdefault(t,n)
            if dup!=n:why='copy of '+dup
        audit.append((n,'F'if not why else'excluded',why,len(k),' '.join(l for l in('main','planar')if(M/n/l).is_dir())))
        if why:continue
        obs=k[0][2];seq=[];up=0;cb=0;hist=hashlib.sha256()
        state=[]
        for o in obs:
            state.append((hist.hexdigest()[:12],up,cb));hist.update(f"{o['serial']},{o['uploads']},{o['charged']};".encode());up+=int(o['uploads']);cb+=int(o['charged'])
        for i,o,_ in k:
            s,rep=o['serial'],int(o['rep'])
            for layer in SIZE:
                p=M/n/('' if layer=='final'else layer)/f'{s}-{rep:04}.bgra'
                if p.exists():
                    q=dict(run=n,layer=layer,serial=int(s),rep=rep,step=i,uploads=int(o['uploads']),charged=int(o['charged']),prior_uploads=state[i][1],prior_charged=state[i][2],history=state[i][0],path=str(p.relative_to(M)))
                    assert p.stat().st_size==SIZE[layer][0]*SIZE[layer][1]*4;rows.append(q);jobs.append(p)
    with ThreadPoolExecutor(8)as ex:
        for q,h in zip(rows,ex.map(lambda p:hashlib.sha256(p.read_bytes()).hexdigest(),jobs)):q['sha']=h
    with open('audit_runs.csv','w')as f:w=csv.writer(f);w.writerow(('run','verdict','reason','read_frames','extra_layers'));w.writerows(audit)
    with open('reads.csv','w')as f:w=csv.DictWriter(f,rows[0]);w.writeheader();w.writerows(rows)
    points(rows)
def points(rows):
    g=defaultdict(list)
    for r in rows:g[r['layer'],r['serial']].append(r)
    cov=[];pts=[];cls=[]
    for(l,s),rs in sorted(g.items()):
        c=Counter(r['sha']for r in rs);procs={r['run']for r in rs}
        # Reference is only the most common content. It is not called correct.
        order=sorted(c,key=lambda h:(-len({r['run']for r in rs if r['sha']==h}),-c[h],h))
        im=[np.fromfile(M/next(r['path']for r in rs if r['sha']==h),'u1').reshape(*SIZE[l],4)for h in order]if len(order)>1 else[]
        n=0
        for i,h in enumerate(order):
            runs=sorted({r['run']for r in rs if r['sha']==h})
            cls.append((l,s,i,h,c[h],len(runs),' '.join(runs),' '.join(sorted({r['history']for r in rs if r['sha']==h}))))
        if im:
            v=np.stack(im);d=(v!=v[0]).any(3).any(0);yx=np.argwhere(d);n=len(yx)
            for y,x in yx:
                a=v[:,y,x].astype(int);vals=[tuple(q)for q in a];u=sorted(set(vals),key=vals.index)
                supp={q:sorted({r['run']for r in rs if vals[order.index(r['sha'])]==q})for q in u}
                pts.append(dict(layer=l,serial=s,x=int(x),y=int(y),quad_x=int(x)//2,quad_y=int(y)//2,values=len(u),reference_bgra=' '.join(map(str,u[0])),signed_db_dg_dr_da=' | '.join(' '.join(str(q-p)for q,p in zip(w,u[0]))for w in u[1:]),runs_reference=len(supp[u[0]]),runs_other=' | '.join(' '.join(supp[w])for w in u[1:]),peak=int(np.abs(a-a[0]).max())))
        cov.append((l,s,len(rs),len(procs),len({r['history']for r in rs}),len(order),n))
    for name,h,q in(('coverage',('layer','serial','reads','processes','histories','classes','points'),cov),('classes',('layer','serial','class','sha','reads','processes','runs','histories'),cls)):
        with open(name+'.csv','w')as f:w=csv.writer(f);w.writerow(h);w.writerows(q)
    with open('points.csv','w')as f:w=csv.DictWriter(f,pts[0]);w.writeheader();w.writerows(pts)
    for l in SIZE:print(l,'reads',sum(r['layer']==l for r in rows),'runs',len({r['run']for r in rows if r['layer']==l}),'frames',sum(c[0]==l for c in cov),'frames with one process',sum(c[0]==l and c[3]<2 for c in cov),'frames changed',[c[1]for c in cov if c[0]==l and c[5]>1],'points',sum(c[6]for c in cov if c[0]==l))
if __name__=='__main__':main()
