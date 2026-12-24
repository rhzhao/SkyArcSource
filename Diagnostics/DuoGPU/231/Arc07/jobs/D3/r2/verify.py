"""Standalone CPU test. Pass one new short name below this job for output."""
from expect import (J,D,A,B,E,H,T,OLD,digest,expected,phase_manifest,pin,rows,save)
import csv,difflib,os,re,subprocess,sys
from pathlib import Path
TOOL=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
RUST=TOOL/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
BUILD=TOOL/'target/release/build'
METAL=TOOL/'cargo/registry/src/index.crates.io-1949cf8c6b5b557f/metal-0.31.0/src/encoder.rs'
APPLE=Path('/Applications/Xcode.app/Contents/Developer/Platforms')
HEADERS=[APPLE/f'{name}.platform/Developer/SDKs/{name}.sdk/System/Library/Frameworks/Metal.framework/Headers/MTLRenderCommandEncoder.h' for name in ['MacOSX','iPhoneOS']]
DEP={'glam':'a9b74585eb23c0a3','flate2':'21e91b89807056fe','bytemuck':'65172d6a0498580e'}
ENV=dict(os.environ,TMPDIR=str(J),PYTHONDONTWRITEBYTECODE='1',CARGO_NET_OFFLINE='true')
for key in ('ATLAS_REFERENCE','ATLAS_DISTRICTS','ATLAS_CLAY','SKYARC_D3_TILE','SKYARC_TEST_ID','SKYARC_MOBILE_BUDGET'):
    ENV.pop(key,None)
def span(text,begin,end):
    a=text.index(begin)
    return text[a:text.index(end,a)]
def prepared(out):
    pin(OLD/'frozen.sha256','00aceb0aa788f46b72b4f0724c1bf11a9e1128ad828e45eec45e89e9c2c72522')
    pinned=[]
    for row in (OLD/'frozen.sha256').read_text().splitlines():
        h,p=row.split('  ',1)
        if '/solar225/graphics/' in p:
            current=B/p.split('/solar225/graphics/')[1]
            if str(current).endswith(('trial.rs','mod.rs')):continue
            pin(current,h)
            pinned.append(current)
    assert len(pinned)==17
    pin(A/'bench219/F/daylight.metal','d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378')
    s=(A/'scene.rs').read_text()
    g=(A/'geometry.rs').read_text()
    w=(B/'src/world.rs').read_text()
    k=(B/'src/world/kovik.rs').read_text()
    sv=(B/'src/world/survey.rs').read_text()
    n=(A/'route/nora.rs').read_text()
    r=(A/'route.rs').read_text()
    p=(J/'split.rs.txt').read_text()
    lower=''.join(s.splitlines(keepends=True)[:1768])
    old=''.join(s.splitlines(keepends=True)[1768:1772])
    upper=''.join(s.splitlines(keepends=True)[1772:])
    assert lower.endswith('        } else {\n') and upper.startswith('        }\n        if v3_tap {')
    assert old.count('for m in &self.city {')==old.count('subset(')==1
    assert all(k in lower for k in ['b.add(&m, false)','b.add(&city, false)','pass("District depth"','reflected_runs(', 'if edges219 {'])
    assert p.count('m.draw(e, tile.far.clone());')==p.count('subset(')==p.count('set_render_pipeline_state(')==1
    assert 'if split231 && m.facade {' in p and 'tile.far.is_empty()' in p
    patched=lower+p+upper
    assert patched[:len(lower)]==lower and patched[-len(upper):]==upper
    patch=''.join(difflib.unified_diff(s.splitlines(keepends=True),patched.splitlines(keepends=True),
        'a/graphics/src/apple/scene.rs','b/graphics/src/apple/scene.rs'))
    assert patch.count('@@ -')==1
    save('split.patch',patch)
    # Parse the in-memory patched source only. This is never an application compilation.
    subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                   input=patched,text=True,stdout=subprocess.DEVNULL,env=ENV,cwd=out,check=True)
    for sdk in HEADERS:
        pin(sdk,'7ac9550f7e961e5f436198e9cb6389191442903d2632fb594d632d6f03f078a7')
        lines=sdk.read_text().splitlines()
        assert 'drawIndexedPrimitives:indexCount:indexType:indexBuffer:indexBufferOffset:' in lines[734]
        assert 'multiple of the index size' in lines[740] and 'indexBufferOffset:' in lines[742]
    binding=span(METAL.read_text(),'    pub fn draw_indexed_primitives(', '    pub fn draw_indexed_primitives_instanced(')
    assert 'drawIndexedPrimitives: primitive_type' in binding and 'indexBufferOffset: index_buffer_offset' in binding
    assert 'indirectBuffer' not in binding
    assert 'u64::from(ix.start) * width' in g and 'if count <= 65536' in g
    assert '[[primitive_id]]' not in (A/'bench219/F/daylight.metal').read_text()
    layers=re.findall(r'district!\("(atlas\d+)", "(\d+)"\)',k)
    packs=[B/'assets'/v/(d+'.z') for v,d in layers]
    assert len(packs)==8 and all(x in pinned for x in packs)
    pieces={
        'tile':span(w,'#[repr(C)]\n#[derive(Pod, Zeroable, Clone, Copy)]\npub struct Vertex','#[derive(Default)]\npub struct Mesh'),
        'cluster':span(w,'    fn cluster(&mut self, first: usize)','    fn landmarks('),
        'survey':span(sv,'#[repr(C)]','fn static_dry('),
        'pack':span(k,"struct Pack<'a>",'pub(super) fn port_clear'),
        'append':span(k,'fn flush(batch:', '    let m = scene;'),
        'route':span(r,'#[derive(Clone, Copy)]\npub struct Pose','fn smooth(')+span(n,'pub const LEAD:','#[test]')+span(n,'type Knot =','pub fn fly(')+span(s,'fn planes(','fn send('),
        'packs':'['+','.join('"'+str(x)+'"' for x in packs)+']',
        'serials':str([int(x['serial']) for x in phase_manifest()]),
        'draw':span(g,'    pub fn draw(&self, enc:', '    pub(super) fn has_trees('),
        'subset':span(s,"fn subset<'a>(", '// Same uniforms, material functions'),
        'visible':span(s,'        let visible = |sides:', '        let proxy = if quad'),
        'sha':digest(A/'bench219/F/daylight.metal'),
        'old':old,'new':p,
    }
    template=(J/'model.rs.in').read_text()
    for key,data in pieces.items():
        assert template.count('@@'+key+'@@')==1
        template=template.replace('@@'+key+'@@',data)
    assert '@@' not in template
    (out/'model.rs').write_text(template)
    args=[RUST/'rustc','--edition=2021','-O','model.rs','-o','model']
    for name,tag in DEP.items():
        lib=BUILD/name/tag/'out'/('lib'+name+'-'+tag+'.rlib')
        args.extend(['--extern',name+'='+str(lib)])
        pinned.append(lib)
    for name in ('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
        for path in sorted((BUILD/name).glob('*/out')):args.extend(['-L','dependency='+str(path)])
    # --cfg test enables the macOS-only selector; this is a one-file CPU probe.
    subprocess.run(args+['--cfg','test'],env=ENV,cwd=out,check=True)
    untest=[*args];untest[untest.index('model')]='no_test'
    subprocess.run(untest,env=ENV,cwd=out,check=True)
    v=T/'packages/dev221c/proof/src/graphics/src/apple'
    iv=T/'frames/b221/images/VS01/02-VS-d0q1'
    pinned.extend([RUST/'rustc',RUST/'rustfmt',METAL,*HEADERS,H,D/'tools/metalhost/test.rs',
        E/'guard232.rs',E/'parent232.inc',E/'samples/alpha/base_cpu.jsonl',OLD/'tiles.csv',OLD/'pages.csv',OLD/'parent.csv',OLD/'poses.csv',OLD/'frozen.sha256',
        A/'bench219/F/daylight.metal',A/'lab218.rs',A/'v219.rs',v/'scene.rs',v/'v219.rs',v/'lab218.rs',iv/'complete.json',iv/'data/v1.frames.csv',
        T/'images/b221/VS01.csv',T/'images/b221/vsFixed.csv',T/'images/b221/evV1/verify.json',
        J/'expect.py',J/'model.rs.in',J/'split.rs.txt',J/'verify.py'])
    (out/'inputs.sha256').write_text(''.join(f'{digest(p)}  {p}\n' for p in pinned))
    print('PASS source and asset pins, one-hunk in-memory replacement parsed, both Apple SDK headers, metal-rs selector, isolated CPU probes built',flush=True)
def run(out):
    env=dict(ENV, SKYARC_D3_TILE='1',SKYARC_TEST_ID='d3_cpu',SKYARC_MOBILE_BUDGET='1')
    for label,exe,mode,override in [
        ('default','model','off',{'SKYARC_D3_TILE':None}),
        ('bad-selector','model','off',{'SKYARC_D3_TILE':'on'}),
        ('no-id','model','off',{'SKYARC_TEST_ID':None}),
        ('wrong-profile','model','off',{'SKYARC_MOBILE_BUDGET':None}),
        ('atlas-ref','model','off',{'ATLAS_REFERENCE':'fixture'}),
        ('atlas-packets','model','off',{'ATLAS_DISTRICTS':'fixture'}),
        ('clay','model','off',{'ATLAS_CLAY':'fixture'}),
        ('release','no_test','off',{}),
        ('valid-opt-in','model','on',{})]:
        config={k:v for k,v in dict(env,**override).items() if v is not None}
        result=subprocess.run([out/exe,mode],cwd=out,env=config,check=True,capture_output=True,text=True)
        print(label,result.stdout.strip(),flush=True)
    assert (out/'decoded_tiles.csv').read_bytes()==(OLD/'tiles.csv').read_bytes()
    for arm in ('f','tile'):
        expected_rows=rows(J/('expected_'+arm+'.csv'))
        observed=rows(out/('raw_'+arm+'.csv'))
        assert len(observed)==len(expected_rows)
        assert observed==[{k:r[k] for k in observed[0]} for r in expected_rows]
        print('PASS',arm,'every ordered command (serial, page, start, end, index bytes, offset, ordinal):',len(observed))
    rawposes=rows(out/'poses.csv')
    historic=list(csv.reader((OLD/'poses.csv').read_text().splitlines()))
    assert len(rawposes)==123 and len(historic)==690
    for r in rawposes:
        i=int(r['serial'])
        a=historic[i-1]
        assert int(a[0])==i and abs(float(a[1])-float(r['t']))<6e-6
        for j,k in enumerate('xyz'):
            pos,eye=float(r['p'+k]),float(r['eye_'+k])
            assert abs(pos-float(a[3+j]))<=0.00075 and abs(pos+eye-float(a[6+j]))<=0.00075
    print('PASS 455 independently decoded tile extents match D1, 123 poses within 0.75 mm per archived axis')
if __name__=='__main__':
    assert len(sys.argv)==2 and re.fullmatch('[a-z][a-z0-9_]{0,30}',sys.argv[1])
    out=J/sys.argv[1]
    out.mkdir(exist_ok=False)
    expected()
    prepared(out)
    run(out)
