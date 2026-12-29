"""Transform the frozen, generated Mac dusk primary only. Both counted arms run
the same independent proof audit. Neither timing arm has any statistics code."""
import os, re, sys, pathlib, subprocess, hashlib, json
from pathlib import Path as P
M=P(os.environ['M'])
A=P(os.environ['A'])
source=(A/'dusk_primary.metal').read_text()
out=M/'msl'/sys.argv[1];out.mkdir(exist_ok=False)
assert source == (P(os.environ['U374_BASELINE'])/'dusk_primary.metal').read_text(), "373 and 374 must share the same compiled dusk input"
assert '[[texture(14)]]' not in source and '[[buffer(21)]]' not in source
def one(s,anchor,new,n=1):
    assert s.count(anchor)==n,(anchor,s.count(anchor),n)
    return s.replace(anchor,new)
def addarg(s,f,decl,arg,count):
    # All affected helper declarations have a newline after the opening paren.
    pat=r'(?<![\w])'+f+r'\((?=[A-Za-z_])'
    s=one(s,f+'(\n',f+'(\n    '+decl+',\n')
    s,n=re.subn(pat,f+'('+arg+', ',s)
    assert n==count,(f,n,count)
    return s
def fragarg(s,names,param):
    for name in names:
        pat=r'(fragment \w+ t2b_'+name+r'_fs\(\n[^)]+?\[\[stage_in\]\])'
        s,n=re.subn(pat,r'\1\n, '+param,s)
        assert n==1,(name,n)
    return s
# Widened support: each of a cell's 4 precomputed taps is <= ALL original
# heights of that cell. Fixed dusk sun, matching 3073x3073 world; no water.
# R16Unorm sampled to float. Stay 1.75m above the original 2.25m threshold
# even before starting the internal feather. Never extrapolate near the edge.
bound="""
inline float u374_bound(metal::float3 p,metal::texture2d<float> proof, constant Globals& g,metal::texture2d<float> ridge) {
    if (g.sun.y>0.5f || !metal::all(metal::abs(g.sun.xyz-metal::float3(-0.4134518f,0.14560694f,-0.89880824f))<metal::float3(0.000002f))
        || ridge.get_width()!=3073u || ridge.get_height()!=3073u) return 0.0f;
    if (!metal::all(metal::abs(p.xz) < metal::float2(24544.0f)) || !(p.y>=0.0f)
        || proof.get_width()!=3073u || proof.get_height()!=3073u) return 0.0f;
    constexpr metal::sampler lin(metal::coord::normalized,metal::address::clamp_to_edge,metal::filter::linear);
    metal::float2 uv=(p.xz * 0.0625f + 1536.5f) * (1.0f/3073.0f);
    float lower=proof.sample(lin,uv,metal::level(0.0f)).x*(65535.0f/12.0f) - 512.0f;
    float margin=lower-p.y;
    float edge=24544.0f-metal::max(metal::abs(p.x),metal::abs(p.z));
    if (margin>=16.0f && p.y>=2.0f && edge>=32.0f) return 1.0f;
    return metal::min(0.9999f,metal::smoothstep(4.0f,16.0f,margin)*metal::smoothstep(0.0f,2.0f,p.y)*metal::smoothstep(0.0f,32.0f,edge));
}
"""
# Receiver bins: 0 trees, 1 architecture, 2 detailed ground, 3 ridge,
# 4 other primary users. Diagnostic-only integer attachment shares the
# primary depth test. Never compare, export or read back any raster, only totals.
audit="""
struct Trace374 { thread uint *buf; uint group; };
inline void inc374(Trace374 c,uint key,uint value=1u) {
    if(value) *c.buf |= (c.group<<16u)|(1u<<key);
}
kernel void totals374(metal::texture2d<uint,metal::access::read> data [[texture(0)]],
                      device metal::atomic_uint* totals [[buffer(0)]],
                      metal::uint2 gid [[thread_position_in_grid]],uint lane [[thread_index_in_threadgroup]]) {
    threadgroup metal::atomic_uint local[96];
    if (lane<96u) metal::atomic_store_explicit(local+lane,0u,metal::memory_order_relaxed);
    metal::threadgroup_barrier(metal::mem_flags::mem_threadgroup);
    if(gid.x<data.get_width()&&gid.y<data.get_height()) {
        uint x=data.read(gid).x;
        uint off=(x>>16u)*16u;
        if (off<80u) {
            for(uint v=x&65535u;v!=0u;v&=v-1u)
                metal::atomic_fetch_add_explicit(local+off+metal::ctz(v),1u,metal::memory_order_relaxed);
        } else { metal::atomic_fetch_add_explicit(local+95,1u,metal::memory_order_relaxed); }
    }
    metal::threadgroup_barrier(metal::mem_flags::mem_threadgroup);
    if(lane<96u) {
        uint count=metal::atomic_load_explicit(local+lane,metal::memory_order_relaxed);
        if(count)metal::atomic_fetch_add_explicit(totals+lane,count,metal::memory_order_relaxed);
    }
}
inline void audit374(Trace374 c, float w, metal::float3 p, constant Globals& g, metal::texture2d<float> ridge) {
    inc374(c,0u);
    inc374(c,1u,uint(w>=1.0f));
    inc374(c,2u,uint(w>0.0f && w<1.0f));
    if(w>0.0f) {
        metal::int2 q=metal::int2(metal::clamp(p.xz*(float(ridge.get_width()-1u)/49152.0f)+float(ridge.get_width()-1u)*0.5f,metal::float2(0.0f),metal::float2(3071.999f)));
        float l=metal::min(metal::min(horizon_height(q,g,ridge),horizon_height(q+metal::int2(1,0),g,ridge)),
                          metal::min(horizon_height(q+metal::int2(0,1),g,ridge),horizon_height(q+metal::int2(1),g,ridge)));
        bool ok=metal::all(metal::abs(p.xz)<metal::float2(24576.0f)) && ridge.get_width()==3073u && ridge.get_height()==3073u
             && l> -511.9f && l-p.y>2.25f && horizon_coverage(p,false,g,ridge)==1.0f;
        inc374(c,5u,uint(!ok));
    }
}
"""
target=['land','facade','mixed_facade','k14','a3t_solid','terrain','ridge','tree']
def emit(on,count):
    assert on or count
    s=source
    # Use the extra bound material only on the measured path.
    if on:
        s=fragarg(s,[x for x in target if x!='a3t_solid'],'metal::texture2d<float> proof374 [[texture(14)]]')
        for f,n in [('landscape',5),('a3t_solid_lighting',1),('hills',1)]:
            s=addarg(s,f,'metal::texture2d<float> proof374','proof374',n)
    if count:
        for name in target+['air','skin','sea','traffic']:
            i=s.index('\n) {',s.index(' t2b_'+name+'_fs('))+4
            s=s[:i]+'\n    uint flags374=0u; thread uint* stats374=&flags374;'+s[i:]
        types=['air','skin','land','facade','terrain','ridge','tree','k14','sea','traffic']
        for t in types:
            p=s.index('struct '+t+'_fsOutput {')
            z=s.index('};',p)
            s=s[:z]+'    uint bits374 [[color(1)]];\n'+s[z:]
            s,n=re.subn(r'(return '+t+r'_fsOutput \{ t2b_store\(.*?\)) \};',r'\1, flags374 };',s)
            assert n>=1,(n,t)
        a=s.index('CityHit city_query(')
        b=s.index('CityHit city_ray(',a)
        dedicated=s[a:b].replace('CityHit city_query(', 'CityHit city_query374(Trace374 rec374,').replace('metal::float2 _e31 = nativeHit','inc374(rec374,12u); metal::float2 _e31 = nativeHit')
        s=s[:b]+dedicated+s[b:]
        s=one(s,'CityHit _e60 = city_query(p_30','CityHit _e60 = city_query374(rec374, p_30')
        for f,n in [('landscape',5),('a3t_solid_lighting',1),('hills',1)]:
            s=addarg(s,f,'thread uint* stats374','stats374',n)
        # Pass receiver information into actual queries *after* their native early outs.
        for f,n in [('town_sun',6),('city_shade',5),('grove_visibility',2),('crown_sun',4),('canopy_visibility',1),('avenue_opacity',3),('hills_lit',4)]:
            s=addarg(s,f,'Trace374 rec374','rec374',n)
        for entry in ['air','skin','sea','traffic']:
            i=s.index('thread uint* stats374=&flags374;',s.index(' t2b_'+entry+'_fs('))+len('thread uint* stats374=&flags374;')
            s=s[:i]+'\n    Trace374 rec374={stats374,4u};'+s[i:]
        for old,code in [
            ('    bool _e2 = no_direct_sun(g);\n    if (_e2) {\n        return 1.0;\n    }\n    if ((dist_8 > TOWN_END)','    inc374(rec374,6u);'),
            ('    CityHit _e60 = city_query374(rec374, p_30','    inc374(rec374,7u);'),
            ('    float _e5 = canopy_visibility(rec374, p_29','    inc374(rec374,8u);'),
            ('    float light_4 = leafDepth.sample_compare(shadow_sampler, uv_14','    inc374(rec374,9u);'),
            ('    float trans_1 = 1.0;\n    uint i_11','    inc374(rec374,10u);'),
            ('    metal::float3 sun_5 = basis.xyz;','    inc374(rec374,11u);')]:
            s=one(s,old,code+'\n'+old)
    # The specialized opaque-glazing helper is entirely excluded. Preserve its
    # generated code byte for byte except for identical diagnostics plumbing.
    st=s.index('metal::float4 a3t_solid_lighting('); en=s.index('inline float t2b_world(',st)
    original_glass=s[st:en].replace('    metal::texture2d<float> proof374,\n','')
    if on:
        if count:s=one(s,'a3t_solid_lighting(stats374, proof374, ', 'a3t_solid_lighting(stats374, ')
        else:s=one(s,'a3t_solid_lighting(proof374, ', 'a3t_solid_lighting(')
    if count:
        original_glass=one(original_glass,'\n) {','\n) {\n    Trace374 rec374={stats374,1u}; inc374(rec374,0u);')
    original_glass=one(original_glass,'_e91, g,','_e91, 0.0f, g,')
    def diagnostic(i,p):
        return f'Trace374 rec374={{stats374,{i}}}; audit374(rec374,w374,{p},g,ridge_mask);' if count else ''
    def weight(p):
        return 'u374_bound('+p+',proof374,g,ridge_mask)' if on else '0.0f'
    def gate(line,id,n,code=''):
        nonlocal s
        old=next(x for x in s.splitlines() if line in x)
        pre,expr=old.split(' = ',1); pre=pre.strip()
        indent=old[:len(old)-len(old.lstrip())]
        repl=indent+code+('\n'+indent if code else '')+pre+' = '+id+';\n'+indent+'if (w374<1.0f) {\n'+indent+'    '+pre.split()[-1]+' = '+expr+'\n'+indent+'}'
        s=one(s,old,repl,n)
    # Trees: after discard and world-position reconstruction. Keep the baseline sky,
    # aircraft PCF, cloud, dapple, translucency, rim and fog. Do not turn off the leaf.
    a=s.index('    float _e279 = 1.0f;',s.index(' t2b_tree_fs('))
    z=s.index('    metal::float4 _e301 = g.sun;',a)
    original=s[a:z]
    s=s[:a]+f'''    float w374 = {weight('pos_6')};
    {diagnostic('0u','pos_6')}
    float residual374=mask * 0.72f;
    if (w374 < 1.0f) {{
{original}        if(w374>0.0f) mask=metal::mix(mask,residual374,w374);
    }} else {{ mask=residual374; }}
'''+s[z:]
    # Both far entry points. 'open' & 'city' are independent, so transmit the same
    # fade through TerrainShare even in the LOD overlap without a second query.
    for var,pt,shared,n in [('_e10','s_22.local','_e16',1),('_e90','p_80','_e91',2)]:
        gate('float '+var+' = city_shade(', '0.90f',n,
          'float w374='+weight(pt)+'; '+diagnostic('3u',pt))
        old='TerrainShare '+shared+' = no_share();'
        s=one(s,old,old+f'''
        if (w374>=1.0f) {{ {shared}.open=0.86f; {shared}.relief=1.0f; }}
        else if (w374>0.0f) {var}=metal::mix({var},0.90f,w374);''',n)
    s=one(s,'    TerrainShare share_1,','    TerrainShare share_1, float ridgeFade374,')
    for k,n,wt in [('_e16',1,'w374'),('_e91',2,'w374'),('_e1926',1,'0.0f')]:
        lines=[q for q in s.splitlines() if ' = hills_lit(' in q and k+', g,' in q]
        assert len(lines)==n
        s=one(s,lines[0],lines[0].replace(k+', g,',k+', '+wt+', g,'),n)
    s=one(s,'            open = 1.0 - _e116;','''            open = 1.0 - _e116;
            if (ridgeFade374>0.0f) open=metal::mix(open,0.86f,ridgeFade374);''')
    # Near ground, architecture. Exclude back-facing walls (unattenuated sky AO),
    # glazings and water, airport & landing and non-architectural receivers.
    # Observe the original 0.04 wall threshold before mixing the final residual.
    h='    if (!(_e93)) {\n        float _e140 = flight_sun('
    ge='''    float key374=metal::rint(s_23.paint.w);
    bool wall374=s_23.part==3.5f && metal::dot(n_28,g.sun.xyz)>0.0f &&
        ((s_23.paint.w>=38.0f && s_23.paint.w<=45.0f) || key374==64.0f);
    bool safe374=(!airport_2 && !landing_1 && !metal::all(metal::abs(runway_q)<_e70.zw) && (base_5 || wall374));
    float w374=safe374 ? '''+weight('p_80')+''' : 0.0f;
    if(w374>0.0f) {
        // Keep the transition fully outside both protected rectangles.
        metal::float2 a374=metal::abs(runway_q+metal::float2(150.0f,0.0f))-metal::float2(710.0f,2210.0f);
        metal::float2 b374=metal::abs(runway_q)-_e70.zw;
        float gap374=metal::min(metal::max(a374.x,a374.y),metal::max(b374.x,b374.y));
        w374 *= metal::smoothstep(0.0f,32.0f,gap374);
        if(wall374) w374 *= metal::smoothstep(0.0f,0.06f,metal::dot(n_28,g.sun.xyz));
    }
    '''+diagnostic('(base_5?2u:(architectural_surface(s_23.part)?1u:4u))','p_80')+'\n'
    s=one(s,h,ge+h,2)
    gate('float _e141 = crown_sun(','0.86f',2)
    gate('float _e174 = city_shade(','0.90f',2)
    s=one(s,'        if (blended) {\n            share_2.open = _e141;', '''        if (base_5 && w374>0.0f) _e141=metal::mix(_e141,0.86f,w374);
        if (blended) {
            share_2.open = _e141;''',2)
    s=one(s,'        city_1 = _e174;','''        if (base_5 && w374>0.0f) _e174=metal::mix(_e174,0.90f,w374);
        city_1 = _e174;''',2)
    # The smooth residual is applied only *after* baseline wall attenuation,
    # keeping the aircraft and dynamic vessel multiplier, even for vis<=0.04.
    s=one(s,'        vis_3 = (landing_1 ? 1.0 : _e140) * _e141;','''        float dynamic374=_e140;
        vis_3 = (landing_1 ? 1.0 : _e140) * _e141;''',2)
    s=one(s,'            vis_3 = _e171 * _e170;','''            vis_3 = _e171 * _e170;
            dynamic374 *= _e170;''',2)
    s=one(s,'            vis_3 = _e275 * _e273;','''            vis_3 = _e275 * _e273;
            dynamic374 *= _e273;''',2)
    s=one(s,'            vis_3 = _e312 * (1.0 - (0.97 * _e307));\n        }','''            vis_3 = _e312 * (1.0 - (0.97 * _e307));
        }
        if (!base_5 && w374>0.0f)
            vis_3=metal::mix(vis_3,0.03f * 0.64f * dynamic374,w374);''',2)
    # The interpolated lower bound implies a saturated original mountain.
    # Don't change residual albedo or any other lighting terms.
    if on:
        s=one(s,'float _e307 = ridge_eclipse(p_80, g, ridge_mask);','float _e307 = w374>=1.0f ? 1.0f : ridge_eclipse(p_80, g, ridge_mask);',2)
        s=one(s,'float _e1485 = relief_umbra(s_23.paint.w, p_80, g, ridge_mask);','float _e1485 = w374>=1.0f ? metal::max(1.0f,s_23.paint.w) : relief_umbra(s_23.paint.w, p_80, g, ridge_mask);')
    st=s.index('metal::float4 a3t_solid_lighting('); en=s.index('inline float t2b_world(',st)
    s=s[:st]+original_glass+s[en:]
    marker='float district_shadow('
    s=one(s,marker, (bound if on else '')+(audit if count else '')+marker)
    assert ('atomic_' in s)==count
    return s
for on,count,stem in [(True,False,'on'),(False,True,'count-off'),(True,True,'count-on')]:
    code=emit(on,count)
    (out/(stem+'.metal')).write_text(code)
for stem in ('on','count-off','count-on'):
    air=out/(stem+'.air')
    subprocess.run(['xcrun','-sdk','macosx','metal','-std=metal3.0','-fpreserve-invariance','-target','air64-apple-macos13.0','-Werror=array-bounds','-c',str(out/(stem+'.metal')),'-o',str(air)],check=True)
    subprocess.run(['xcrun','-sdk','macosx','metallib',str(air),'-o',str(out/(stem+'.metallib'))],check=True)
    print(stem,'compiled',flush=True)
