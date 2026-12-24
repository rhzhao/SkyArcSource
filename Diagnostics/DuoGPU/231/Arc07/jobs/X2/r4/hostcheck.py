"""Static reading of the real test host (labfull). Each rule is shown to fail on a mutated copy."""
import re
from pathlib import Path
H = Path(__file__).resolve().parent; W = H.parents[2]/'work/labfull/graphics/src/apple'; S = (W/'scene.rs').read_text(); P = (W/'pipeline.rs').read_text(); X = (W/'pilot231.metal').read_text()
def order(s, *k):
    i = -1
    for a in k:
        i = s.find(a, i+1)
        if i < 0: return False
    return True
main = lambda s: s[s.index('let ordinary_pipes=pipes;'):s.index('let pipes=ordinary_pipes;')]
def opaque_writes_all(x):
    for n in ('air_fs','skin_fs','deck_fs','terrain_fs','land_fs','ridge_fs','sea_fs','tree_fs','traffic_fs','facade_fs'):
        i = x.find(f'fragment X2Out60 x2_{n}60('); b = x[i:x.find('\n}', i)]
        if i < 0 or 'return ' not in b or any('x2_other60(' not in l for l in b.splitlines() if re.search(r'\breturn\b', l)): return False
    return 'return X2Out60 { c, metal::float4(0.0), metal::float4(0.0), metal::float4(0.0), metal::float2(0.0) };' in x
R = [
 ('stencil starts at 0, is 1 only for facade pages, back to 0 before cars, land and sea', lambda s,p,x: order(main(s),'set_stencil_reference_value(0)','aux.map(|a|u32::from(a.state!="N"))','set_stencil_reference_value(0)','&pipes.ridge','&pipes.land','&pipes.sea','&pipes.grove') and 'if page==1 {if let Some(m)=mark {e.set_stencil_reference_value(m);}}' in s, ('if aux.is_some(){e.set_stencil_reference_value(0);}','')),
 ('lighting comes after sea and trees, before sky', lambda s,p,x: order(main(s),'&pipes.sea','m.grove(e, tile, absolute)','triangle(e,resolve,3)','triangle(e, &pipes.sky, 3)'), ('triangle(e,resolve,3);','')),
 ('opaque draws replace the mark on depth pass; lighting needs mark 1 and writes neither', lambda s,p,x: 'if screen{MTLStencilOperation::Keep}else{MTLStencilOperation::Replace}' in s and 'if screen{MTLCompareFunction::Equal}else{MTLCompareFunction::Always}' in s and 'set_depth_write_enabled(!screen)' in s, ('MTLStencilOperation::Replace','MTLStencilOperation::Keep')),
 ('all four G-buffer slots, depth and stencil are cleared every pass', lambda s,p,x: (lambda e: 'a.set_load_action(MTLLoadAction::Clear)' in e and 'z.set_load_action(MTLLoadAction::Clear)' in e and 'st.set_load_action(MTLLoadAction::Clear)' in e and '&pics[0],&pics[1],&pics[2],&pics[3]' in e)(s[s.index('impl XFull231{'):]), ('st.set_load_action(MTLLoadAction::Clear);','')),
 ('G-buffer images are render targets only, so no shader can sample them', lambda s,p,x: 'td.set_usage(MTLTextureUsage::RenderTarget);\n            td.set_storage_mode(MTLStorageMode::Memoryless);' in s, ('td.set_storage_mode(MTLStorageMode::Memoryless);','')),
 ('every opaque shader writes every slot, sea included', lambda s,p,x: opaque_writes_all(x), None),
 ('draws after lighting are masked off slots 1-4', lambda s,p,x: 'if !opaque {slot.set_write_mask(MTLColorWriteMask::None);}' in p, None),
 ('the sea samples the mirror image, which this pass never writes', lambda s,p,x: 'e.set_fragment_texture(8, Some(&t.mirror));' in main(s) and '[&t.image,&pics[0]' in s, ('[&t.image,&pics[0]','[&t.mirror,&pics[0]'))]
bad = 0
for n, f, mut in R:
    a = f(S,P,X); b = (not f(S.replace(*mut),P,X)) if mut else None; bad += not a or b is False; print('OK   ' if a and b is not False else 'WRONG', n, '' if b is None else '| mutation caught' if b else '| mutation missed')
x = X.replace('return x2_other60(', 'return x2_lost60(', 1); c = not opaque_writes_all(x); p = not R[6][1](S,P.replace('MTLColorWriteMask::None','MTLColorWriteMask::all()'),X); print('OK   ' if c and p else 'WRONG', 'shader and mask mutations caught'); raise SystemExit(bool(bad or not c or not p))
