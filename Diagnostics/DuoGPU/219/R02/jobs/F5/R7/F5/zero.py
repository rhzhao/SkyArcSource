"""Two independent CPU-only zero-factor experiments. No Metal source emission."""
from pathlib import Path
import sys,re
import patch
from verify import HERE,wrap,fn,compile_cpu,translate,check
from hashlib import sha256


def supported(noise,fmt):
    mask=patch._mask(noise)
    return (fmt=='RG8Unorm' and mask.count('.sample(')==1 and
            mask.count('noise_tex.sample(repeat_samp,')==1 and
            mask.count(', metal::level(0.0))')==1 and
            not re.search(r'\b(?:dfdx|dfdy|fwidth|gradient2d|bias)\s*\(',mask))


def slice_cpu(src,arm,mode):
    # Only edit the CPU translation of the original part 7 host block.
    body=translate(fn(wrap(src),'landscape'))
    gate='rapid' if arm=='lake' else 'froth'
    ids=[524,531,547] if arm=='lake' else [980]
    check(body.count('g.eye.w')==10,'clock count')
    for index in ids:
        match=patch._one(body,rf'float _e{index} = (noise\(.*?, noise_tex, repeat_samp\));')
        original=match[1]
        if mode=='A':
            statement=match[0]
        else:
            cond='true' if mode=='split' else '!canSkip('+gate+')'
            statement=f'float _e{index}=0.f; if({cond}){{ _e{index}={original}; }}'
        body=patch._replace(body,match[0],f'target={index}; '+statement+' target=0;')
    def after(text,extra):
        nonlocal body
        line=patch._one(body,r'^ +'+re.escape(text)+r'[^;]*;')[0]
        body=patch._replace(body,line,line+' '+extra)
    after('float rapid =','obs.rapid=rapid;')
    after('float whitewater =','obs.white=whitewater; obs.riff=riffles; obs.product=riffles*whitewater;')
    after('foam_1 = metal::max(((', 'obs.initial=foam_1;')
    after('float _e772 =','obs.foam=foam_1;')
    after('float froth =','obs.froth=froth;obs.burst=_e853;obs.falls=true;obs.pivot=pivot_3;')
    after('float spray =','obs.spray=spray;obs.weight=froth*(.51f+(.49f*spray));')
    after('metal::float3 _e1019 =','obs.surface=surface;obs.ray=mirror_ray;obs.normal=water_n;')
    return body


def run(base):
    base=Path(base)
    inputs=base.parent/'src218/graphics/src/apple/inputs.rs'
    records=dict((x[66:],x[:64]) for x in (base.parent/'218.sha256').read_text().splitlines())
    check(sha256((base.parent/'218.sha256').read_bytes()).hexdigest()=='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6','source manifest')
    check(sha256(inputs.read_bytes()).hexdigest()==records['graphics/src/apple/inputs.rs'],'noise input drift')
    fmt=patch._one(inputs.read_text(),r'let noise = upload\(d, "noise", \[n, n\], MTLPixelFormat::(\w+), 2, &noise\(\)\)')[1]
    bases=patch.frozen(base)
    common=(HERE/'cpu.cpp').read_text().split('// @MSL')[0]
    common=common[:common.index('float noise(')]+common[common.index('float noise3_('):]
    common=common.replace('template<class T,access A> struct texture2d { int id; };\nstruct sampler {};','''struct sampler {};
using std::floor;
float2 floor(float2 v){return {floorf(v.x),floorf(v.y)};}
float2 fract(float2 v){return v-floor(v);}
float level(float x){return x;}
template<class T,access A> struct texture2d {int id;float4 sample(sampler,float2,float)const;};''')
    for arm in ['lake','spray']:
        code=run_calls=''
        for i,lib in enumerate(patch.LIBS):
            src=bases[lib];noise=fn(src,'noise')
            check(supported(noise,fmt),'unsupported texture')
            check(not supported(noise,'RG8Snorm'),'signed input')
            for replacement in ('',', metal::level(1.0)',', metal::gradient2d(x,y)'):
                check(not supported(noise.replace(', metal::level(0.0)',replacement),fmt),'unknown derivatives')
            for key in ['dfdx','dfdy','fwidth']:
                check(not supported(noise.replace('metal::floor(',f'metal::{key}('),fmt),'derivative drift')
            helpers=['noise','packet','rotate','sat','gradient','water_light','wash_phase','shore_wash',
                     'period_has','no_direct_sun','sunset','at_night','afterglow','twilight','sunColor','water_radiance']
            code+='namespace test_'+lib+' {\n'+translate('\n'.join(fn(src,n) for n in helpers))+'\n'
            code=code.replace('float d_16 =','++washCalls; float d_16 =')
            for mode in ('A','split','on'):
                code+='namespace '+mode+' {\n'+slice_cpu(src,arm,mode)+'\n}\n'
            code+='}\n'
            prefix='test_'+lib+'::'
            run_calls+=f'run("{lib}",{i},'+','.join(prefix+m+'::landscape' for m in ('A','split','on'))+');\n'
        print(arm,'standalone CPU. RG8Unorm pinned. 5 x 7 negative format, LOD and derivative mutations rejected.',flush=True)
        unit=common+(HERE/'zero_cpu.cpp').read_text().replace('// @KERNELS',code).replace('// @RUN',run_calls).replace('@LAKE','true' if arm=='lake' else 'false')
        for fast in (False,True,"stress"):compile_cpu(unit,arm+'-zero',fast)


if __name__=='__main__':run(Path(sys.argv[1]))
