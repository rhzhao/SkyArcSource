"""Reproduce F5 branch checks and CPU tests. No Metal compiler or device."""
import argparse
import importlib.util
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


def compile_cpu(unit,name,fast):
    tmp=Path(tempfile.mkdtemp(prefix=name+'-',dir=HERE/'tmp'))
    cpp=tmp/'unit.cpp'
    cpp.write_text(unit)
    env=dict(os.environ,TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/'modules'))
    opts=['-O2','-ffp-contract=fast'] if fast else ['-O0','-ffp-contract=off']
    print(name,*opts,flush=True)
    subprocess.run(['/usr/bin/clang++','-std=c++17','-fno-modules',*opts,str(cpp),'-o',str(tmp/'unit')],
                   env=env,check=True)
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


def cpu_material(bases,split,on):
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
    for fast in (False,True):
        compile_cpu(unit,'material',fast)


def variants(bases,transform):
    return tuple({l:transform(bases[l],mode) for l in patch.LIBS} for mode in ['split','on'])


def module(path):
    path=Path(path).resolve(strict=True)
    print(path.name,patch.sha256(path.read_bytes()).hexdigest(),flush=True)
    spec=importlib.util.spec_from_file_location('f5_compare_'+path.stem,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cpu_winner(bases,deferred,m3,compiler=compile_cpu):
    shared=['rotate','sat','vehicleBox','surface_hit','air_intersection','flying','city_query','city_ray','scene_ray']
    unique=set()
    for lib in patch.LIBS:
        src=bases[lib]
        # Reuse only byte-identical kernels, including the library extinction expression.
        code='\n'.join(fn(src,n) for n in shared)
        m3block=m3.block(src)
        check(m3block in m3.transform(src,'on'),'M3 block mismatch')
        check(patch.transform(m3.inject(src)).count(m3block)==1,'M3 injection composition')
        extra=patch._deferred_block(src)
        check(extra in deferred[lib],'deferred output mismatch')
        code+='\n'+m3block+'\n'+extra
        sha=patch._hash(code)
        print('winner fixture',lib,sha,flush=True)
        if sha in unique:
            continue
        unique.add(sha)
        commons=(HERE/'cpu.cpp').read_text().split('struct type_15')[0]
        unit=(HERE/'winner_cpu.cpp').read_text().replace('// @COMMON',commons).replace('// @KERNELS',translate(code))
        for fast in (False,True):
            compiler(unit,'winner',fast)


def reject(callback,*args):
    try:
        callback(*args)
    except ValueError:
        return
    raise AssertionError('unexpected acceptance: '+callback.__name__)


def boundaries(bases,material,winner):
    src=bases['hardware']
    sample='if (a) {\nif (b) {\n    } /* } */\n"\\"}"; // }\n int keep=7;\n          }else{}'
    check('int keep=7;' in patch._body(sample,'if (a) {'),'balanced body')
    reject(patch._body,'if (a) { /* } */','if (a) {')
    land=fn(src,'landscape')
    solar=patch._nosun(land)
    renamed=src.replace(land,re.sub(r'\b'+solar+r'\b','renumberedSun',land))
    check('vis_3, renumberedSun, g,' in patch.transform(renamed),'semantic solar binding')
    for t,outputs in ((patch.transform,material),(patch.transform_deferred,winner)):
        for lib,raw in bases.items():
            check(t(raw,'off')==raw,'off identity')
            if lib not in patch.LIBS:
                check(t(raw,'split')==raw==t(raw,'on'),'excluded')
        reject(t,'DRIFTED','off')
        reject(t,src,'unexpected')
        check(t(src+'\n// unrelated\n')==t(src)+'\n// unrelated\n','unrelated change')
        for old,new in [('0.106, 0.069, 0.043','0.106, 0.070, 0.043'),
                        ('0.041 + (0.122 *','0.042 + (0.122 *'),
                        ('p_20.y + 0.26','p_20.y + 0.25'),
                        ('dist_4 >= 3900.0','dist_4 >= 3800.0'),
                        ('if (k_6 == 31.0) {','if (k_6 == 31.0) { if (k_6 == 31.0) { }'),
                        ('bool '+solar+' = no_direct_sun(g);','bool '+solar+' = at_night(g);')]:
            check(old in src,'missing negative control '+old)
            reject(t,src.replace(old,new),'on')
        for raw in [x['hardware'] for x in (*material,*winner)]:
            for m in ('on','off','split'):
                reject(t,raw,m)
        for mode,outputs_by_lib in zip(('split','on'),outputs):
            for lib in reversed(patch.LIBS):
                a=bases[lib]
                b=outputs_by_lib[lib]
                check(t(a,mode)==b,'input order')
                check(b[b.index('struct sea_vsInput {'):]==a[a.index('struct sea_vsInput {'):],'sea suffix')
                for name in ('night_scene','shore_wash','scene_ray','city_ray','city_query','reflectedHit',
                             'reliefHit','flying','air_intersection','airHit','terrainReturn','building_light'):
                    check(fn(a,name)==fn(b,name),name+' changed')
                if t==patch.transform:
                    check(fn(a,'water_radiance')==fn(b,'water_radiance'),'shared radiance')
                    for owner,name,gate in patch.BRANCHES:
                        helper=fn(b,name)
                        decls=helper.split(') {')[0]
                        check('Surface ' not in decls and 'bool _e' not in decls,'helper signature')
                        check('return '+name+'(' in patch._body(fn(b,owner),gate),'dispatch')
                        if mode=='split':
                            projected=patch._project(patch._body(fn(a,owner),gate),name,patch._nosun(fn(a,'landscape')))
                            check(helper.endswith(projected.strip('\n')+'}'),'split branch')
                    check('f5_lake_wash' not in b and 'f5_night' not in b,'dead duplicate')
                else:
                    for owner in ('landscape','district_paving'):
                        check(fn(a,owner)==fn(b,owner),'winner changed material')
                    water=fn(b,'water_radiance')
                    check(water.replace('f5_water_scene(', 'scene_ray(')==fn(a,'water_radiance'),'winner rewiring')
                    core=fn(b,'f5_water_scene')
                    if mode=='split':
                        check(core.replace('f5_water_scene(', 'scene_ray(')==fn(a,'scene_ray'),'winner control')
                    else:
                        chain=['f5_flying(', 'reflectedHit(', 'surfaceColors[static_cast<uint>(city.y)].w',
                               'city.x < limit','reliefHit(', 'p_20.y + 0.26','terrainReturn(',
                               'material(cityID','building_light(','f5_air_shade(']
                        positions=[core.index(x) for x in chain]
                        check(positions==sorted(positions),'winner order')
                        check('nativeAny(' not in core and 'nativeHit(' not in core,'shadow path')
                        check('limit_3, false, g,' in fn(a,'city_ray'),'shadow=false')
                        check('    if (shadow) {' in fn(a,'city_query'),'city_query')
                        for call in ('nativeAny(','nativeHit('):
                            check(call in patch._body(fn(a,'city_query'),'if (shadow) {'),'shadow only')
                        check(fn(a,'scene_ray').splitlines()[-9:]==core.splitlines()[-9:],'extinction')
    print('PASS: 7 frozen sources, both independent arms, clean off, split projection, reverse order, 6 drift mutations per arm, unrelated edit, SSA renumber, braces/comments, dirty re-entry, night/sea/RT identity, shadow=false and winner ordering.',flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('--m3',type=Path,required=True)
    opts=parser.parse_args()
    (HERE/'tmp').mkdir(exist_ok=True)
    bases=patch.frozen(opts.base)
    material=variants(bases,patch.transform)
    winner=variants(bases,patch.transform_deferred)
    boundaries(bases,material,winner)
    cpu_material(bases,*material)
    cpu_winner(bases,winner[1],module(opts.m3))
    print('PASS: CPU preflight only. GPU pixels, actual primitive selection, frame generations and speed unverified.')


if __name__=='__main__':
    main()
