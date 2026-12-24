"""Offline Mac X2 source and raw-frame audit. No compiler or GPU. Read only the frozen 231 input."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import numpy as np

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
A = D / "work/labfull/graphics/src/apple"
DATA = D / "maclab"
F = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
X = "67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7"
FILES = {"f": "bench219/F/daylight.metal", "x": "pilot231.metal", "p":"pipeline.rs", "s":"scene.rs", "r":"review.rs"}
src = {k:(A/path).read_text() for k,path in FILES.items()}
digest = {path:sha256((A/path).read_bytes()).hexdigest() for path in FILES.values()}
assert digest[FILES["f"]] == F and digest[FILES["x"]] == X
if not __debug__: raise RuntimeError("enable Python assertions")

def body(text, start):
    i = text.index(start)
    return text[i:text.index("\n}", i)+2]

def check(f,x,p,s,r):
    assert x.startswith(f)
    direct = body(f, 'inline metal::float4 f1_landscape(')
    deferred = body(x, 'inline metal::float4 x2_landscape(')
    assert direct.replace('f1_landscape(', 'x2_landscape(').replace(
        '    Surface s_22,','    Surface s_22,\n    metal::float3 x2_normal,\n    float x2_footprint,').replace(
        'district_normal(s_22.n, s_22.local, s_22.part == 3.5, g)', 'x2_normal').replace(
        'metal::float3 _e54 = metal::fwidth(s_22.local);\n    float footprint_1 = metal::max(0.01, metal::length(_e54));',
        'float footprint_1 = x2_footprint;') == deferred
    assert 'district_normal(v.n, v.local, true, g)' in body(x,'fragment X2Out60 x2_store60(')
    assert 'metal::float4(v.p, x2_foot(v.local)), metal::float4(v.local, v.paint.w), metal::float4(n, v.paint.x), v.paint.yz' in body(x,'fragment X2Out60 x2_store60(')
    assert 'metal::max(0.01, metal::length(metal::fwidth(local)))' in x
    assert 'q.a.xyz, q.c.xyz, metal::float4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5, metal::float2(0.0)' in body(x,'fragment facade_fsOutput x2_resolve60(')
    assert 'X2_LIGHT(s, q.c.xyz, q.a.w)' in body(x,'fragment facade_fsOutput x2_resolve60(')
    p = p[p.index('pub(super) fn xfull231'):]
    psos = re.findall(r'p\.(\w+)=makep\("(\w+)","(\w+)",(true|false),(true|false)\)',p)
    assert len(psos)==18 and len(set(i[0] for i in psos))==18
    assert {i[0] for i in psos if i[4]=="true"} == set('air skin deck land town ridge sea grove traffic facade'.split())
    assert {i[0] for i in psos if i[3]=="true"} == set('canopy beacon plume spray eddy crest mist'.split())
    assert 'let decorate = matches!(kind,"C"|"D"|"N");' in p and 'let resolve = matches!(kind,"D"|"N");' in p
    assert 'if resolve && base=="facade_fs" {"x2_store60".to_string()}' in p
    assert 'else {format!("x2_{base}60")}' in p
    assert 'if resolve{Some(makep("x2_screen","x2_resolve60",false,false)?)' in p
    assert 'if !opaque {slot.set_write_mask(MTLColorWriteMask::None);}' in p
    assert '[rgba,rgba,rgba,MTLPixelFormat::RG32Float]' in p
    assert 'desc.set_depth_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8)' in p
    assert 'desc.set_stencil_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8)' in p
    assert 'return X2Out60 { c, metal::float4(0.0), metal::float4(0.0), metal::float4(0.0), metal::float2(0.0) };' in x
    for _,vs,fs,alpha,opaque in psos:
        if opaque=="true":
            base=body(f,f'fragment {fs}Output {fs}(')
            wrapper=body(x,f'fragment X2Out60 x2_{fs}60(')
            assert re.sub(r'return x2_other60\((.*)\);',rf'return {fs}Output {{ \1 }};', wrapper.replace(
                f'fragment X2Out60 x2_{fs}60(',f'fragment {fs}Output {fs}('))==base
    main = s[s.index('let ordinary_pipes=pipes;'):s.index('let pipes=ordinary_pipes;')]
    order=['t.xfull.as_ref().filter(|_|measured)','self.bind(e, &u, t);','e.set_fragment_texture(8, Some(&t.mirror));',
           'e.set_stencil_reference_value(0);','aux.map(|a|u32::from(a.state!="N"))',
           'if aux.is_some(){e.set_stencil_reference_value(0);}','Self::traffic(','&pipes.ridge','&pipes.land','&pipes.sea','&pipes.grove',
           'm.grove(e, tile, absolute)','e.set_depth_stencil_state(&a.read)','e.set_stencil_reference_value(1);',
           'triangle(e,resolve,3);','e.set_stencil_reference_value(0);','e.set_depth_stencil_state(&self.alpha);','triangle(e, &pipes.sky, 3)']
    cursor = 0
    for entry in order:
        cursor = main.index(entry,cursor)+len(entry)
    assert main.count('triangle(e,resolve,3);')==1
    assert 'if page==1 {if let Some(m)=mark {e.set_stencil_reference_value(m);}}' in s
    assert 'let aux=(kind!="B").then(||[rgba,rgba,rgba,MTLPixelFormat::RG32Float,MTLPixelFormat::Depth32Float_Stencil8]' in s
    assert 'td.set_storage_mode(MTLStorageMode::Memoryless);' in s and 'td.set_usage(MTLTextureUsage::RenderTarget);' in s
    assert 'if screen{MTLCompareFunction::Always}else{MTLCompareFunction::GreaterEqual}' in s
    assert 'if screen{MTLCompareFunction::Equal}else{MTLCompareFunction::Always}' in s
    assert 'if screen{MTLStencilOperation::Keep}else{MTLStencilOperation::Replace}' in s
    assert 'if i==0{MTLStoreAction::Store}else{MTLStoreAction::DontCare}' in s
    assert 'st.set_clear_stencil(0)' in s and 'st.set_load_action(MTLLoadAction::Clear)' in s
    assert 'period==0 && capture && reps==1 && warm==0 && taps' in r
    return psos

mutants = [
  ('wrong resolve','p','"x2_screen","x2_resolve60"','"x2_screen","x2_empty60"'),
  ('wrong N','s','u32::from(a.state!="N")','1'),
  ('mask next draw','s','if aux.is_some(){e.set_stencil_reference_value(0);}',''),
  ('wrong depth tie','s','else{MTLCompareFunction::GreaterEqual}','else{MTLCompareFunction::Greater}'),
  ('lost stencil','s','st.set_clear_stencil(0)','st.set_clear_stencil(1)'),
  ('lost stencil write','s','MTLStencilOperation::Replace','MTLStencilOperation::Keep'),
  ('format change','p','rgba,rgba,rgba,MTLPixelFormat::RG32Float','rgba,rgba,rgba,MTLPixelFormat::RG16Float'),
  ('wrong memory','s','td.set_storage_mode(MTLStorageMode::Memoryless)','td.set_storage_mode(MTLStorageMode::Private)'),
  ('drop resolve','s','triangle(e,resolve,3);',''),
  ('mask error','p','if !opaque {slot.set_write_mask','if opaque {slot.set_write_mask'),
  ('wrong derivative','x','metal::fwidth(local)','metal::dfdx(local)'),
  ('different expression','x','float footprint_1 = x2_footprint;','float footprint_1 = 1.;'),
  ('raw material rounded','x','metal::float4(v.local, v.paint.w)','metal::float4(v.local, metal::rint(v.paint.w))'),
  ('swap channels','x','metal::float4(q.c.w, q.d, q.b.w)','metal::float4(q.c.w, q.d.yx, q.b.w)'),
  ('bad sea','x','return x2_other60(metal::float4(surface_2, 1.0));','return x2_other60(metal::float4(surface_2, 0.0));'),
]
def mutate():
    caught = []
    for label,key,old,new in mutants:
        assert old in src[key]
        try: check(**(src | {key:src[key].replace(old,new,1)}))
        except (ValueError,AssertionError): caught.append(label)
        else: raise AssertionError('missed '+label)
    return caught

def csvrows(path):
    with path.open() as handle: return list(csv.DictReader(handle))

def pixelset(run, layer, serial):
    path = DATA/run/layer/f'{serial}-0000.bgra'
    dim = (541,768) if layer=='planar' else (1081,1536)
    return np.fromfile(path,dtype=np.uint8).reshape(*dim,4)

def history(batch,serials):
    tags=['F1','B','C','D','F2','N']
    groups = [f'{batch}-{tag}' for tag in tags]
    base=DATA/groups[0]
    obs=csvrows(base/'observed.csv')
    draws=csvrows(base/'draws.csv')
    assert [int(i['serial']) for i in obs] == serials
    fields = list(obs[0])[:17]
    for tag,run in zip(tags,groups):
        root=DATA/run
        platform=(root/'platform.txt').read_text()
        assert platform.startswith('Apple M5 Pro\nArc07\n') and 'rt_render=true' in platform and 'active=true' in platform
        assert (root/'draws.csv').read_bytes()==(base/'draws.csv').read_bytes()
        cur=csvrows(root/'observed.csv')
        assert len(cur)==len(serials)
        assert all(all(a[k]==b[k] for k in fields) for a,b in zip(obs,cur))
        assert all(row["rep"]=="0" for row in cur)
        assert all(a['sha']==F and a['origin']=='F' and a['role']=='read' and a['rt']==a['planar']=='true' and a['library']=='2' for a in cur)
        sw=csvrows(root/'switch.csv')
        assert len(sw)==len(serials)
        route=csvrows(root/'routes.csv')
        assert len(route)==len(serials)
        for n,(serial,row,record) in enumerate(zip(serials,sw,route),1):
            k=tag[0]
            assert (int(row['serial']),row['variant'],row['aux'],row['resolve'],row['mask'],int(row['applied']),row['src'])==(serial,k,str(k in 'CDN').lower(),str(k in 'DN').lower(),str(k in 'CD').lower(),0 if k=='F' else n,F if k=='F' else X)
            assert (int(record['serial']),record['mode'],record['shader'],record['pages'],record['active_draws'],record['switches'])==(serial,'F',F,'22','0','0')
    summary = []
    for serial in serials:
        rows=[r for r in draws if int(r['serial'])==serial]
        assert rows and all(int(r['page']) in range(1,23) and r['alternate']=='0' and int(r['end_index'])>int(r['first_index']) and int(r['index_bytes']) in (2,4) for r in rows)
        assert all((int(r["first_index"])%3,int(r["end_index"])%3)==(0,0) for r in rows)
        assert all(int(a["page"]) <= int(b["page"]) for a,b in zip(rows,rows[1:]))
        entry={'batch':batch,'serial':serial,'facade_draws':len(rows),'facade_pages_drawing':len(set(i['page'] for i in rows)), 'submitted_facade_triangles':sum(int(i['end_index'])-int(i['first_index']) for i in rows)//3}
        for layer in ['main','','planar']:
            before=pixelset(groups[0],layer,serial)
            for run in groups[1:5]:
                assert np.array_equal(before,pixelset(run,layer,serial)), (run,layer,serial)
            n=pixelset(groups[5],layer,serial)
            change=np.any(before!=n,axis=-1)
            count=int(change.sum())
            if layer=='planar': assert count==0
            if layer=='': assert bool(count)==bool(entry['N_main_changed_BGRA'])
            entry[f'N_{layer or "post"}_changed_BGRA']=count
            if layer=='main':
                entry['N_main_changed_pct']=round(100*count/change.size,4)
                entry['N_main_changed_RGB']=int(np.any(before[:,:,:3]!=n[:,:,:3],axis=2).sum())
                entry['N_main_changed_now_black_RGB']=int((change & np.all(n[:,:,:3]==0,axis=2)).sum())
        summary.append(entry)
    assert any(row["N_main_changed_RGB"] for row in summary)
    return summary

def compare_motion550():
    counts={}
    for layer in ['main','','planar']:
        f=pixelset('xmotion01-F1',layer,550)
        assert all(np.array_equal(f,pixelset(f'xmotion01-F{i}',layer,550)) for i in (2,3))
        d=pixelset('xmotion01-D',layer,550)
        mask=np.any(f!=d,axis=-1)
        counts[layer or 'post']=int(mask.sum())
        if layer=='main':
            n=pixelset('x550a-N',layer,550)
            ref=pixelset('x550a-F1',layer,550)
            supports=np.any(n!=ref,axis=-1)
            counts['main_inside_x550a_N']=int((mask&supports).sum())
            counts['main_max_abs']=int(np.max(np.abs(f.astype(np.int16)-d.astype(np.int16))))
    return counts

if __name__=='__main__':
    psos=check(**src)
    print(json.dumps({'sha256':digest,'pso_build_sites':psos,'mutants_caught':mutate(),
                      'historical_rechecks':history('xfull02',[211,325,490,565,610])+history('x550a',[550]),
                      'original_xmotion01_550':compare_motion550()},indent=2))
