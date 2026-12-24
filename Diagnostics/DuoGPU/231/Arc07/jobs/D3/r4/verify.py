"""Read-only post-capture test of the registered sequence. Python standard library only."""
from common import *
from itertools import combinations
ROOT=M/'d3reloc01'
PREV=('d3cut01-f1','d3cut01-split','d3cut01-f2','r2b-tile')
P0='8d06b9f5ae2b26afc0d866e37ba0a78d080c38ad2a6c11e2e3205d0275a2a5e5'
PC='e3778937e79e888f7608174ed83a97d5ad0bd9b8dc305f993554f0cdec491ecc'
PT='9e30bb61f20d92f63c1376601283bbb9c73dae96a9d5855786424a6b1c846049'
NPIX=W*H
def must(cond,why):
    if not cond:raise ValueError(why)
def array(f):
    r=list(csv.reader(io.StringIO(f.read_text())))
    must(len(r)>1 and len(set(r[0]))==len(r[0]) and all(len(x)==len(r[0]) for x in r),'columns')
    return r
def accepted(binding,logical,routes,observed):
    must(binding==array(J/'expected_binding.csv'),'physical')
    must(logical==array(J/'expected_draws.csv'),'logical')
    actual=rows(M/'d3cut01-split/observed.csv')
    must(len(routes)==len(observed)==7,'repeats')
    pose='t eye_x eye_y eye_z px py pz serial role library origin sha rt planar uploads charged'.split()
    end=-1
    for i,(r,o) in enumerate(zip(routes,observed)):
        role='warm' if i==0 else 'read'
        ref=actual[int(i!=0)]
        must(r==dict(serial='490',rep=str(i),role=role,mode='D3CUT',library='2',shader=F,
            pages='22',active_draws='0',switches='0'),'route')
        must(set(o)==set(ref) and o['rep']==str(i) and all(o[k]==ref[k] for k in pose),'observation')
        must(o['sha']==F and o['library']=='2' and o['origin']=='F' and o['rt']==o['planar']=='true','state')
        must((int(o['uploads']),int(o['charged']))==((0,0) if i else (73,117256412)),'upload')
        must(end<float(o['gpu_start'])<float(o['gpu_end']),'completion')
        end=float(o['gpu_end'])
    # Reconstruct physical and logical placement independently of the prewritten tables.
    prior=rows(M/'d3cut01-split/draws.csv')
    must(len(prior)==22,'parent length')
    for i,tag in enumerate('OSZZSO',1):
        part=logical[1+22*(i-1):1+22*i]
        ref=tuple((int(r['page']),int(r['first_index']),int(r['end_index'])) for r in prior)
        must(ref[8]==(7,379401,1497126),'old rear')
        must(tuple(tuple(map(int,r[2:5])) for r in part)==ref,'order')
        must(all(r[:2]==['490',str(i)] and r[5:]==['4','0'] for r in part),'mode')
        must(sum(b-a for _,a,b in ref)==6060609,'coverage')
        serial,rep,arm,*numeric=binding[i]
        must((serial,rep,arm)==('490',str(i),tag),'assignment')
        page,ordinal,a,b,n,width,copy,vo,off,cap,src,rear,temp,vb=map(int,numeric)
        must((page,ordinal,a,b,n,width,vo,cap)==(7,8,379401,1497126,1117725,4,0,5988504),'counter')
        must(n==b-a and off%width==0 and off+n*width<=cap,'range')
        must((copy,off)==(int(tag!='O'),0 if tag=='Z' else 1517604),'identity')
        must((src,rear,temp,vb)==(749304532,1680489433,3502568216 if tag=='Z' else 749304532,4167147352),'digest')
def gates(a,b,old,images):
    must(len(images)==6 and all(len(raw)==4*NPIX for raw in [a,b,old,*images]),'size')
    must(a==b,'F drift')
    must(a!=old,'reference vanished')
    must(images[0]==images[5]==old,'original control')
    must(images[1]==images[4]==images[0],'copy control')
    must(images[2]==images[3],'zero drift')
    if images[2]==a:return 'zero_equals_F'
    if images[2]==old:return 'zero_equals_split'
    return 'different_pattern'
def signed(src,dst):
    must(len(src)==len(dst)==4*NPIX,'size')
    p=memoryview(src).cast('I');q=memoryview(dst).cast('I')
    return {n:tuple(dst[n*4+i]-src[n*4+i] for i in range(4)) for n in range(NPIX) if p[n]!=q[n]}
def measures(g):
    v=[max(map(abs,d)) for d in g.values()]
    return [len(v),max(v,default=0),sum(k>2 for k in v),sum(k>8 for k in v),sum(t[3]!=0 for t in g.values())]
def overlap(c,t):
    same=diff=c_only=t_only=0
    for i in c.keys()|t.keys():
        if i not in t:c_only+=1
        elif i not in c:t_only+=1
        elif c[i]==t[i]:same+=1
        else:diff+=1
    return [same,diff,c_only,t_only]
def load():
    files=[J/'verify.py',J/'common.py',M/'dreloc-lock.sha256',D/'logs/d3reloc01.log',R/'cut_points.csv',R/'cut_context.csv',
        R/'cut_proof.csv',J/'source_inputs.sha256',J/'study_inputs.sha256',J/'expected_binding.csv',J/'expected_draws.csv']
    for q,h in manifest(M/'dreloc-lock.sha256',D).items():
        must(sha(q.read_bytes())==h,'lock');files.append(q)
    for root in [ROOT,*[M/x for x in PREV]]:
        for n in ('platform.txt','routes.csv','observed.csv','draws.csv'):files.append(root/n)
    files.append(ROOT/'d3binding.csv')
    p=(ROOT/'platform.txt').read_bytes()
    must(sha(p)=='bedb42229dccb10f4fcf08284701c19f4de54558d4aadbeec1fad721e608e741','machine')
    must(all((M/t/'platform.txt').read_bytes()==p for t in PREV),'platform')
    lines=p.decode().splitlines();must(lines[1]=='Arc07','Arc07')
    meta=json.loads(lines[-1])
    must(meta['requested']==meta['actual']=='F' and 'active=true' in meta['rt'] and meta['partial']=='','profile')
    must(meta['post']=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9','post')
    obs=(array(ROOT/'d3binding.csv'),array(ROOT/'draws.csv'),rows(ROOT/'routes.csv'),rows(ROOT/'observed.csv'))
    accepted(*obs)
    expected=[ROOT/f'490-{i:04}.bgra' for i in range(1,7)]
    must(sorted(ROOT.glob('*.bgra'))==expected and len({f.stat().st_ino for f in expected})==6,'readback files')
    old=[M/t/'490-0001.bgra' for t in PREV];files.extend(expected+old)
    frames=list(map(readback,expected))
    a,c,b,t=list(map(readback,old))
    must(tuple(map(sha,[a,c,b,t]))==(P0,PC,P0,PT),'R3 and TILE pins')
    # Confirm that the R3 controls use the original list rather than the split identity.
    f=cmds(M/PREV[0]/'draws.csv');prev=cmds(M/PREV[1]/'draws.csv')
    must(f==cmds(M/PREV[2]/'draws.csv') and len(f)==21 and f[7]==(7,0,1497126),'F submission')
    must(prev==[*f[:7],(7,0,FIRST),(7,FIRST,END),*f[8:]],'legacy split')
    for name,mode,n in zip(PREV,['F','D3CUT','F','TILE'],(21,22,21,92)):
        q=M/name
        must(len(cmds(q/'draws.csv'))==n,'legacy count')
        r=[x for x in rows(q/'routes.csv') if x['serial']=='490']
        o=[x for x in rows(q/'observed.csv') if x['serial']=='490']
        must(len(r)==len(o)==2 and [x['role'] for x in o]==['warm','read'],'legacy repeats')
        for j,(x,y) in enumerate(zip(r,o)):
            ref=obs[3][j]
            must(x['mode']==mode and x['pages']=='22' and x['switches']==x['active_draws']=='0','legacy state')
            must(x['shader']==y['sha']==F and x['library']==y['library']=='2','legacy shader')
            must(all(y[k]==ref[k] for k in 'serial t eye_x eye_y eye_z px py pz rep role origin rt planar'.split()),'legacy pose')
            if j:must(y['uploads']==y['charged']=='0','legacy uploads')
    return files,obs,a,b,c,t,frames
def main():
    paths,obs,a,b,c,t,frames=load()
    verdict=gates(a,b,c,frames)
    dc,dt=signed(a,c),signed(a,t)
    old={int(r['x'])+W*int(r['y']):r for r in rows(R/'cut_points.csv')}
    must(set(old)==dc.keys()|dt.keys() and len(old)==1146,'archive union')
    for key,rec in old.items():
        for prefix,delta in [('cut',dc),('tile',dt)]:
            must(tuple(int(rec[prefix+k]) for k in 'BGRA')==delta.get(key,(0,0,0,0)),'signed pin')
    details=[];proof=[];pairs=[];vectors=[];categories=Counter()
    for i,raw in enumerate(frames,1):
        d=signed(a,raw)
        cmp=signed(c,raw)
        d2=signed(t,raw)
        proof.append([i,ARMS[i-1],sha(raw),*measures(d),*measures(cmp),*measures(d2),*overlap(d,dt)])
        for pos,v in d.items():
            k=old.get(pos,{}).get('region','unseen')
            categories[i,k]+=1
            details.append([i,ARMS[i-1],pos%W,pos//W,k,*v])
        vectors.append(d)
    for (i,x),(k,y) in combinations(enumerate(frames,1),2):
        pairs.append([i,ARMS[i-1],k,ARMS[k-1],*measures(signed(x,y))])
    must(verdict=='zero_equals_split' and all(v==dc for v in vectors),'registered observation changed')
    must(measures(dc)==[614,64,113,20,0] and dc[1121+327*W]==(28,37,64,0),'R3 peak')
    must(overlap(dc,dt)==[591,0,23,532] and all(q[4]==0 for q in pairs),'contrasts')
    for i in range(1,7):
        must([categories[i,r] for r in ('head','focus','tail')]==[3,516,95],'location')
    table('actual.csv','rep,arm,bgra_sha256,'+','.join(k+'_'+v for k in ('vs_F','vs_split','vs_T') for v in ['pixels','peak','over2','over8','alpha'])+',same_as_T,different_from_T,only_arm,only_T',proof)
    table('pairs_image.csv','rep1,arm1,rep2,arm2,pixels,peak,over2,over8,alpha',pairs)
    table('pixels.csv','rep,arm,x,y,prior_cpu_region,dB,dG,dR,dA',details)
    listed(paths,'capture_inputs.sha256')
    print('OSZZSO: 6 readbacks, all 15 pairs byte equal, all exactly R3 cut')
    print('Each vs uncut R3 F',measures(dc),'signed vs T',overlap(dc,dt))
    print('132 exact logical draws, 6 physical bindings, flat controls. No performance inference.')
    print('Image bytes',4*NPIX,'per frame. R3 F and cut SHA-256',sha(a),sha(c))
if __name__=='__main__':main()
