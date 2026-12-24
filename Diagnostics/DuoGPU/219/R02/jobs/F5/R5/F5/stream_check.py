"""CPU-only full lake branch and final sample coordinates, no GPU resources."""
from pathlib import Path
import sys
import patch
from patch import _mask,_one,_active,_function,_body,_replace,_insert,BRANCHES
from verify import HERE, compile_cpu, check, translate, wrap, fn

# Match both producers independently of Naga numbering. Leave riffles and mix intact.
def _stream_pair(body):
    masked=_mask(body)
    def read(phase):
        return _one(masked,r'^        float (\w+) = noise\((\(p_72\.xz - '+phase+
                    r'\) \* 0\.115), noise_tex, repeat_samp\);')
    a,b=read('advect'),read('next')
    _one(masked,r'float stream = metal::mix\('+a[1]+', '+b[1]+r', weight_1\);')
    if a.end()>=b.start() or masked[a.end():b.start()].strip():
        raise ValueError('F5 non-adjacent stream producers')
    return a,b


def _rejected_trial(src: str, mode='on') -> str:
    if not _active(src,mode):
        return src
    land=_function(src,'landscape')
    body=_body(land,BRANCHES[1][2])
    a,b=_stream_pair(body)
    # Frozen noise must have explicit level zero. Reject unknown derivatives
    # rather than conditionally evaluating an implicit-LOD sample.
    noise=_function(src,'noise')
    coord=_one(_mask(noise),r'noise_tex\.sample\(repeat_samp, (.+), metal::level\(0\.0\)\);')
    begin=noise.index('    metal::float2 i_17 =')
    end=noise.index('    metal::float4 _e20 =')
    helper='inline metal::float2 f5_stream_uv(metal::float2 p_2) {\n'+noise[begin:end]+\
        '    return '+noise[coord.start(1):coord.end(1)]+';\n}'
    if mode=='on':
        helper+="""

inline bool f5_same_request(metal::float2 a, metal::float2 b) {
    metal::uint2 x = as_type<metal::uint2>(a);
    metal::uint2 y = as_type<metal::uint2>(b);
    return (x.x == y.x) && (x.y == y.y) &&
           ((x.x & 0x7f800000u) != 0x7f800000u) &&
           ((x.y & 0x7f800000u) != 0x7f800000u);
}"""
    def emit(match,uv,guard):
        line='        metal::float2 '+uv+' = f5_stream_uv('+match[2]+');\n'
        expr='noise_tex.sample(repeat_samp, '+uv+', metal::level(0.0)).x'
        if guard:
            expr='f5_same_request(f5_uv0, f5_uv1) ? '+a[1]+' : '+expr
        return line+'        float '+match[1]+' = '+expr+';'
    new=(body[:a.start()]+emit(a,'f5_uv0',False)+body[a.end():b.start()]+
         emit(b,'f5_uv1',mode=='on')+body[b.end():])
    return _insert(src,land,helper,_replace(land,body,new),'stream '+mode)


RESOURCES = '''
using uint2=unsigned __attribute__((ext_vector_type(2)));
float2 floor(float2 v){return {floorf(v.x),floorf(v.y)};}
float2 fract(float2 v){return v-floor(v);}
float level(float x){return x;}
struct sampler {};
template<class T,access A> struct texture2d {int id;float4 sample(sampler,float2,float)const;};
'''

LOG = '''
template<class T> T as_type(float2 v){T x;static_assert(sizeof(x)==sizeof(v));memcpy(&x,&v,sizeof(v));return x;}
std::vector<float2> coords;
int physical;
float logical(float2 uv,float lod,int id,float v){
    coords.push_back(uv);record(uv);record(lod);record(float(id));record(v);
    return v;
}
template<class T,metal::access A> float4 metal::texture2d<T,A>::sample(sampler,float2 uv,float lod)const{
    if(lod!=0.f || id!=1)std::abort();
    ++physical;
    float v=fract(sinf(uv.x+1.53f*uv.y)*157.7f);
    return {logical(uv,lod,id,v),0,0,1};
}
bool same(int i,int j){return !memcmp(&coords.at(i),&coords.at(j),sizeof(float2));}
template<class Pred> void checkBits(Pred pred){
    float2 z={0,0},nz={-0.f,0},x={NAN,0},y={0,INFINITY},a={1,2},b={1,nextafterf(2,3)};
    if(!pred(a,a)||!pred(z,z)||pred(z,nz)||pred(x,x)||pred(y,y)||pred(a,b))std::abort();
}
'''

def test(base):
    libs=patch.frozen(base)
    unit=(HERE/'cpu.cpp').read_text()
    unit=unit[:unit.index('template<class T,access A>')]+RESOURCES+unit[unit.index('namespace raytracing'):]
    unit=unit[:unit.index('float noise(')]+LOG+unit[unit.index('float noise3_('):]
    unit=unit.replace('    Stats control,candidate;', '''    Stats control,candidate;
    int saved=0,disagree=0,zero=0,micro=0,samples[3]={};''')
    unit=unit.replace('        float falls=', '''        if(i%7==1)flow=i%2?0.f:-0.f;
        if(i%7==2)flow=std::ldexp(1.f,-10-int((i/7)%16));
        if(i%7==3){p.x=edge((i%2?-255.5f:.0f)/.115f,i);p.z=edge(-.5f/.115f,i/3);}
        if(i%7==4){p.x=edge(-24576.f,i);p.z=edge(24576.f,i/3);}
        if(i%13==0)t=edge(1.f/.24f,i);
        float falls=''')
    unit=unit.replace('            events.clear();','            events.clear(); coords.clear(); physical=0;')
    unit=unit.replace('        auto reference=events;', '''        auto reference=events;
        int reads=physical;
        if(reads!=int(coords.size()) || reads<14)return 5;
        bool match=same(0,1);
        disagree+=match && !same(11,12);
        zero+=flow==0; micro+=flow>0 && flow<.001f;
        if(flow==0 && !match)return 6;
        saved+=match; samples[0]+=reads;''')
    unit=unit.replace('        run(split);','        run(split); samples[1]+=physical; if(physical!=reads)return 7;')
    unit=unit.replace('        run(hand);','        run(hand); samples[2]+=physical; if(physical!=reads-int(match))return 8;')
    unit=unit.replace('    return control.diffs || candidate.diffs;',r'''    std::printf("stream %s zero=%d micro=%d pairRequests(A/split/on)=%d/%d/%d allNoiseReads=%d/%d/%d saved=%d streamEqualRifflesDifferent=%d\n",lib,zero,micro,2*count,2*count,2*count-saved,samples[0],samples[1],samples[2],saved,disagree);
    if(control.diffs || !disagree || saved<=zero || saved>=count) return 16;
    return candidate.diffs!=0;''')
    unit=unit.replace('        candidate.compare(reference,events);',r"""        auto before=candidate.diffs;
        candidate.compare(reference,events);
        if(!before && candidate.diffs) std::printf("first divergent sample=%d matchedPair=%d flow=%g\n",i,int(match),flow);""")
    code=run=''
    for i,lib in enumerate(patch.LIBS):
        src=libs[lib]
        common=['noise','packet','rotate','sat','gradient','water_light','wash_phase','shore_wash',
                'period_has','no_direct_sun','sunset','at_night','afterglow','twilight','sunColor']
        code+='namespace test_'+lib+' {\n'+'\n'.join(fn(src,n) for n in common).replace('float d_16 =','++washCalls; float d_16 =')
        night=patch._one(fn(src,'landscape'),r'bool \w+ = (at_night\(g?\));')[1]
        code+='\nbool dispatch(const Globals& g) { return '+night+'; }\n'
        for key,mode in [('a','off'),('s','split'),('b','on')]:
            text=_rejected_trial(src,mode)
            helper='' if key=='a' else fn(text,'f5_stream_uv')+'\n'
            if key=='b':helper+=fn(text,'f5_same_request')+'\n'
            block=wrap(text).replace('capturedNormal = water_n;', 'capturedNormal = water_n; record(water_n);record(mirror_ray);')
            if key=='b':
                block=patch._replace(block,'? _e315 : noise_tex.sample','? logical(f5_uv1, 0.0, noise_tex.id, _e315) : noise_tex.sample')
            check('record(water_n);' in block,'capture')
            code+='namespace '+key+' {\n'+helper+block+'}\n'
        code+='}\n'
        run+=f'checkBits(test_{lib}::b::f5_same_request);rc |= exercise("{lib}",{i},test_{lib}::a::run,test_{lib}::s::run,test_{lib}::b::run,test_{lib}::dispatch);\n'
    unit=unit.replace('// @MSL',translate(code)).replace('// @RUN',run)
    for fast in (False,True):
        try:
            compile_cpu(unit,'stream',fast)
        except AssertionError as e:
            if not fast or str(e)!='CPU divergence 1':
                raise
            print('REJECTED stream-on: CPU divergence. No assembly entry.',flush=True)
        else:
            if fast:
                raise AssertionError('O2 negative did not reproduce on this compiler')


if __name__=='__main__':
    test(Path(sys.argv[1]))
