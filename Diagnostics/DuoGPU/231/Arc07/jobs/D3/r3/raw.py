"""Five fixed TILE readbacks, independent F/F replay pool, phase-separated arithmetic."""
from common import *
import numpy as np
def validate(folder,arm,serials,reps,warm,expected,files):
    root=M/folder
    for n in ('observed.csv','draws.csv','routes.csv','platform.txt'):files.add(root/n)
    platform=(root/'platform.txt').read_text().splitlines()
    assert platform[1]=='Arc07'
    obj=json.loads(platform[-1]);assert obj['actual']==obj['requested']=='F' and obj['partial']==''
    assert obj['libs']['daylight']['sha256']==F and obj['libs']['daylight']['origin']=='F'
    assert 'active=true' in obj['rt']
    observed=rows(root/'observed.csv');routes=rows(root/'routes.csv')
    by=lambda a:(int(a['serial']),int(a['rep']),a['role'])
    label=[(s,j,'read' if j>=warm else 'warm') for s in serials for j in range(reps+warm)]
    assert list(map(by,observed))==list(map(by,routes))==label,folder
    commands=hostrows(rows(root/'draws.csv'))
    ref=[(s,j,*cuts(d),0) for s in serials for j in range(warm,warm+reps) for d in expected[s]]
    assert commands==ref,('submission mismatch',folder)
    P={int(r['serial']):r for r in rows(R/'replay1/poses.csv')}
    for a,b in zip(observed,routes):
        assert a['sha']==b['shader']==F and a['library']==b['library']=='2'
        assert a['origin']=='F' and b['mode']==arm and b['pages']=='22' and b['active_draws']==b['switches']=='0'
        assert a['rt']==a['planar']=='true' and float(a['gpu_end'])>float(a['gpu_start'])>0
        s,j,role=by(a)
        assert all(f32(P[s][k])==f32(a[k]) for k in ['px','py','pz','eye_x','eye_y','eye_z'])
        assert abs(float(P[s]['t'])-float(a['t']))<=1.e-6
        if j and role=='read':assert a['charged']==a['uploads']=='0'
    return observed
def loadraw(p):
    r=p.read_bytes()
    assert len(r)==W*H*4
    return np.frombuffer(r,dtype=np.uint8).reshape(H,W,4),sha(r)
def find(a,b):
    y,x=np.nonzero(np.any(a!=b,axis=2))
    for row,col in zip(y.tolist(),x.tolist()):
        src=tuple(a[row,col].tolist());tgt=tuple(b[row,col].tolist())
        yield (col,row,src,tgt,tuple(v-u for u,v in zip(src,tgt)))
def signed(x): return max(map(abs,x))
def run():
    files={J/'raw.py',J/'common.py',J/'scope.md',R/'host_signed.csv',R/'replay1/poses.csv',R/'expected_f.csv',R/'expected_tile.csv',
           D/'analysis/stage1/points.csv',D/'analysis/lab2a/signed.csv',A/'bench219/F/daylight.metal'}
    assert sha((A/'bench219/F/daylight.metal').read_bytes())==F
    f=groups(R/'expected_f.csv');t=groups(R/'expected_tile.csv')
    lock=tuple(sorted(f)); assert len(lock)==123
    allfiles=defaultdict(list); stamps=[];roll=[];stats=[];evidence=[]
    # stage1 adds blits in a separate host. Its records retain separate labels.
    for name in ['r2b-f','r2b-f2','r2b-tile','r2b-f3','r2p-f','r2p-f2','r2c-f','r2c-f2','ff123-a','ff123-b','ff123-c','ff8-a','ff8-b',
                 'stage1-ref1','stage1-ref2','stage1-a','stage1-b','stage1-c']:
        arm='TILE' if name=='r2b-tile' else 'F'
        if name.startswith(('r2b','r2p')):ids,reps,warm=fixed,1,1
        elif name.startswith('ff8'):ids,reps,warm=tuple(sorted({*fixed,523,524,525,557,558,559})),8,0
        else:ids,reps,warm=lock,1,0
        e=t if arm=='TILE' else f
        sample=validate(name,arm,ids,reps,warm,e,files)
        stats.append((name,arm,len(ids),reps,warm,sum(len(e[i]) for i in ids)*reps))
        for a in sample:
            if a['role']=='read':
                s,j=int(a['serial']),int(a['rep'])
                allfiles[s].append((name,j,arm,M/name/f'{s}-{j:04}.bgra'))
        if name.startswith('r2b'):stamps.append(sample)
    for a,b in zip(stamps,stamps[1:]):
        assert float(a[-1]['gpu_end'])<float(b[0]['gpu_start'])
        assert all(all(x[k]==y[k] for k in ('serial','rep','role','uploads','charged','planar','t','px','py','pz','eye_x','eye_y','eye_z')) for x,y in zip(a,b))
    for s in fixed:
        c=iter(t[s]);n=0
        for j,parent in enumerate(f[s]):
            p,a,b,w=cuts(parent)
            assert 0<=a<b and a%3==b%3==0 and w in [2,4] and parent['byte_offset']==w*a
            k=a;count=0
            while k<b:
                d=next(c);r,x,y,v=cuts(d)
                assert p==r and x==k and x<y<=b and y%3==0 and w==v and d['f_draw0']==j
                assert d['byte_offset']==x*w and (x*w)%w==0 and d['draw0']==n
                k=y;n+=1;count+=1
            assert k==b
            roll.append([s,p,j,a,b,w,a*w,count,n-count,n-1])
        assert next(c,None)==None
    dif=[];drift=[];finger=[];near=Counter()
    for s in lock:
        # The first sample is only a deterministic coordinate reference. Keep all distinct F values.
        lst=allfiles[s]
        ref=next(x for x in lst if x[2]=='F')
        a,h=loadraw(ref[-1]);variants=defaultdict(list)
        for name,j,arm,p in lst:
            b,hb=loadraw(p)
            group='post+blits' if name in {'stage1-a','stage1-b','stage1-c'} else 'post'
            if arm=='F':variants[hb].append((name,j))
            evidence.append((s,name,j,arm,group,hb))
            if h==hb:
                assert np.array_equal(a,b)
                continue
            for x,y,v,u,d in find(a,b):
                if arm=='TILE':
                    dif.append([s,x,y,*v,*u,*d,signed(d)])
                else:
                    assert name not in ('r2b-f','r2b-f2','r2b-f3')
                    drift.append([s,x,y,ref[0],ref[1],name,j,group,*v,*u,*d,signed(d)])
        if s in fixed or len(variants)>1:
            finger.append([s,sum(map(len,variants.values())),len(variants),' '.join(map(str,sorted([len(v) for v in variants.values()],reverse=True)))])
    signedraw=[[int(v) for k,v in d.items() if k!='fixed'] for d in rows(R/'host_signed.csv')]
    assert dif==signedraw and len(dif)==2112
    delta={(s,x,y):row[-5:-1] for row in dif for s,x,y in [row[:3]]}
    ffkeys={(s,x,y) for s,x,y,*_ in drift}
    pool=set()
    for row in rows(D/'analysis/stage1/points.csv'):
        if row['layer']=='post':pool.add(tuple(int(row[k]) for k in ('serial','x','y')))
    for row in rows(D/'analysis/lab2a/signed.csv'):
        if row['left'].startswith(('r2c-f','ff')) and row['right'].startswith(('r2c-f','ff')):
            pool.add(tuple(int(row[k]) for k in ('serial','x','y')))
    assert ffkeys==pool
    for s,x,y in sorted(ffkeys):
        for (q,u,v),d in delta.items():
            if q==s:near[s]+=int(max(abs(x-u),abs(y-v))<=4)
    table('host_groups.csv','folder,mode,positions,reads_per_serial,warm_per_serial,matched_submission_rows',stats)
    table('coverage.csv','serial,page,draw0,first,end,width,offset,n_children,tile_draw0,tile_draw_last0',roll)
    table('tile_points.csv','serial,x,y,fB,fG,fR,fA,tB,tG,tR,tA,dB,dG,dR,dA,peak',dif)
    table('ff_points.csv','serial,x,y,ref,ref_rep,run,rep,extra,fB,fG,fR,fA,vB,vG,vR,vA,dB,dG,dR,dA,peak',drift)
    table('ff_groups.csv','serial,total_F,unique_F,group_sizes',finger)
    table('host_files.csv','serial,run,rep,mode,readback,sha256',evidence)
    table('queries.csv','serial,x,y,tile,drift',[[*k,int(k in delta),int(k in ffkeys)] for k in sorted(ffkeys|set(delta))])
    listed(files,'raw_inputs.sha256')
    print(len(evidence),'post BGRA files',len(delta),'TILE pixels',len(ffkeys),'F/F pixels',len(set(delta)&ffkeys),'same serial+x+y',sum(near.values()),'pairs within 4 centers')
    print((J/'ff_groups.csv').read_text())
if __name__=='__main__':run()
