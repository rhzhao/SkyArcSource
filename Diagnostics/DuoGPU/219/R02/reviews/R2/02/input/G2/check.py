"""G2 R2 — only static assembly and CPU-fixture extraction in this folder."""
from pathlib import Path
from hashlib import sha256
from difflib import unified_diff
import re
import struct
import patch
import audit
import sve
import hit_pair


def reject(call,*args,**kwargs):
    try:
        call(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError(f'invalid input accepted by {call.__name__}')


def delta(a,b):
    return ''.join(unified_diff(a.splitlines(True),b.splitlines(True),'before','after',n=2))


def check_host():
    baseline=patch.BASE/'baseline'
    original=(baseline/'src218/graphics/src/apple/trace.rs').read_text()
    assert patch.trace_source(original)==original
    reject(patch.trace_source,original+' ')
    reject(patch.apply,baseline/'src218')
    reject(patch.apply,patch.BASE/'work/app','replay')
    reject(patch.apply,patch.BASE/'work/app','sve')
    for mode,core,method in (('replay','gb219.rs',patch.REPLAY_METHOD),('sve','sve219.rs',patch.SVE_METHOD)):
        host=patch.trace_source(original,mode)
        assert host.index('g2_generation != 0') < host.index('g2::build(') < host.index('Rays::build_buffer(d, q, gate, points, total)')
        assert host.count('g2::build')==1 and host.count('concatenate(')==2
        if mode=='replay':
            assert 'self.rays.triangles(),\n            self.vehicle' in host
        reject(patch.trace_source,host,mode)
        Path('tmp/'+mode+'_trace.rs').write_text(host)
        Path(mode+'.diff').write_text(delta(original,host))
        Path('tmp/'+core).write_text(Path(core).read_text())
        Path('tmp/generation.rs').write_text(Path('generation.rs').read_text())
        build = host[host.index('        let points = concatenate('):host.index('        drop(marks);')+len('        drop(marks);')]
        concat = host[host.index('fn concatenate<T:'):host.index('/// Triangle budget from')]
        stub=Path('host_fixture.rs').read_text()
        assertions = '''assert!(off.g2_replay_sizes(1).is_none());
    assert_eq!(b.g2_replay_sizes(2),Some([2,80,b.g2_generation,2]));
    assert_eq!(c.g2_replay_sizes(3),Some([2,32,c.g2_generation,3]));
    assert_eq!(a.surfaces.words()[8],5);
    assert_eq!(b.surfaces.words()[8],0);
    assert_eq!(b.surfaces.words()[16],b.g2_generation);
    assert_eq!(run(66000.,0).unwrap().surfaces.words(),off.surfaces.words());''' if mode=='replay' else '''assert_eq!(off.g2_bytes(),32);
    assert_eq!(a.g2_bytes(),88);
    assert_eq!(b.g2_bytes(),88);
    assert_eq!(c.g2_bytes(),32);
    let mut stale=b;
    stale.g2_generation=a.g2_generation;
    assert_eq!(stale.g2_bytes(),32);'''
        stub=stub.replace('// INSERT_MODULE',f'#[path="{core}"] mod g2;').replace('// INSERT_METHOD',method.replace('pub(super) ',''))
        stub=stub.replace('        // INSERT_BUILD',build).replace('// INSERT_CONCAT',concat)
        stub=stub.replace('// INSERT_ASSERT',assertions).replace('"MODE"',f'"{mode}"')
        Path('tmp/host_'+mode+'.rs').write_text(stub)
        print(mode,'host',sha256(host.encode()).hexdigest())


def function(s, name):
    key=' '+name+'(\n'
    assert s.count(key)==1
    i=s.index(key)
    return s[s.rindex('\n',0,i):s.index('\n}',i)+2]


def check_sources():
    programs=set()
    modes=('off','split','on')
    count=0
    for file in sorted((patch.BASE/'baseline/A1').glob('*.metal')):
        src=file.read_text()
        for mode in modes:
            assert src==patch.transform(src,mode)==patch.transform(src)
            reject(patch.transform,src+' ',mode)
        reject(patch.transform,src,'skip')
        count+=1
        if file.stem in ('apple','post'):
            reject(patch.replay_source,src)
            continue
        orig=function(src,'reflectedHit')
        on,off=patch.replay_source(src),patch.replay_source(src,'off')
        assert function(off,'reflectedHit')==orig and 'gb219Proposal' not in off
        body=function(on,'gb219ReflectedHit')
        curr=iter(body.splitlines())
        assert all(any(line==c for c in curr) for line in orig[orig.index('    using namespace'):].splitlines())
        assert body.count('query.reset(')==body.count('query.next()')==1
        assert 'query.commit' not in on and body.count('return ')==2
        assert 'distance == closest && candidate < index' in body
        assert 'id != none && id >= sizes.x' in on and 'r.stamp.x != sizes.z' in on
        programs.add((off,on))
        if file.stem=='hardware':
            Path('replay-hit.diff').write_text(delta(orig,body))
        for arm in ('G','M3'):
            target=sve.source(src,arm)
            out=sve.transform(src,target,arm)
            reject(sve.transform,src,out,arm)
            reject(sve.transform,src,target+' ',arm)
            assert 'g2KnownValid' in out and out.count('g2KnownValid(')==2
            assert function(out,'reflectedHit')==orig
            assert re.findall(r'\[\[.*?\]\]',target)==re.findall(r'\[\[.*?\]\]',out)
            assert out.count('material(')==target.count('material(')
            print(file.stem,arm,'SVE',sha256(out.encode()).hexdigest())
            if file.stem=='hardware':
                Path('sve-'+arm+'.diff').write_text(delta(target,out))
        digests=set()
        for arm in ('A','G'):
            for payload in ('M5-ID','G3-MAT'):
                s=sve.diagnostic(src,arm,payload)
                digests.add(sha256(s.encode()).hexdigest())
                for name in ('airHit','nativeHit','nativeAny','reflectedHit','reliefHit','reliefAny'):
                    assert function(s,name)==function(src,name)
        assert len(digests)==4
    assert len(programs)==1 and count==7
    a,b=programs.pop()
    Path('tmp/replay-A.metal').write_text(a)
    Path('tmp/replay-GB.metal').write_text(b)
    print('PASS 7 libraries x 3 modes + default / drift / 5 replay pairs, original winner traversal / 10 SVE deltas / 20 A-G E-C diagnostics, six frozen kernels')


def check_audit():
    m=audit.MISS
    def paired(*rows):
        return (b''.join(audit.ROW.pack(*r,17,17,211,5) for r in rows),
                b''.join(audit.ROW.pack(0,0,0,0,*r[4:],17,17,211,5) for r in rows))
    six=0x40c00000
    args=dict(trace_gen=17,frame=211,count=1)
    rows=[(m,0,m,0,m,six,0,0),(2,six,m,5,2,six,356,1),
          (3,six,0,12,0,six,457,2),(4,six,m,6,4,six,456,3)]
    assert audit.audit(*paired(*rows),5,trace_gen=17,frame=211,count=4)['hits']==3
    fallback=paired((1,six,m,0,1,six,356,0))
    assert audit.audit(*fallback,5,**args)['no_table_hits']==1
    reject(audit.audit,*fallback,5,require_table=True,**args)
    for row in [(3,six,0,13,0,six,457,0),(1,six,2,6,1,six,356,0),
                (1,six,m,21,1,six-1,356,0),(1,six,m,32,1,six,356,0),
                (1,six,m,7,1,six,356,0),(1,six,m,4,1,six,356,1),
                (5,six,m,4,5,six,356,0)]:
        reject(audit.audit,*paired(row),5,**args)
    raw,ref=fallback
    reject(audit.audit,raw,ref[:-1],5,**args)
    reject(audit.audit,raw,ref,5,trace_gen=18,frame=211,count=1)
    reject(audit.audit,raw,ref,5,trace_gen=17,frame=212,count=1)
    stale=raw[:36]+struct.pack('<I',16)+raw[40:]
    reject(audit.audit,stale,ref,5,**args)
    print('PASS no-table A / strict proof / foreign ID / t ULP / malformed / bounds / stale generation and frame')


def check_pair():
    expected=dict(width=1,height=1,camera=[1.,1.,2.],snapshot='g4',published={k:'g4' for k in hit_pair.EFFECTS},
                  lib=3,period=1,quality=1,serial=565,package='fixture',resources='data',weather=0,shot='Nora-04',trace='t4')
    entry=next(e for e in sve.metadata()['lib'].values() if e['id']==3)
    def data(k,prim=13,d=0x40c00000,tag=0x47800000):
        return struct.pack('<II',(0xe5000000 if k.endswith('E') else 0xc5000000)|prim,d if k.endswith('E') else tag)
    def compare(planes,corrupt=None):
        records={k:dict(plane=k,pose=expected,sha=entry[k]['sha'],payload_sha=sha256(p).hexdigest()) for k,p in planes.items()}
        if corrupt: records['G-E'].update(corrupt)
        return hit_pair.compare(planes,records,expected)
    planes={k:data(k) for k in hit_pair.KEYS}
    assert compare(planes)=={5:1}
    reject(compare,{**planes,'G-E':data('G-E',prim=14)})
    reject(compare,{**planes,'G-E':data('G-E',d=0x40c00001)})
    reject(compare,{**planes,'G-C':data('G-C',tag=0x47800001)})
    reject(compare,planes,{'sha':entry['A-E']['sha']})
    reject(compare,planes,{'pose':dict(expected,camera=[1.,1.,3.])})
    expected['published']['indirect']='old'
    reject(compare,planes)
    print('PASS paired A/G diagnostics / same-color different ID / t and tag ULP / same library / camera / stale indirect')


if __name__=='__main__':
    check_host()
    check_sources()
    check_audit()
    check_pair()
