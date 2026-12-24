"""Audit co-registered F-F and F/FC evidence. Run with python3 -B into an empty child."""
import csv, sys, hashlib, os, json, re, subprocess
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
T=Path(__file__).resolve().parent
J=T.parent
D=J.parents[1]
R=D.parents[1]
Y=D/'analysis'
M=D/'maclab'
K=J/'r2'
X=D/'jobs/X1'
B=R/'228/F406/work/f230/graphics'
S=B/'src/apple'
G=S/'bench219/F/daylight.metal'
FIX=(211,325,490,565,610)
H,W=1081,1536
L=('planar','main','post')
SHAPE={'planar':(541,768),'main':(H,W),'post':(H,W)}
pins={}
def guard():
    assert __debug__ and sys.dont_write_bytecode
    assert T==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3') and Path.cwd().parent==T
    assert Path(os.environ['TMPDIR']).resolve()==T/'tmp'
def digest(p):
    p=p.resolve()
    key=p.relative_to(R).as_posix()
    h=hashlib.sha256(p.read_bytes()).hexdigest()
    assert pins.setdefault(key,h)==h
    return h
def store(name):
    with open(name,'x')as f:
        for key,h in sorted(pins.items()):print(h,'',key,file=f)
def read(p):
    p=Path(p)
    if not p.is_relative_to(T) and p.is_absolute():digest(p)
    with p.open() as f:return list(csv.DictReader(f))
def table(name,fields,rows):
    with open(name,'x')as f:
        wr=csv.writer(f,lineterminator='\n');wr.writerow(fields.split());wr.writerows(rows)
def nums(r,fields):return tuple(int(r[k])for k in fields.split())
def in_roi(x,y):return 704<=x<832 and 640<=y<736
def in_window(s,x,y):return s==325 and in_roi(x,y)
def xy(r):return nums(r,'serial x y')
def check_reads(keys):
    views={int(r['serial']):r for r in read(D/'jobs/D2/r2/views.csv')}
    draws=defaultdict(list)
    for r in read(D/'jobs/D3/r2/expected_f.csv'):
        sn=int(r['serial']);assert int(r['draw0'])==len(draws[sn])
        draws[sn].append(nums(r,'page first_index end_index index_bytes'))
    shader=digest(G); assert len(draws)==len(views)==123
    out=[]
    for run in sorted(set(q[0]for q in keys)):
        a=M/run
        obs={(int(r['serial']),int(r['rep'])):r for r in read(a/'observed.csv')if r['role']=='read'}
        routes={(int(r['serial']),int(r['rep'])):r for r in read(a/'routes.csv')if r['role']=='read'}
        commands=defaultdict(list)
        for r in read(a/'draws.csv'):commands[nums(r,'serial rep')].append(nums(r,'page first_index end_index index_bytes alternate'))
        for _,s,t in sorted(k for k in keys if k[0]==run):
            o=obs[s,t];v=views[s];r=routes[s,t]
            assert (o['sha'],o['origin'],o['library'],o['rt'],o['planar'])==(shader,'F','2','true','true')
            assert all(np.float32(o[k])==np.float32(v[k]) for k in 't px py pz eye_x eye_y eye_z'.split())
            alt=run.endswith(('-copy','-true','-fc','-p1b'))
            assert r['mode']==('P1B'if alt else 'F') and (r['shader']==shader)==(not alt)
            assert commands[s,t]==[(*q,int(alt and q[0]!=19)) for q in draws[s]]
            out.append((run,s,t,r['mode'],len(draws[s]),sum(q[-1] for q in commands[s,t]),r['shader']))
    table('reads.csv','run serial rep mode draws alternate shader',out)
def run():
    guard()
    # Transcripts cover all pairs. For every positive pair we also re-read the entire two images;
    # for negative pairs use only the prior per-read digest unless a side was also re-read.
    names=['stage1','lab2a','fc1','discovery']
    modes={r['run']:r['mode']for r in read(Y/'lab2a/runs.csv')}
    def keep(r):return modes[r['left']]==modes[r['right']]=='F'
    def discover(r):return (r['left'],r['right'])==('r2p-f','r2p-p1b')
    def rep(r,k,z):return int(r.get(k+'_rep',int(z=='fc1')))
    def key(r,z):return(z,r.get('layer','post'),int(r['serial']),r['left'],rep(r,'left',z),r['right'],rep(r,'right',z))
    obs=defaultdict(dict);pairs={}
    for z in names:
        lab=z in ('lab2a','discovery')
        select=(keep if z=='lab2a'else discover)if lab else lambda r:True
        folder=Y/('lab2a'if lab else z)
        for r in read(folder/('points.csv'if z=='stage1'else 'signed.csv')):
            if not select(r):continue
            k=key(r,z); c=nums(r,'x y');v=nums(r,'dR dG dB dA')
            assert c not in obs[k] and any(v)
            obs[k][c]=v
        for r in read(folder/('comparisons.csv'if z=='stage1'else 'pairs.csv')):
            if not select(r):continue
            k=key(r,z);assert k not in pairs
            n=int(r['diff'if z=='fc1'else 'px']);p=int(r['maxabs'if lab else 'peak'])
            assert n==len(obs.get(k,{}))and p==max((abs(v)for a in obs.get(k,{}).values()for v in a),default=0)
            pairs[k]=n,p
    assert obs.keys()<=pairs.keys()
    prior={}
    stage=Y/'stage1/pins.sha256';digest(stage)
    for line in stage.read_text().splitlines():
        h,q=line.split('  ',1)
        if q.endswith('.bgra'):prior[D/q]=h
    for source in ['lab2a/reads.csv','fc1/frames.csv']:
        for r in read(Y/source):
            t=int(r.get('rep',1));path=M/r['run']/f"{r['serial']}-{t:04}.bgra"
            assert prior.setdefault(path,r['sha256'])==r['sha256']
    triple=read(Y/'stage1/triples.csv')
    triple_set=set();events=[]
    for r in triple:
        s=int(r['serial']);l=r['left'];a=r['right'];seen=[]
        for layer in L:
            k=('stage1',layer,s,l,0,a,0);triple_set.add(k)
            assert pairs[k][0]==int(r[layer])
            seen.append(set(obs.get(k,{})))
        assert not seen[0]
        if any(seen):events.append((s,l,a,*(len(x) for x in seen),len(seen[1]&seen[2]),len(seen[2]-seen[1])))
    assert len(triple)==3*123 and len(triple_set)==9*123
    raw={};checked={};ids=set();all_obs=[];summary=[];raw_rows=[];fixed=defaultdict(Counter)
    for k,(n,p)in pairs.items():
        z,layer,s,l,lt,r,rt=k
        files=[]
        for name,repno in ((l,lt),(r,rt)):
            path=M/name.lower()/('' if layer=='post'else layer)/f'{s}-{repno:04}.bgra'
            files.append(path);ids.add((name.lower(),s,repno))
        ha,hb=(prior[path]for path in files)
        assert (ha!=hb)==(n>0)
        if s in FIX:fixed[z,s]['pairs']+=1;fixed[z,s]['diff']+=int(n>0);fixed[z,s]['px']+=n
        if not n:continue
        for path in files:
            if path not in raw:
                h=raw[path]=digest(path);assert h==prior[path]
                raw_rows.append((str(path.relative_to(M)),h))
        if (ha,hb)not in checked:
            a,b=(np.fromfile(path,'u1').reshape(*SHAPE[layer],4)for path in files)
            yy,xx=np.where(a.view('u4')[:,:,0]!=b.view('u4')[:,:,0])
            def rgba(arr,y,x):return tuple(map(int,arr[y,x,[2,1,0,3]]))
            checked[ha,hb]={(int(x),int(y)):(rgba(a,y,x),rgba(b,y,x))for y,x in zip(yy,xx)}
        values=checked[ha,hb]
        assert {c:tuple(v-u for u,v in zip(a,b)) for c,(a,b) in values.items()}==obs[k]
        for c,(a,b) in values.items():all_obs.append((*k,*c,*obs[k][c],*a,*b,int(k in triple_set)))
    check_reads(ids)
    table('triples.csv','serial left right planar main post main_post_intersection post_outside_main',sorted(events))
    table('positive_raw.csv','maclab_file sha256',sorted(raw_rows))
    table('observations.csv','source layer serial left left_rep right right_rep x y dR dG dB dA lR lG lB lA rR rG rB rA triple',all_obs)
    # disjoint role counts and overlap-preserving coordinates
    groups=defaultdict(Counter);directions=defaultdict(set);dup=set();ff=set();fc=set()
    for k,vals in obs.items():
        z,layer,s,l,lt,r,rt=k
        for (x,y),v in vals.items():
            q=(s,x,y);g=groups[q];g[z+'_'+layer]+=1
            if k in triple_set:g['tri_'+layer]+=1
            if z in ['stage1','lab2a']:
                ff.add(q);dup.add((layer,s,l,lt,r,rt,x,y))
            if z=='fc1':fc.add(q);directions[q].add(v)
            g['peak']=max(g['peak'],max(map(abs,v)))
    assert ff.isdisjoint(fc)
    found={(k[2],*c):v for k,vv in obs.items()if k[0]=='discovery'for c,v in vv.items()}
    assert set(found)==fc and len(fc)==8 and all(directions[q]=={v}and groups[q]['fc1_post']==48 for q,v in found.items())
    for z in names+['triples']:
        for layer in L:
            pp={k:v for k,v in pairs.items()if (k in triple_set if z=='triples'else k[0]==z)and k[1]==layer}
            if pp:summary.append((z,layer,len(pp),sum(n>0 for n,p in pp.values()),sum(n for n,p in pp.values()),max(p for n,p in pp.values()),len({(k[2],*c)for k in pp for c in obs.get(k,{})})))
    table('summary.csv','source layer pairs different_pairs events peak unique_sn_xy',summary)
    fields='stage1_main tri_post stage1_post lab2a_post fc1_post discovery_post peak'
    points=[]
    for q,g in sorted(groups.items()):
        label='main'if g['stage1_main']else ('fc'if q in fc else ('triple_post'if g['tri_post']else 'pool_post'))
        points.append((*q,label,*(g[k]for k in fields.split()),int(q[0]in FIX),int(in_window(*q))))
    table('points.csv','serial x y class '+fields+' fixed roi325',points)
    rows=[]
    for s in FIX:
        for z in names:
            g=fixed[z,s];rows.append((s,z,g['pairs'],g['diff'],g['px'],sum(q[0]==s and bool(gp[z+'_post'])for q,gp in groups.items())))
    table('fixed.csv','serial source pairs changed_pairs pixel_events unique_post',rows)
    store('input.sha256')
    print('positive_raw_rechecked',len(raw),'different_content_pairs',len(checked),'metadata_reads',len(ids))
    print('F unique signed observations after exact same pair collapse',len(dup),'unique coordinates',len(ff),'FC',len(fc))
    print('ROI',sum(in_window(*q) for q in groups),'F fixed',sum(q[0]in FIX for q in ff))
if __name__=='__main__':run()
