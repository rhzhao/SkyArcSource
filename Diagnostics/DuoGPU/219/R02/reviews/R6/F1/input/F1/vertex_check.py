"""Recover the 3.5 path independently, using the original frozen text and host."""
import struct
import re
from pathlib import Path
from itertools import product
from assemble import D, ROOT, LIBS, BASE, digest, table, write
from companion import m
from guard import reachable

R=ROOT/'jf1/vs_closure'
G=D/'baseline/src218/graphics/src'

def host():
    src={p: (G/p).read_text() for p in ('world/survey.rs','apple/scene.rs','apple/frame.rs','apple/pipeline.rs')}
    refs=[]
    def binding(file,*tokens):
        s=src[file]
        for token in tokens:
            assert token in s,token
            refs.append((file,digest(s),s[:s.index(token)].count('\n')+1,token))
    binding('world/survey.rs','FACADE_STRIDE == 24','normal_material: [i8; 4]',
            'v.part == 3.5 && (k as i8 as f32).to_bits() == k.to_bits()',
            'packed.normal_class[3] = packed.info as i8;')
    binding('apple/pipeline.rs','"facade_vs" | "facade_depth_vs" => stream(',
            '&[(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)]',
            'facade: pipe("facade_vs", "facade_fs")?',
            'facade_mirror: pipe("facade_vs", "facade_clip_fs")?')
    binding('apple/frame.rs','let y = self.origin[1];','Mat4::from_cols_array(&self.vp) * reflect;',
            'rev.vp = vp.to_cols_array();','rev.eye[1] = -2. * y - self.eye[1];','rev.origin[3] = 1.;')
    scene=src['apple/scene.rs']
    sequence=('let rev = u.mirror();','self.bind(e, &rev, t);','(&pipes.facade, &pipes.facade_mirror)',
              'reflected_runs(', 'self.bind(e, &u, t);','if m.facade { &pipes.facade } else { town }')
    pos=0
    for token in sequence:
        pos=scene.index(token,pos)
        refs.append(('apple/scene.rs',digest(scene),scene[:pos].count('\n')+1,token))
    write(ROOT/'evidence/vertex_inputs.csv',table('file sha line anchor',refs))

def body(fn):
    return fn.split('\n) {\n',1)[1].rsplit('\n}',1)[0]

def select_place(text,dark):
    # Only conditions reached at 3.5 are interpreted. Fail on unknown reachable
    # branches or assignments. Both outcomes of no_direct_sun must converge.
    false={
        '((v_16.part == 4.0) && (v_16.c.w == 2.0))',
        '(v_16.part == 88.0)','(v_16.part == 87.0)',
        '((v_16.part >= 70.0) && (v_16.part < 84.0))',
        '((v_16.part > 9.5) && (v_16.part < 58.0))',
        '(v_16.part == 6.0)', '(v_16.part == 7.0)',
        '((v_16.part == 86.0) || (v_16.part == 89.0))',
    }
    stack=[]; straight=[]; observed=set()
    for raw in body(text).splitlines():
        line=raw.strip()
        if line.startswith('if ') and line.endswith(' {'):
            cond=line[3:-2]
            if not all(stack):
                stack.append(False)
            elif cond=='(!(_e399))':
                stack.append(not dark)
            else:
                assert cond in false,cond
                observed.add(cond)
                stack.append(False)
        elif line=='} else {':
            stack[-1]=not stack[-1]
        elif line=='}':
            stack.pop()
        elif all(stack):
            straight.append(line)
    assert not stack and len(observed)==(6 if dark else 8)
    return straight

def folded(a):
    unpack=body(a.unit.fns['unpack_survey'].text).splitlines()
    assert len(unpack)==4 and unpack[0].strip()=='int tag_1 = vertex_.type_normal.w;'
    assert '(tag_1 == 127) ? 3.5 : static_cast<float>(tag_1)' in unpack[-1]
    paint=unpack[-1].split('normal_3, ',1)[1].split(', (tag_1 == 127)',1)[0]
    paint=paint.replace('vertex_.info','static_cast<float>(a_2.normal_material.w)').replace('vertex_.','a_2.')
    place=a.unit.fns['place'].text
    block=select_place(place,False)
    assert block==select_place(place,True)
    names=['world_1','normal_1','farm','ridge_1','world_1','normal_1','payload',
           '_e381','_e384','p_71','_e387','_e390','local_6','_e399','_e427','_e431','_e433']
    assert [x.split(' = ')[0].split()[-1] for x in block[:-1]]==names
    assert block[3:8]==['float ridge_1 = 0.0;','world_1 = v_16.p;','normal_1 = v_16.n;',
                        'metal::float4 payload = v_16.c;','metal::float3 _e381 = world_1;']
    assert block[13]=='bool _e399 = no_direct_sun(g);'
    assert block[15:17]==['metal::float3 _e431 = normal_1;','float _e433 = ridge_1;']
    assert block[12].endswith('(v_16.part == 3.5) ? (p_71 - _e390.xyz) : _e387;')
    lines=[unpack[1].strip().replace('vertex_.type_normal','a_2.normal_material'),unpack[2].strip(),
           block[6].replace('v_16.c',paint),block[8],block[9].replace('_e381','a_2.p'),
           block[11],block[12].split(' = ')[0]+' = p_71 - _e390.xyz;',block[14],
           block[17].replace('_e431','normal_3').replace('_e433','0.0').replace('v_16.part','3.5')]
    return '\n'.join('    '+x for x in lines)

def source():
    rows=[]
    for lib in LIBS:
        name=lib+'.metal'
        a,s,t=[m.Analysis((R/mode/name).read_text()) for mode in ('off','split','on')]
        assert (R/'off'/name).read_bytes()==(BASE/name).read_bytes()
        before=a.unit.fns
        stage=before['facade_vs'].text
        assert 'metal::int4(a_2.normal_material.xyz, 127)' in stage
        assert 'a_2.vw, static_cast<float>(a_2.normal_material.w)' in stage
        clip=before['facade_clip_fs'].text
        assert clip.index('float _e6 = g.origin.y;')<clip.index('if ((s_17.p.y + _e6) < 0.0)')<clip.index('metal::discard_fragment();')
        assert 'f_2.part = 3.5;' in before['facade_fs'].text
        assert 'f_3.part = 3.5;' in clip
        for x in (s,t):
            assert x.unit.decls()==a.unit.decls() and x.unit.directives()==a.unit.directives()
            assert x.unit.entries().keys()==a.unit.entries().keys()
            assert set(x.unit.fns)-set(before)=={'f1_facade_place'}
            assert [n for n in before if before[n].text != x.unit.fns[n].text]==['facade_vs']
            for n in ('facade_fs','facade_clip_fs','facade_depth_vs','land_fs','mirror_land_fs'):
                assert x.profile(n)==a.profile(n)
        helper='f1_facade_place'
        new_call='    Surface _e13 = f1_facade_place(a_2, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);'
        moved=body(s.unit.fns[helper].text)
        assert moved.endswith('\n    return _e13;')
        split_stage=s.unit.fns['facade_vs'].text
        assert split_stage==t.unit.fns['facade_vs'].text
        assert split_stage.replace(new_call,moved.rsplit('\n',1)[0])==stage
        assert s.unit.fns[helper].text.split(') {')[0]==t.unit.fns[helper].text.split(') {')[0]
        expected=folded(a)
        actual=body(t.unit.fns[helper].text)
        assert actual==expected
        for old,new in [('127.0','128.0'),('1024.0','1023.0'),('p_71 - _e390.xyz','a_2.p - (_e384.xyz + _e390.xyz)'),
                        ('3.5, metal::float2','0.0, metal::float2'),('normal_material.w','normal_material.z')]:
            assert actual.replace(old,new)!=expected
        assert reachable(s,'facade_vs')==reachable(a,'facade_vs')|{helper}
        assert reachable(t,'facade_vs')=={'facade_vs',helper}
        assert a.profile('facade_vs')==s.profile('facade_vs') and not t.profile('facade_vs')
        for mode,x in zip(('off','split','on'),(a,s,t)):
            graph=reachable(x,'facade_vs')
            rows.append((lib,mode,len(x.unit.entries()),len(graph),
                         sum(x.profile('facade_vs').values()),' '.join(sorted(graph))))
    write(ROOT/'evidence/vertex.csv',table('library mode entries vertex_functions static_effect_paths reached',rows))

def f(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]

def dot(row,p):
    out=0.
    for x,y in zip(row,p):
        out=f(out+f(x*y))
    return out

def pack(clip,p,n,paint,local,part,occ):
    return struct.pack('<20f',*clip,*p,*n,*paint,*local,part,*occ)

def ref(buffer,o,e,vp):
    x,y,z,i,j,k,material,u,v,w=struct.unpack('<3f4bf2h',buffer)
    # Reconstitute Survey at the actual entry. The sentinel occupies type.w.
    normal=(i,j,k,127)
    n=(.6,-.8,0.) if all(c==0 for c in normal[:3]) else tuple(f(float(c)/127.) for c in normal[:3])
    paint=(u,f(v/1024.),f(w/1024.),float(material))
    part=3.5 if normal[3]==127 else float(normal[3])
    p=tuple(f(a-b) for a,b in zip((x,y,z),o))
    local=tuple(f(a-b) for a,b in zip(p,e))
    clip=tuple(dot(r,(*p,1.)) for r in vp)
    return pack(clip,p,n,paint,local,part,(0.,0.))

def direct(buffer,o,e,vp):
    a=struct.unpack_from('<3f',buffer,0)
    q=struct.unpack_from('<4b',buffer,12)
    u=struct.unpack_from('<f',buffer,16)[0]
    v,w=struct.unpack_from('<hh',buffer,20)
    n=tuple(f(c/127.) for c in q[:3]) if q[:3]!=(0,0,0) else (f(.6),f(-.8),0.)
    p=tuple(f(a[i]-o[i]) for i in range(3))
    local=tuple(f(p[i]-e[i]) for i in range(3))
    clip=tuple(dot(row,(*p,1.)) for row in vp)
    return pack(clip,p,n,(u,f(v/1024.),f(w/1024.),float(q[3])),local,3.5,(0.,0.))

def arithmetic():
    origin=(f(8192.),f(32.),f(-512.),0.)
    eye=(f(.0002),f(12.),f(-34.))
    vp=((1.,0.,0.,4.),(0.,2.,0.,-3.),(0.,0.,.0625,1.),(0.,0.,-1.,0.))
    rev=(*origin[:3],1.)
    reflected=(eye[0],f(-2.*origin[1]-eye[1]),eye[2])
    mirror=tuple((a,-b,c,f(d-2.*b*origin[1])) for a,b,c,d in vp)
    clips=set(); count=0
    for material,(v,w),y in product(range(-128,128),[(-32768,32767),(0,-1),(17,1803)],[-.125,0.,19.]):
        n=(0,0,0) if not v else (material,-128,127)
        buf=struct.pack('<3f4bf2h',8192.,y,-511.25,*n,material,-0.,v,w)
        assert len(buf)==24
        for channel,o,e,mat in [('main',origin,eye,vp),('dry',rev,reflected,mirror),('wet',rev,reflected,mirror)]:
            value=direct(buf,o,e,mat)
            assert value==ref(buf,o,e,mat)
            if channel=='wet':
                h=struct.unpack('<20f',value)[5]
                assert (f(h+o[1])<0.)==(y<0.)
                clips.add(y)
            count+=1
        assert direct(buf,origin,eye,vp)!=direct(buf,rev,reflected,mirror)
    assert len(clips)==3
    print('PASS finite 24-byte CPU payload samples',count,'including main, dry, wet and both sides of zero')
    # These are mathematical counterexamples, not a claim about emitted AIR.
    a,b=f(1.+2.**-23),f(1.-2.**-23)
    separate,fused=f(f(a*b)-1.),f(a*b-1.)
    assert separate==0 and fused==-2.**-46
    x,y,z=8192.,8192.,f(.0002)
    left,right=f(f(x-y)-z),f(x-f(y+z))
    assert left!=right
    p,e=f(.001),f(3000.)
    reconstructed=f(f(p-e)+e)
    assert p!=reconstructed
    print('FP32 rounding witnesses split/fused',separate,fused,'ordered/regrouped',left,right,
          'interpolant/local+eye',p,reconstructed)

if __name__=='__main__':
    assert __debug__
    host()
    source()
    arithmetic()
    print('PASS 5 frozen libraries, all 53 entry signatures, split reconstruction, both sun arms, clip, mirror and depth')
