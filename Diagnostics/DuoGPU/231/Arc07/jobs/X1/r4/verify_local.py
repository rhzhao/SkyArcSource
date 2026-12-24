"""Independent scalar verifier. No NumPy, renderer or GPU. Input is the exported data."""
import csv, hashlib, json, math, struct, zlib
from collections import Counter
from pathlib import Path
R=Path(__file__).resolve().parent
if not __debug__:raise ValueError('Do not run with -O')
def read(name):return (R/name).read_bytes()
def sha(data):return hashlib.sha256(data).hexdigest()
def rows(name):
    with (R/name).open() as fp:return list(csv.DictReader(fp))
def F(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def u32(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def xyz(q,mode):
    x,y,z,w=q
    assert w>z>0
    def f(a,scale):
        t=a/w
        if mode=='raw64':return scale*(1+t)
        if mode=='snap64':u=scale*(1+t)
        elif mode=='screen32':u=F(scale*(1+t))
        elif mode=='ndc_once':u=F(scale+scale*F(t))
        elif mode=='ndc_steps':u=F(scale*F(1+F(t)))
        else:raise ValueError(mode)
        return round(u*256.)/256.
    return f(x,768.),f(-y,540.5),z/w
def det(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
def triangle(v,pt):
    # Normalize orientation by swapping endpoints, preserving source identity.
    a,b,c=v
    area=det(a,b,c)
    if not area:return
    if area<0:a,b=b,a;area=-area
    e=[]
    for s,t in [(b,c),(c,a),(a,b)]:
        d=det(s,t,pt)
        if d<0 or (d==0 and not (t[1]<s[1] or (t[1]==s[1] and t[0]>s[0]))):return
        e.append(d)
    return u32(((e[0]*a[2]+e[1]*b[2])+e[2]*c[2])/area)
def unpack(prefix,name):
    package=json.loads(read(name+'.json'))
    stream=zlib.decompress(read(name+'.z'))
    draws={(int(r['serial']),int(r['draw0'])):r for r in rows(('same-' if prefix=='same' else '')+'draws.csv')}
    output={}
    for label,lay in package['layout'].items():
        serial=int(label)
        part=stream[lay['offset']:lay['offset']+lay['bytes']]
        assert sha(part)==lay['sha256']
        result=[]
        for item in struct.iter_unpack('<9i12f9f',part):
            pg,start,tag,face,draw,layer,i0,i1,i2=item[:9]
            rec=draws[serial,draw]
            assert int(rec['page'])==pg and int(rec['layer'])==layer
            assert int(rec['first'])<=start<int(rec['end']) and start%3==0
            assert (i1-i0,i2-i0) in ((1,2),(2,3))
            key=f'{(pg<<24)|(start//3+1):08x}'
            clip=(item[9:13],item[13:17],item[17:21])
            clipped=any(abs(q[0])>q[3] or abs(q[1])>q[3] for q in clip)
            result.append((key,tag,clip,clipped))
        identities=[r[0] for r in result]
        assert identities==sorted(set(identities))
        output[serial]=result
    return output
def check(prefix,name):
    package=unpack(prefix,name)
    test=rows(prefix+'-variants.csv')
    bykey={(int(r['serial']),int(r['x']),int(r['y']),r['test']):r for r in test}
    stacks={}
    for r in rows(prefix+'-stack.csv'):
        key=(int(r['serial']),int(r['x']),int(r['y']))
        stacks.setdefault(key,[]).append((r['key'],r['D32'],int(r['tag'])))
    shifts={'shift_left':(-1/512,0),'shift_right':(1/512,0),'shift_up':(0,-1/512),'shift_down':(0,1/512)}
    tests=0
    for s,src in package.items():
        coords=sorted({(x,y) for sn,x,y,mode in bykey if s==sn})
        for mode in ['raw64','snap64','screen32','ndc_once','ndc_steps']:
            # Orthogonal check of uncut triangles. A clipped triangle must
            # never produce a hit in these 80 samples, even before clipping.
            geometry=[(key,tag,[xyz(q,mode) for q in clip],cut) for key,tag,clip,cut in src]
            cases={mode:(0,0)}
            if mode=='screen32':cases.update(shifts)
            for label,(dx,dy) in cases.items():
                for x,y in coords:
                    ref=bykey[s,x,y,label]
                    pt=(x+.5+dx,y+.5+dy)
                    covered=[]
                    for k,(key,tag,v,clipped) in enumerate(geometry):
                        depth=triangle(v,pt)
                        if depth is None:continue
                        assert not clipped
                        covered.append((depth,k,key,tag))
                    covered.sort(reverse=True)
                    records=[(k,f'{z:08x}',tag) for z,j,k,tag in covered]
                    if mode=='raw64':assert records==stacks[s,x,y]
                    assert len(records)==int(ref['hits'])
                    assert records[0]==(ref['front'],ref['D32'],int(ref['tag']))
                    if len(records)>1:
                        assert records[1]==(ref['runner'],ref['second_D32'],int(ref['second_tag']))
                    if ref['measured_D32']:
                        depth=int(ref['measured_D32'],16)
                        assert covered[0][0]-depth==int(ref['front_minus_measured'])
                    tests+=1
    assert tests==len(test)
    return dict(points=len(stacks),cases=tests,raw_coverage_rows=sum(map(len,stacks.values())),mismatch=0)
def earlier():
    # Previous frozen single-pixel perturbation with a known depth inversion.
    prior=json.loads((R.parent/'r3/exception.json').read_text())['data']
    samples={k:v['clip'] for k,v in prior['originals'].items()}
    actual={}
    for mode in ['raw64','snap64','screen32','ndc_once','ndc_steps']:
        covered={}
        for key,q in samples.items():
            d=triangle([xyz(v,mode) for v in q],(737.5,674.5))
            if d is not None:covered[key]=d
        assert len(covered)==4
        actual[mode]=covered['0f0676b3']-covered['0f01cb2f']
    assert list(actual.values())==[36,71,-8,-8,71]
    return actual

def destroy():
    # Controls: eliminate the first candidate, poison the raw tag, and test
    # a real non-difference that is close enough to flip a shared diagonal.
    def variant(prefix,s,x,y,label):
        a,=[r for r in rows(prefix+'-variants.csv') if (int(r['serial']),int(r['x']),int(r['y']),r['test'])==(s,x,y,label)]
        return a
    raw=variant('x550',550,1470,506,'raw64')
    t=[r for r in rows('x550-stack.csv') if (int(r['serial']),int(r['x']),int(r['y']))==(550,1470,506)]
    remaining=[a for a in t if a['key']!=raw['front']]
    assert len(remaining)==len(t)-1 and remaining[0]['key']==raw['runner']
    assert raw['tag']=='32' and remaining[0]['tag']=='33' and int(raw['gap_ULP'])==186254
    a=variant('x550',550,1460,509,'raw64')
    b=variant('x550',550,1460,509,'screen32')
    assert a['front']==b['front'] and a['tag']==b['tag']=='33' and a['changed']=='0'
    assert a['route']!=b['route'] and (a['raw_hex'],b['raw_hex'])==('42040001','42040000')
    u=variant('same',558,242,708,'screen32')
    v=variant('same',558,242,708,'shift_up')
    assert (u['front'],v['front'])==('0701367a','07013679') and u['changed']=='0' and u['tag']==v['tag']=='32'
    f=variant('x550',530,1333,431,'raw64')
    g=variant('x550',530,1333,431,'screen32')
    assert f['front']==g['front'] and f['runner']!=g['runner']
    raw550={(r['run'],r['x'],r['y']):tuple(int(r[k]) for k in 'BGRA') for r in rows('rgba_evidence.csv') if r['serial']=='550'}
    pts=[(x,y) for (run,x,y) in raw550 if run=='x550a-N']
    assert len(pts)==20
    assert all(raw550['x550a-D',x,y]==raw550['x550a-F1',x,y]!=raw550['x550a-N',x,y] for x,y in pts)
    return dict(omit_front_550_1470_506=[raw['front'],remaining[0]['key']],same_foreground_different_runner_530_1333_431=[f['runner'],g['runner']],
                CPU_branch_change_unchanged_neighbour_550_1460_509=[a['route'],b['route']],
                CPU_shifted_neighbour_558_242_708=[u['front'],v['front']],isolated_N_changes_550=len(pts))
def run():
    info={}
    for name in ('cohort','same-cohort','audit'):
        digest=json.loads(read(name+'.json'))
        for artifact,record in digest['artifacts'].items():
            raw=read(artifact)
            assert len(raw)==record['bytes'] and sha(raw)==record['sha256']
    info['x550']=check('x550','cohort')
    info['i02']=check('same','same-cohort')
    info['R3_control_depth_gap_ULP']=earlier()
    info['negative_controls']=destroy()
    print(json.dumps(info,indent=2,sort_keys=True))
if __name__=='__main__':run()
