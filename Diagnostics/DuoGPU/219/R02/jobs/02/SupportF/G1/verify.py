"""Small CPU source checks. Execute beside the three local sets. No MSL execution."""
from pathlib import Path
from collections import Counter
from itertools import product
from hashlib import sha256
import json
import re
import struct

from patch import F, transform, restore

HOME=Path(__file__).resolve().parent
CONTACT='street_contact'
PRIVATE='g1_f1_street_contact'
ROW='            metal::float4 b_7 = blocks[index_3];\n'
SKIP='''            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {
                continue;
            }
'''
GUARD='if ((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0)) {'
INVENTORY=[
    ('f1_landscape','g.eye',['_e5','_e27'],'across district_normal, derivatives'),
    ('f1_forward','g.eye.w',['_e2222','_e2260'],'mutually exclusive raw 51 and 52'),
    ('f1_forward','g.sun',['_e2439','_e2448'],'solar excluded'),
    ('fog','g.origin.y',['_e16','_e27'],'would carry over h0'),
    ('district_paving','g.eye.w',['_e197','_e203','_e218'],'pair in raw rounded 31, no dome witness'),
    ('facade_glass','g.optics.x',['_e88','_e94'],'same guard, glass and ray path excluded'),
    ('street_contact','j_1',['_e43','_e50'],'local loop snapshots across test, not table reads'),
]


def require(test,msg):
    if not test:
        raise ValueError(msg)


def negative(fn):
    try:
        fn()
    except ValueError:
        return 1
    raise AssertionError('mutation passed')


def body(s,name):
    token=' '+name+'(\n'
    require(s.count(token)==1,'not unique '+name)
    pos=s.index(token)
    return s[s.rindex('\n',0,pos)+1:s.index('\n}\n',pos)+3]


def inventory(s):
    out=[]
    for name,rhs,aliases,decision in INVENTORY:
        text=body(s,name)
        numbers=[]
        for alias in aliases:
            token=' '+alias+' = '+rhs+';'
            require(text.count(token)==1,alias)
            numbers.append(s.count('\n',0,s.index(text)+text.index(token))+1)
        out.append([name,rhs,numbers,decision])
    return out


def compare(parent,control,trial):
    old=body(parent,CONTACT)
    require('device type_15 const& blocks,' in old and
            'typedef metal::float4 type_15[1];' in parent,'read-only device type')
    require(old.count(ROW+SKIP)==1 and old.count('blocks[')==4,'unknown loads')
    require('uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);\n'+ROW+SKIP+
            '            metal::float4 halfSize = blocks[index_3 + 1u];' in old,'unexpected live range')
    require(sha256(old.rstrip('\n').encode()).hexdigest().startswith('e75fbff95c1e15ae'),'helper')
    require('f_2.part = 3.5;' in body(parent,'facade_fs') and
            body(parent,'facade_fs').count('= f1_landscape(')==1,'entry')
    require(body(parent,'f1_landscape').count('= f1_forward(')==1,'forward')
    for text in (control,trial):
        clone=body(text,PRIVATE)
        fwd=body(text,'f1_forward')
        require(text.count(PRIVATE)==2 and fwd.count(PRIVATE)==1 and
                (GUARD+'\n        metal::float3 _e2549 = '+PRIVATE+
                 '(p_72, dist_16, blocks, _buffer_sizes);') in fwd,'routing')
        require(text.replace(clone+'\n','',1).replace(PRIVATE,CONTACT)==parent,'out-of-scope drift')
        require(body(text,CONTACT)==old,'changed shared code')
    a,b=body(control,PRIVATE),body(trial,PRIVATE)
    require(a.replace(PRIVATE,CONTACT)==old,'split drift')
    require(control.replace(ROW+SKIP,SKIP+ROW,1)!=trial,'moved original shared load')
    require(b.count(SKIP+ROW)==1 and b.replace(SKIP+ROW,ROW+SKIP)==a,'non-load delta')
    # The position of the moved row is the sole token relocation. The last uses of the
    # index (halfSize) and b_7 (key) remain fixed. No later value moves into the branch.
    require(b.rfind('index_3')==b.index('index_3 + 1u]') and
            b.rfind('b_7')==b.index('b_7.xz, metal::float2(0.1721'),'liveness')


def machine(text,flags,epoch):
    # Interpret the three loads and continue in textual order, after an accepted tile.
    # Remaining arithmetic is identical by compare(). Compare its inputs in order.
    chunk=body(text,PRIVATE).split('uint index_3 = ',1)[1].split('metal::float2 u_6',1)[0]
    code=re.findall(r'blocks\[index_3(.*?)\]|(continue;)',chunk)
    ops=['guard' if ctrl else {None:0,'':0,' + 1u':1,' + 2u':2}[off] for off,ctrl in code]
    require(sorted(str(op) for op in ops)==['0','1','2','guard'],'unhandled memory action')
    evidence=[]
    reads=Counter()
    for i,bits in enumerate(flags):
        index=589824+i*3
        record={}
        for op in ops:
            if op=='guard':
                if struct.unpack('<f',struct.pack('<I',record[2]))[0]<0.0:
                    break
            else:
                reads[op]+=1
                record[op]=bits if op==2 else (epoch,index+op)
        else:
            evidence.append((record[0],record[1]))
    return evidence,[reads[k] for k in range(3)]


def fixtures(a,b):
    cases=0
    # All sign patterns through length 6. Mix zeros, subnormals, infinities and NaNs
    # as CPU branch probes only. No assertion about non-finite fast-math on hardware.
    data=[x for n in range(7) for x in product((0xbf800000,0x3f800000),repeat=n)]
    data += [(0,0x80000000,1,0x80000001,0x7f800000,0xff800000,0x7fc00000,0xffc00001)]
    for i,flags in enumerate(data):
        va,ra=machine(a,flags,i)
        vb,rb=machine(b,flags,i)
        n,m=len(flags),len(va)
        require(va==vb and ra==[n,m,n] and rb==[m,m,n],'record read sequence')
        cases+=1
    swapped=[]
    for id_,flags in enumerate(((0,0xbf800000),(0xbf800000,0),(0,0xbf800000),(0,0))):
        old=machine(a,flags,id_)[0]
        new=machine(b,flags,id_)[0]
        require(old==new and all(r[0][0]==id_ for r in new),'stale object')
        swapped.append(new)
    return cases,swapped


def run(key):
    source,control,trial=[(HOME/m/(key+'.metal')).read_bytes().decode() for m in ('off','split','on')]
    require(sha256(source.encode()).hexdigest()==F[key],'parent')
    compare(source,control,trial)
    require(transform(source)==source,'default')
    for m,file in zip(('off','split','on'),(source,control,trial)):
        require(transform(source,m)==file and restore(file)==source,m)
    failures=0
    for bad in (source+'\n',control,trial,source.replace('float _e61 = blocks','float _e61 = -blocks')):
        failures+=negative(lambda:transform(bad,'on'))
    failures+=negative(lambda:transform(source,'unknown'))
    changes=[(SKIP+ROW,(SKIP+ROW).replace('< 0.0','<= 0.0')),
             (SKIP+ROW,(SKIP+ROW).replace('index_3 + 2u','index_3 + 1u')),
             (SKIP+ROW,SKIP),('= '+PRIVATE+'(','= street_contact('),
             ('f_2.part = 3.5;', 'f_2.part = 3.0;'),
             ('metal::dfdy(p_36)','metal::dfdx(p_36)')]
    for old,new in changes:
        mutant=trial.replace(old,new,1)
        require(mutant!=trial,'mutation missing')
        failures+=negative(lambda:compare(source,control,mutant))
        failures+=negative(lambda:restore(mutant))
    cases,swaps=fixtures(control,trial)
    return dict(parent=F[key],source_diagnostics=inventory(source),negative_checks=failures,
                cpu_record_cases=cases,independent_snapshots=swaps,
                original_load_sites=re.findall(r'blocks\[(.+?)\]',body(source,CONTACT)),
                new_load_sites=re.findall(r'blocks\[(.+?)\]',body(trial,PRIVATE)),
                night_guard=body(source,'at_night').split(') {')[-1].strip().splitlines()[0],
                gpu_verified=False)


if __name__=='__main__':
    print(json.dumps({key:run(key) for key in F},indent=2))
