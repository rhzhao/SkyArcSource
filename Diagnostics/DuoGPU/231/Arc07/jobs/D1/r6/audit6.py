"""Independent row-wise check against selected raw buffers. No worker imports or external reducers."""
from pathlib import Path
from collections import Counter,defaultdict
from itertools import combinations
import math,os,struct,csv,sys,hashlib
BASE=Path(__file__).resolve().parent
D=BASE.parents[2]
M=D/'maclab'
OLD=BASE.parent/'r5'
arms=('n62-N','n63-C','n64-N')
components='key lx ly lz dx0 dx1 dx2 dy0 dy1 dy2 nx ny nz footprint paintW'.split()
LOCK='5b7f7ddbbfe4e9d38915ba09727e917c78f30adf5039a53c7176ebc2c9e8d2ef'
def csvrows(file):
    with Path(file).open()as f:return list(csv.DictReader(f))
def write(file,cols,v):
    head=cols.split();assert len(set(head))==len(head)
    with Path(file).open('x')as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(head)
        for row in v:
            assert len(row)==len(head),(file,len(row),len(head))
            w.writerow(row)
def key(row):return int(row['x']),int(row['y'])
def sample_table(p,positions,stride):
    # Seeking by row and slicing individual pixels is independent of the direct per-pixel reader.
    selected=defaultdict(list);a={}
    for x,y in positions:selected[y].append(x)
    with p.open('rb')as f:
        for y,xs in sorted(selected.items()):
            f.seek(y*(1536*stride))
            row=f.read(1536*stride);assert len(row)==1536*stride
            for x in xs:a[x,y]=row[stride*x:stride*(x+1)]
    return a
def norm(v):return math.sqrt(sum(a*a for a in v))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(x,y):return (x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
def unit(v):return tuple(t/norm(v)for t in v)
def arithmetic(p,x,y):
    c=cross(y,x)
    if dot(p,c)>0:c=tuple(-q for q in c)
    assert dot(c,c)>1e-18
    return unit(c)
def angle(x,y):return math.degrees(math.atan2(norm(cross(x,y)),dot(x,y)))
def finite(k):return struct.unpack('<f',struct.pack('<f',k))[0]
def blob(v):return b''.join(struct.pack('<f',f)for f in v)
def diff(a,b):return tuple(finite(x-y)for x,y in zip(a,b))
def readrun(arm,t,targets,allq):
    src=M/arm;f=f'558-{t:04d}'
    p={tag:sample_table(src/'data'/(f+'-'+tag+'.bin'),allq if tag=='a'else targets,size)for tag,size in [('a',16),('b',16),('c',16),('d',8),('e',4),('mainZ',4)]}
    m=sample_table(src/'main'/(f+'.bgra'),targets,4)
    k={q:int.from_bytes(a[:4],'little')for q,a in p['a'].items()}
    return {q:(b''.join(p[tag][q]for tag in 'abcde'),m[q],p['mainZ'][q])for q in targets},k
def footprint(x,y):return max(.01,math.sqrt(sum((abs(i)+abs(j))**2 for i,j in zip(x,y))))
def signature(qs,fn):
    h=hashlib.sha256()
    for x,y in sorted(qs,key=lambda q:(q[1],q[0])):
        h.update(struct.pack('<HH',x,y));h.update(fn((x,y)))
    return h.hexdigest()
def check():
    assert sys.dont_write_bytecode and __debug__ and Path.cwd().parent==BASE
    assert Path(os.environ['TMPDIR'])==BASE/'tmp'
    assert hashlib.sha256((M/'normal6-result-lock.sha256').read_bytes()).hexdigest()==LOCK
    registered={key(r):r for r in csvrows(OLD/'detail/quad_lanes.csv')}
    targets={q for q,r in registered.items()if r['target']=='1'}
    assert len(registered)==284 and len(targets)==258
    sets={'all':targets,**{name:{q for q in targets if registered[q][k]=='1'}for k,name in [('historical','i02'),('color','W8'),('trace','W37')]}}
    for k in ('inside','diagonal','diagonal_plus_other','other_edge'):sets[k]={q for q in targets if registered[q]['group']==k}
    original={(r['run'],int(r['rep']),key(r)):r for r in csvrows('samples.csv')}
    assert len(original)==3096
    byread=[];controls=[];angles=[];checks=[];neighbors=[];cases=[];exposure=[];groups=Counter();same_group=defaultdict(list)
    for arm in arms:
        readings=[]
        index=csvrows('registration.csv')
        for t in range(4):
            src,keyplane=readrun(arm,t,targets,registered)
            for q,word in keyplane.items():
                high,left=divmod(word,2**31);material,addr=divmod(left,2**24);page,prim=divmod(addr,2**19)
                a=registered[q]
                assert f'{page}/{prim*3}/{material}'==a['actual']
                if q not in targets:continue
                plane,main,z=src[q]
                assert (high,page,material)==(int(arm!='n63-C'),7,32)
                k=prim*3
                assert k in (238392,238395,238440,238443)
                if arm=='n63-C':assert plane[4:]==bytes(56)
                recorded=original[arm,t,q]
                assert plane==b''.join(int(recorded[col],16).to_bytes(4,'little')for col in components)
                assert main==bytes(int(recorded[col])for col in 'BGRA')
                assert z==int(recorded['z_bits']).to_bytes(4,'little')
                assert int(recorded['first'])==k and recorded['group']==a['group']
                assert recorded['identity_match']==recorded['group_match']=='1'
                groups[arm,t,a['group']]+=1
            readings.append(src)
            for name,qs in sets.items():
                norms=arm!='n63-C'
                signatures=[signature(qs,fn)for fn in (
                    lambda q:(keyplane[q]%2**31).to_bytes(4,'little'),
                    lambda q:src[q][1],lambda q:src[q][2],
                    lambda q:src[q][0])]
                byread.append((arm,t,name,len(qs),*signatures))
                same_group[name,t].append((arm,signatures))
            if arm=='n63-C':continue
            vectors={q:struct.unpack_from('<14f',p[0],4)for q,p in src.items()}
            motions=Counter();bad=set()
            for q,v in sorted(vectors.items(),key=lambda z:z[0][::-1]):
                p,dx,dy,n=v[:3],v[3:6],v[6:9],v[9:12]
                first=registered[q]['actual'].split('/')[1];group=registered[q]['group']
                assert v[13]==32. and all(map(math.isfinite,v))
                actual=arithmetic(p,dx,dy)
                normal_delta=angle(actual,n);fp_delta=abs(footprint(dx,dy)-v[12])
                assert dot(n,p)<0.
                estimates=[];statuses=[]
                x,y=q
                for axis,d,lo,hi in (('x',dx,(x-x%2,y),(x-x%2+1,y)),('y',dy,(x,y-y%2),(x,y-y%2+1))):
                    if lo not in targets or hi not in targets:
                        motions[axis,'excluded']+=1
                        estimates.append(None);statuses.append('outside')
                        continue
                    relation='same'if keyplane[lo]==keyplane[hi]else'cross'
                    pred=diff(vectors[hi][:3],vectors[lo][:3]);estimates.append(pred)
                    exact=blob(pred)==blob(d);r='equal'if exact else'different'
                    motions[axis,relation,r]+=1
                    statuses.append(relation+'_'+r)
                    if not exact:bad.add(q)
                valid=all(v is not None for v in estimates)
                if valid:
                    alt=arithmetic(p,*estimates);err=angle(alt,n);footerr=abs(footprint(*estimates)-v[12])
                else:err=footerr=None
                angles.append((arm,t,*q,first,group,*statuses,normal_delta,fp_delta,err,footerr,int(q in sets['i02']),int(q in sets['W8']),int(q in sets['W37'])))
            for lab,qs in sets.items():
                subset=bad&qs
                neighbors.append((arm,t,lab,len(qs),len(subset),' '.join(str(x)+','+str(y)for x,y in sorted(subset,key=lambda q:q[::-1]))))
            for axis in ('x','y'):
                v=[motions[axis,relation,state]for relation in ('same','cross')for state in ('equal','different')]
                checks.append((arm,t,axis,*v,motions[axis,'excluded']))
        for name,qs in sets.items():
            for a,b in combinations(range(4),2):
                for idx in (0,1,2):
                    assert all(readings[a][q][idx]==readings[b][q][idx]for q in qs)
                controls.append((arm,a,b,name,len(qs),0,0,0))
    for (name,t),records in sorted(same_group.items()):
        assert len(records)==3
        for j in range(3):assert len({r[j]for k,r in records})==1
        assert records[0][1][3]==records[2][1][3]
    assert all(int(row['word_mask'])==0 and all(int(row[k])==0 for k in 'dR dG dB dA dz_bits'.split())for row in csvrows('pairs.csv'))
    assert len(csvrows('pairs.csv'))==7740
    assert len(csvrows('changes.csv'))==len(csvrows('signed.csv'))==0
    write('selected_hashes.csv','run rep scope count identity_only_sha bgra_sha depth_sha all_words_sha',byread)
    write('raw_equal.csv','run left_rep right_rep scope count observed_different bgra_different depth_different',controls)
    write('spatial_control.csv','run rep x y first group horizontal vertical angle_recorded_deg footprint_recorded_abs angle_visible_deg footprint_visible_abs i02 W8 W37',angles)
    write('spatial_misses.csv','run rep scope size miss_positions coordinates',neighbors)
    write('spatial_axes.csv','run rep axis same_equal same_unequal cross_equal cross_unequal excluded',checks)
    print('verified row slices, 3 x 4 x 258 plus 26 key-only context corners,',len(byread),'group fingerprints')
    print('verified all 7740 pair-coordinate records, no differences on the observed fields')
    print('compared visible-neighbor differences to measured N for',len(angles),'sample-reads')
if __name__=='__main__':check()
