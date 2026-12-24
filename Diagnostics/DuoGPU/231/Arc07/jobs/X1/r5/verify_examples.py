"""Scalar readback and destructive controls. Standard library only, no shared parser."""
import csv, hashlib, json, math, struct,sys,zlib
from pathlib import Path
from collections import Counter,defaultdict
if not __debug__ or not sys.dont_write_bytecode:raise ValueError('Use python3 -B, never -O')
R=Path(__file__).resolve().parent
M=R.parents[2]/'maclab'
P=R.parents[2]/'work/labw2'
def table(file):
    with (R/file).open() as fp:return list(csv.DictReader(fp))
def sha(data):return hashlib.sha256(data).hexdigest()
def peek(p,index,size):
    with p.open('rb') as fp:
        fp.seek(index*size)
        data=fp.read(size)
        assert len(data)==size
        return data
def integer(h):return int(h,16)
def floatword(i):return struct.unpack('<f',struct.pack('<I',i))[0]
def word(x):return struct.unpack('<I',struct.pack('<f',x))[0]
NAMES='key bound start_x start_y start_z dir_x dir_y dir_z first ordered terrain first_depth ordered_depth exposure terrain_d'.split()
def take(g,s,x,y,r):
    directory=M/g
    prefix=f'{s}-{r:04}'
    ix=x+1536*y
    bgra=peek(directory/'main'/(prefix+'.bgra'),ix,4).hex()
    file=lambda t:directory/'data'/(prefix+'-'+t+'.bin')
    depth=struct.unpack('<I',peek(file('mainZ'),ix,4))[0]
    if g[-1]=='F':return bgra,depth,[]
    slots=b''.join(peek(file(a),ix,n) for a,n in zip('abcde',[16,16,16,8,4]))
    return bgra,depth,list(struct.unpack('<15I',slots))
def raw_rows():
    done=0
    for path in ('formal-records.csv','repeat-records.csv','W_cross_words.csv'):
        for r in table(path):
            b,z,v=take(r['group'],*[int(r[k]) for k in ('serial','x','y','rep')])
            assert b==r['bgra'] and z==integer(r['mainZ'])
            if not v:assert all(r[k]=='' for k in NAMES)
            else:assert v==[integer(r[k]) for k in NAMES]
            done+=1
    return done

def check_word(w,role,src,commands):
    if not w[0]:return not any(w)
    head=w[0]
    branch,rest=divmod(head,2**31)
    tag,geom=divmod(rest,2**24)
    page,t=divmod(geom,2**19)
    if tag==127 or not (1<=page<=22) or t>=len(src[page]) or src[page][t]!=tag:return False
    if sum(pg==page and begin<=3*t<end for pg,begin,end in commands)!=1:return False
    if role=='C':return not branch and not any(w[1:])
    if bool(branch)!=(tag in (32,37,63)):return False
    if not branch:return not any(w[1:])
    if not w[1]:return not any(w[1:13]+w[14:])
    first=w[8];ord1=w[9]&0x3fffffff
    if first==0x80000000:
        if w[9]!=0x80000000 or w[11] or w[12]:return False
    else:
        if not 1<=first<=3720158 or not 1<=ord1<=3720158:return False
        if not 0<floatword(w[12])<=floatword(w[11])<=floatword(w[1]):return False
        if w[12]==w[11] and ord1>first:return False
    terr=w[10]
    if terr==0:return w[14]==0
    if terr==0x80000000:
        return w[14]!=0 and (not (w[9]&0x40000000) or w[12]==w[14])
    if not 0x40000001<=terr<=0x40000000+1318380:return False
    if floatword(w[14])<6:return False
    if w[9]&0x40000000 and floatword(w[14])>max(floatword(w[12]),6.00101):return False
    return True
def sampled_hits():
    data=zlib.decompress((R/'tags.z').read_bytes())
    src={}
    for r in table('pages.csv'):
        base=int(r['tag_byte_offset'])
        block=data[base:base+int(r['triangles'])]
        assert sha(block)==r['tag_sha']
        src[int(r['page'])]=block
    observed={};checks=0
    for label,g in [('smoke','obs02-W'),('formal','obs2-W'),('repeat','obs4-W')]:
        draws=defaultdict(list)
        for r in table(M/g/'draws.csv'):
            if r['rep']=='0':
                draws[int(r['serial'])].append(tuple(int(r[h]) for h in ('page','first_index','end_index')))
        for r in table(label+'-hit_cases.csv'):
            s,x,y,j=(int(r[h]) for h in ('serial','x','y','representative'))
            b,z,w=take(g,s,x,y,j)
            assert w==[integer(r[k]) for k in NAMES]
            assert check_word(w,'W',src,draws[s])
            observed.setdefault(r['reason'],(w,draws[s]))
            checks+=1
        for r in table(label+'-bit_cases.csv'):
            s,x,y=(int(r[h]) for h in ('serial','x','y'))
            b,z,w=take(g,s,x,y,0)
            assert w[0]==integer(r['key']) and check_word(w,'W',src,draws[s])
            if label=='formal':
                b1,z1,w1=take('obs3-C',s,x,y,0)
                assert z==z1 and w1[0]==(w[0]&0x7fffffff) and check_word(w1,'C',src,draws[s])
            checks+=1
    tests={}
    def alter(tag,sample,i,new):
        w,d=observed[sample]
        bad=w.copy();bad[i]=new(w)
        assert bad!=w
        tests[tag]=not check_word(bad,'W',src,d)
    alter('invalid_mat127','order_changed',0,lambda w:w[0]|0x7f000000)
    alter('page0','order_changed',0,lambda w:w[0]&0xff07ffff)
    alter('false_non_glass','order_changed',0,lambda w:w[0]^0x80000000)
    alter('reverse_equal_depth_order','order_changed',9,lambda w:0x40000000+w[8]+1)
    alter('miss_has_hit_depth','both_miss',11,lambda w:word(1.))
    alter('miss_keeps_wrong_cap','terrain_miss_retains_bound',14,lambda w:w[12]+1)
    alter('adopt_farther_terrain','terrain_supersedes_city',14,lambda w:word(floatword(w[12])+1.))
    alter('zero_receiver_leaks_payload','order_changed',0,lambda w:0)
    w,d=observed['order_changed']
    tests['missing_command']=not check_word(w,'W',src,[])
    tests['duplicate_command']=not check_word(w,'W',src,d+d)
    tests['control_has_unsupported_flag']=not check_word([w[0]]+[0]*14,'C',src,d)
    tests['all_zero_accepted']=check_word([0]*15,'W',src,d)
    # Destructive reductions must actually produce the recorded collisions.
    rows=table('formal-bit_cases.csv')
    for label,bit in [('lost_tri_bit18',18),('lost_page_bit4',23)]:
        x,y=[integer(r['key']) for r in rows if r['serial']=='211' and r['reason']==label]
        tests[label]=x!=y and x&~(1<<bit)==y&~(1<<bit)
    tests['wrong_clamp_65_to_glass']=any(int(r['mat'])==65 and r['glass']=='0' and min(int(r['mat']),63)==63 for r in rows)
    assert all(tests.values())
    return checks,tests

def scalar_patch():
    # Direct solution of h=A+B*x+C*z on each half-cell. No NumPy/cross products.
    data=(P/'graphics/assets/atlas148/grade.f32').read_bytes()
    def height(x,z):
        k=((z+5536)//16*292+(x-64)//16)*8
        return struct.unpack_from('<f',data,k)[0]
    pts={(int(r['x']),int(r['y']),int(r['rep'])):r for r in table('relief_local.csv')}
    max_steps=0;matched=0;coincident=0
    for (x,y,j),r in pts.items():
        col,depth,v=take('obs4-W',558,x,y,j)
        ox,oy,oz,dx,dy,dz=[floatword(w) for w in v[2:8]]
        candidates=[]
        for u in range(2848,3168,32):
            for z in range(-3552,-3296,32):
                a,b,c,d=height(u,z),height(u+32,z),height(u,z+32),height(u+32,z+32)
                for i,(q,slope_x,slope_z) in enumerate([(a,(b-a)/32,(c-a)/32),(b+c-d,(d-c)/32,(d-b)/32)]):
                    if max((a,b,c) if not i else (b,c,d)) < -9:continue
                    dist=(q+(ox-u)*slope_x+(oz-z)*slope_z-oy)/(dy-slope_x*dx-slope_z*dz)
                    a1,b1=ox-u+dist*dx,oz-z+dist*dz
                    if dist<6 or not(0<=a1<=32 and 0<=b1<=32):continue
                    if int(a1+b1>32)!=i:continue
                    candidates.append((dist,u,z,i))
        d,u,z,i=min(candidates)
        assert (u,z,i)==tuple(int(r[k]) for k in ('cell_x','cell_z','half'))
        assert abs(d-float(r['computed_distance_m']))<1e-8
        steps=word(d)-v[14]
        assert steps==int(r['signed_F32_steps'])
        max_steps=max(max_steps,abs(steps));matched+=1;coincident+=int(r['changed'])
    return dict(rays=matched,coincident=coincident,max_steps=max_steps)
def old_counterexample():
    root=M/'x1r2-01'
    j=5*128+27
    records={}
    for key in ['direct0.detail','bc3.detail','record16.record','direct0.record','bc3.record']:
        records[key]=struct.unpack('<4I',peek(root/(key+'.raw'),j,16))
    f=records['direct0.detail'];g=records['bc3.detail']
    assert records['direct0.record']==records['bc3.record']
    assert f[1]==g[1]==40 and f[3]==g[3]==0x3a313bd2
    assert f[0]==0x42200000 and g[0]==f[0]+1 and f[2]==40 and g[2]==100
    assert records['record16.record']==(0x0f01b863,0x3ebecb54,0x3f0b59ae,0x3daa0540)
    return True
if __name__=='__main__':
    samples,controls=sampled_hits()
    info=dict(record_rows=raw_rows(),cases=samples,controls=controls,grade=scalar_patch(),old_gate=old_counterexample())
    print(json.dumps(info,sort_keys=True,indent=2))
