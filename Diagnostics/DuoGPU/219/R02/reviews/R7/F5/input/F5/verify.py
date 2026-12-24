"""Reproduce F5 branch checks and CPU tests. No Metal compiler or device."""
import argparse
from pinned import load
import os
from pathlib import Path
import re
import subprocess
import tempfile
import patch

HERE = Path(__file__).resolve().parent
fn = patch._function


def check(condition,msg):
    if not condition:
        raise AssertionError(msg)


def translate(s):
    s = re.sub(r'metal::float([234])\(', r'metal::make\1(', s)
    s = re.sub(r'\b(\d+\.\d+)\b', r'\1f', s)
    return s.replace('constant ', 'const ').replace('device ', '').replace('thread ', '')


def compile_cpu(unit,name,fast,capture=False):
    (HERE/'tmp').mkdir(exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix=name+'-',dir=HERE/'tmp'))
    cpp=tmp/'unit.cpp'
    cpp.write_text(unit)
    env=dict(os.environ,TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/'modules'))
    opts=['-O2','-ffp-contract=fast'] if fast else ['-O0','-ffp-contract=off']
    if fast=='stress':opts=['-O2','-ffast-math']
    print(name,*opts,flush=True)
    subprocess.run(['/usr/bin/clang++','-std=c++17','-fno-modules',*opts,str(cpp),'-o',str(tmp/'unit')],
                   env=env,check=True)
    if capture:
        proc=subprocess.run([str(tmp/'unit')],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        return proc.returncode,proc.stdout
    result=subprocess.run([str(tmp/'unit')],env=env)
    check(result.returncode==0,'CPU divergence '+str(result.returncode))


NIGHT = 'if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {'


def wrap(src):
    # Compile the actual caller expressions from each variant with their
    # original argument types. Only the irrelevant surrounding arms are removed.
    names = ['water_radiance','night_scene','district_paving','landscape']
    code = fn(src,names[0])+'\n'
    for name in ('f5_river','f5_lake'):
        if name+'(' in src:
            code+=fn(src,name)+'\n'
    for name,gate in [('night_scene',NIGHT),('district_paving',patch.BRANCHES[0][2]),
                      ('landscape',patch.BRANCHES[1][2])]:
        original=fn(src,name)
        body=patch._body(original,gate)
        if name=='landscape':
            solar=patch._nosun(original)
            head='''metal::float4 landscape(Surface s_22, metal::float3 p_72, float dist_16,
                float footprint_1, float light_5, float vis_3, const Globals& g, Tex noise_tex,
                Samp repeat_samp, Tex height_tex, Tex twilight_map, Tex sky_volume,
                const type_15& vehicleColors, AS nativeVehicle, AS nativeScene, const type_15& surfaceColors,
                AS nativeRelief, Tex ridge_mask, const _mslBufferSizes& _buffer_sizes) {
'''+'    bool '+solar+' = no_direct_sun(g);\n'
            if patch.LOCALS in original:
                head+=patch.LOCALS
        else:
            head=original[:original.index(') {')+3]
        code+=head+body+'}\n'
    capture='capturedNormal = '
    code=re.sub(r'(metal::float3 mirror_ray = metal::reflect\(\w+, (\w+)\);)',
                r'\1 '+capture+r'\2; alignment = sat(metal::dot(mirror_ray,g.sun.xyz));',code)
    check(code.count(capture)==1,'capture normal')
    return code+'''
void run(Surface s,float3 p,float d,float fp,float light,float vis,const Globals& g,float4 riverPaint,float3 ray) {
    auto a=landscape(s,p,d,fp,light,vis,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
    record(a.xyz); record(a.w);
    record(district_paving(riverPaint,p,fp,s.n,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
    record(night_scene(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
    record(water_radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
}
'''


def material_unit(bases,split,on):
    code=''
    run=''
    for i,lib in enumerate(patch.LIBS):
        src=bases[lib]
        shared=['packet','rotate','sat','gradient','water_light','wash_phase','shore_wash',
                'period_has','no_direct_sun','sunset','at_night','afterglow','twilight','sunColor']
        code+='namespace test_'+lib+' {\n'
        code+='\n'.join(fn(src,n) for n in shared).replace('float d_16 =','++washCalls; float d_16 =')
        night=patch._one(fn(src,'landscape'),r'bool \w+ = (at_night\(g?\));')[1]
        code+='\nbool dispatch(const Globals& g) { return '+night+'; }\n'
        for arm,source in [('a',src),('s',split[lib]),('b',on[lib])]:
            code+='namespace '+arm+' {\n'+wrap(source)+'}\n'
        code+='}\n'
        run+=f'rc |= exercise("{lib}",{i},test_{lib}::a::run,test_{lib}::s::run,test_{lib}::b::run,test_{lib}::dispatch);\n'
    unit=(HERE/'cpu.cpp').read_text().replace('// @MSL',translate(code)).replace('// @RUN',run)
    return unit


def cpu_material(bases,split,on):
    unit=material_unit(bases,split,on)
    for fast in (False,True):
        compile_cpu(unit,'material',fast)


def variants(bases,transform):
    return tuple({l:transform(bases[l],mode) for l in patch.LIBS} for mode in ['split','on'])


def reject(callback,*args):
    try:
        callback(*args)
    except ValueError:
        return
    raise AssertionError('unexpected acceptance: '+callback.__name__)


def cpu_schedule(bases,height,prefetch):
    commons=(HERE/'cpu.cpp').read_text().split('template<class T,access A> struct texture2d')[0]
    commons+='struct sampler {};\n}\nusing metal::float2; using metal::float3; using metal::float4;\n'
    code=run=''
    for lib in patch.LIBS:
        src=bases[lib]
        shared=['no_direct_sun','period_has','sunset','afterglow','marine_drift','wind_coord','noise','noise3_','mass','sun_visibility','fbm','bed','sat','packet','rotate','gradient']
        code+='namespace k_'+lib+' {\n'+'\n'.join(fn(src,n) for n in shared)+'\n'
        for name,h in [('a',src),('s',height[0][lib]),('h',height[1][lib]),('p',prefetch[1][lib])]:
            code+='namespace '+name+' {\n'
            if name!='a':
                code+=fn(h,'f5_bed')+'\n'
            land=fn(h,'landscape')
            lead=land.split('    c_23 = s_22.paint.xyz;\n',1)[1].split(patch.BRANCHES[1][2],1)[0]
            body=patch._body(land,patch.BRANCHES[1][2])
            end=patch._one(body,r'float optical = .*?;').end()
            code+='void test(Surface s_22,float3 p_72,float dist_16,float footprint_1,const Globals& g,Tex noise_tex,Samp repeat_samp,Tex height_tex){\n'
            code+='bool '+patch._nosun(land)+' = no_direct_sun(g);\n'+lead+body[:end]+'\n'
            code+='put(light_5);put(mirror_ray.x);put(mirror_ray.y);put(mirror_ray.z);put(depth_4);put(optical);\n}\n}\n'
        code+='}\n'
        ns='k_'+lib+'::'
        run+='rc |= exerciseSchedule("'+lib+'", {'+', '.join(ns+x+'::test' for x in 'ashp')+'}, '+ns+'sunset, '+ns+'afterglow);\n'
    code=translate(code).replace('static_cast<metal::int2>(', 'metal::trunc2(')
    code=code.replace('metal::int2(', 'metal::makei(').replace('metal::uint2(', 'metal::makeu(')
    unit=(HERE/'schedule_cpu.cpp').read_text().replace('// @COMMON',commons).replace('// @KERNELS',code).replace('// @RUN',run)
    for fast in (False,True):
        compile_cpu(unit,'schedule',fast)


def boundaries(bases,sets,m3):
    sample='if (a) {\nif (b) {\n    } /* } */\n"\\"}"; // }\n int keep=7;\n          }else{}'
    check('int keep=7;' in patch._body(sample,'if (a) {'),'balanced body')
    reject(patch._body,'if (a) { /* } */','if (a) {')
    check(fn('__attribute__((always_inline)) inline float probe() { return 1.0; }','probe').endswith('}'),'inline attribute')
    reject(load,'M1',HERE/'patch.py')
    reject(load,'M3',HERE/'patch.py')
    src=bases['hardware']
    land=fn(src,'landscape')
    solar=patch._nosun(land)
    renamed=src.replace(land,re.sub(r'\b'+solar+r'\b','renumberedSun',land))
    check('vis_3, renumberedSun, g,' in patch.transform(renamed),'solar binding')
    comment='\n// f5_ref cf5_ref district_paving() night_scene() return \n/* F5Air if (s_22.part == 7.0) { */\n'
    note='constant float cf5_reference = 0.0;\n'+src.replace(land,land.replace('    float jet_1', '    // if (s_22.part == 7.0) { district_paving(\n    float jet_1'))+comment
    injected=m3.inject(src)
    bad=[src+'\nfloat f5_collision;\n',src+'\n// duo219 F5 R3\n',src+'\nfloat m3_scene_hit;\n',
         m3.transform(src,'on'),injected.replace(patch.END,''),injected.replace('h.kind = 4u;', 'h.kind = 3u;'),
         injected+'\n'+m3.block(src),src.replace('p_20.y + 0.26','p_20.y + 0.25'),
         src.replace('dist_4 >= 3900.0','dist_4 >= 3800.0'),
         src.replace('0.106, 0.069, 0.043','0.106, 0.070, 0.043'),
         src.replace('0.041 + (0.122 *','0.042 + (0.122 *'),
         src.replace('bool '+solar+' = no_direct_sun(g);','bool '+solar+' = at_night(g);'),
         src.replace(patch.LOCALS,''),
         src.replace(fn(src,'scene_ray'),fn(bases['clear_dusk'],'scene_ray'))]
    bad.append(src+'\n// duo219 F1 on\n')
    glass=fn(src,'city_reflection')
    bad.append(src.replace(glass,glass.replace('dist_15, false, g','dist_15, true, g')))
    orig_noise=fn(src,'noise')
    for lod in ('',', metal::level(1.0)'):
        bad.append(src.replace(orig_noise,orig_noise.replace(', metal::level(0.0)',lod)))
    bad.append(src+'\nconstant float cf5_reference = 0.0;\n')
    for before,after in [('0.97 * s_22.occlusion.x','0.96 * s_22.occlusion.x'),
                         ('s_22.local + (_e5.xyz','s_22.p + (_e5.xyz'),
                         ('length(s_22.p - _e27.xyz)','length(p_72 - _e27.xyz)'),
                         ('max(0.01, metal::length(_e54))','max(0.02, metal::length(_e54))'),
                         ('depth_4 = metal::max(0.0, p_72.y - _e442)','depth_4 = metal::max(0.0, p_72.y - _e226)')]:
        bad.append(src.replace(land,land.replace(before,after,1)))
    sea=src.index('struct sea_vsInput {')
    bad.append(src[:sea]+src[sea:].replace('scene_ray(', 'other_ray(',1))
    renum=land
    for name,to in [('_e442','_e999'),('_e226','_e888'),('_e231','_e777'),(solar,'renumberedSun')]:
        renum=re.sub(r'\b'+name+r'\b',to,renum)
    renum=renum.replace('    float _e777 = sun_visibility','    // ok\n    float _e777 = sun_visibility')
    renum=renum.replace(' * _e777);',' * _e777); // ok')
    renum=renum.replace(patch.BRANCHES[1][2],patch.BRANCHES[1][2]+' /* note s_22.p */')
    check('); // ok' in renum,'trailing comment')
    legal=src.replace(land,renum)
    for name in ('sky_from','marine_drift','room_light','moon_water','street_lux','district_normal',
                 'town_sun','detail_sun','terrainReturn','building_light','bed','packet','gradient','sunset','twilight','water_light',
                 'sunColor','horizon','fog','tonemap','fbm','sun_visibility','mass','wind_coord','noise','noise3_'):
        orig=fn(src,name)
        bad.append(patch._replace(src,orig,orig.replace(') {',', float unexpected) {',1)))
    check(all(item!=src for item in bad),'missing negative anchor')
    for mode in ('off','split','on'):
        for item in bad:
            reject(patch._active,item,mode)
    print('PASS guards:',len(bad),'negative inputs x 3 modes, wrong M1/M3 pins rejected, balanced masks, always_inline, SSA renumber.',flush=True)
    unchanged=['sea_fs','night_scene','shore_wash','water_radiance','scene_ray','city_ray','city_query',
               'reflectedHit','reliefHit','flying','air_intersection','airHit','terrainReturn',
               'building_light','bed','sun_visibility','fbm','mass','noise','noise3_','city_reflection']
    # sea_fs is an entry point; check the entire sea suffix instead of treating it as a helper.
    with_comment=src.replace('bed(p_72.xz, height_tex);','bed(p_72.xz, height_tex); // height note')
    shifted=patch.transform_prefetch(with_comment)
    check('f5_bed(p_72.xz, height_tex); // height note' in shifted,'height comment')
    for arm,t in patch.ARMS.items():
        check(t(legal,'off')==legal,'renumber off')
        check('/* note s_22.p */' in t(legal,'split'),'preserve field comment')
        check('); // ok' in t(legal,'on'),'preserve trailing comment')
        reject(t,'DRIFTED','off')
        reject(t,src,'unexpected')
        for mode in ('off','split','on'):
            check(t(note,mode).endswith(comment),'unrelated comments and identifier')
            for outputs in sets.values():
                for result in outputs:
                    reject(t,result['hardware'],mode)
            for lib in ('apple','post'):
                clean=bases[lib]+'\n// note\n'
                check(t(bases[lib],mode)==bases[lib] and t(clean,mode)==clean,'excluded')
                reject(t,clean+'// duo219 F1 on\n',mode)
        for lib in reversed(patch.LIBS):
            a=bases[lib]
            injected=m3.inject(a)
            check(t(a,'off')==a and t(injected,'off')==injected,'off identity')
            am=patch._mask(a)
            for mode,outputs in zip(('split','on'),sets[arm]):
                b=outputs[lib]
                bm=patch._mask(b)
                check(b==t(a,mode),'order dependence')
                check(t(injected,mode)==m3.inject(b),'M3 cold block composition')
                check((HERE/'evidence'/(arm+'-'+mode)/(lib+'.metal')).read_bytes()==b.encode(),'artifact drift')
                check(b[b.index('struct sea_vsInput {'):]==a[a.index('struct sea_vsInput {'):],'sea suffix')
                for n in unchanged[1:]:
                    check(fn(a,n,am)==fn(b,n,bm),n+' changed')
                check('F5Air' not in b and 'm3_scene_' not in b,'shared ownership')
                lake=patch._body(fn(b,'landscape',bm),patch.BRANCHES[1][2])
                if arm=='material':
                    for owner,name,gate in patch.BRANCHES:
                        helper=fn(b,name,bm)
                        check('return '+name+'(' in patch._body(fn(b,owner,bm),gate),'caller drift')
                        if mode=='split':
                            projected=patch._project(patch._body(fn(a,owner,am),gate),name,patch._nosun(fn(a,'landscape',am)))
                            check(helper.endswith(projected.strip('\n')+'}'),'split drift')
                        else:
                            check('float t =' not in helper and _clock_count(helper)==(3 if name=='f5_river' else 10),'clock drift')
                else:
                    orig=patch._body(fn(a,'landscape',am),patch.BRANCHES[1][2])
                    moved=arm=='prefetch' and mode=='on'
                    check(lake.count('\n')==orig.count('\n'),'extra empty line')
                    if not moved:
                        check(lake.replace('f5_bed(','bed(')==orig,'body drift')
                    if arm=='prefetch' or mode=='split':
                        check(fn(b,'f5_bed',bm)=='inline '+fn(a,'bed',am).replace('float bed(','float f5_bed('),'helper drift')
                    check('f5_lake_light' not in b,'quarantine')
                    check(fn(b,'f5_bed',bm).count('height_tex.read(')==4,'height read count')
                    check((lake.index('f5_bed(')<lake.index('packet('))==moved,'height schedule')
                    check(lake.count('f5_bed(p_72.xz, height_tex)')==1,'height argument')
        print('PASS',arm,'5 RT libraries + 2 pass-through, off/split/on, reverse order, untouched RT/sea/night, M3 injection both orders, duplicate rejection.',flush=True)


def _clock_count(text):
    return patch._mask(text).count('g.eye.w')


def main():
    from compare_m3 import compare
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('--m3',type=Path,required=True)
    opts=parser.parse_args()
    m3=load('M3',opts.m3)
    bases=patch.frozen(opts.base)
    sets={name:variants(bases,t) for name,t in patch.ARMS.items()}
    boundaries(bases,sets,m3)
    cpu_material(bases,*sets['material'])
    cpu_schedule(bases,sets['height'],sets['prefetch'])
    compare(bases,m3)
    print('PASS CPU and static only. Metal compilation, hardware IDs, pixels, frame generations and cost unverified.')


if __name__=='__main__':
    main()
