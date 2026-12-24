"""E2: compile the F source text of wall_finish / noise / curb_line / the wall gate with clang (f32, no contraction)
and compare with A3's 27 rows; then mutate the text to see what the 27 rows can detect."""
import csv, json, re, subprocess, struct
from pathlib import Path
E = Path(__file__).resolve().parent; T = E/'tmp'; F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F')
def func(src, name, ret):
    i = re.search(r'^(?:inline )?'+re.escape(ret)+' '+name+r'\(', src, re.M).start(); j = src.index('\n}\n', i)+3; return src[i:j]
SHIM = r'''
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <vector>
namespace metal { struct float2{float x,y; float2(){x=y=0;} float2(float a):x(a),y(a){} float2(float a,float b):x(a),y(b){} float2 yx_()const{return {y,x};}};
struct float3{float x,y,z; float3(){x=y=z=0;} float3(float a):x(a),y(a),z(a){} float3(float a,float b,float c):x(a),y(b),z(c){} float2 xz_()const{return {x,z};}}; struct float4{float x,y,z,w;};
#define O2(o) inline float2 operator o(float2 a,float2 b){return {a.x o b.x,a.y o b.y};} inline float3 operator o(float3 a,float3 b){return {a.x o b.x,a.y o b.y,a.z o b.z};}
O2(+) O2(-) O2(*) O2(/)
inline float abs(float a){return fabsf(a);} inline float floor(float a){return floorf(a);} inline float fract(float a){return fminf(a-floorf(a),0x1.fffffep-1f);} inline float cos(float a){return cosf(a);} inline float rint(float a){return rintf(a);}
inline float min(float a,float b){return fminf(a,b);} inline float max(float a,float b){return fmaxf(a,b);} inline float clamp(float a,float l,float h){return fminf(fmaxf(a,l),h);}
inline float2 abs(float2 a){return {fabsf(a.x),fabsf(a.y)};} inline float2 floor(float2 a){return {floorf(a.x),floorf(a.y)};} inline float2 fract(float2 a){return {fract(a.x),fract(a.y)};}
inline float smoothstep(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3.f-2.f*t);} inline float3 mix(float3 a,float3 b,float t){return {a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t,a.z+(b.z-a.z)*t};} inline float mix(float a,float b,float t){return a+(b-a)*t;}
struct lod{float v;}; inline lod level(float v){return {v};} struct sampler{}; namespace access{struct sample;}
extern std::vector<float> tex; extern int reads; extern std::vector<float2> at;
template<class A,class B> struct texture2d{ float4 sample(sampler,float2 u,lod) const{ ++reads; at.push_back(u); float x=u.x*256.f-.5f,y=u.y*256.f-.5f; int a=(int)floorf(x),b=(int)floorf(y); float f=x-floorf(x),g=y-floorf(y);
 auto T=[&](int i,int j){return tex[(j&255)*256+(i&255)];}; return {mix(mix(T(a,b),T(a+1,b),f),mix(T(a,b+1),T(a+1,b+1),f),g),0,0,0}; } }; }
'''
def lit(s):                      # MSL literals are float; swizzles become calls
    s = re.sub(r'(?<![\w.])(\d+\.\d+)(?![\w.])', r'\1f', s); return s.replace('.yx', '.yx_()').replace('.xz', '.xz_()')
def build(src, ns, wall=None, gate=None, sat=None):
    g = gate or re.search(r'if \((\(\(s_22\.paint\.w >= 38\.0\).*?)\) \{\n(?:.*\n){2}\s*metal::float3 _e2389 = wall_finish\((.*?), _e2387', src).groups()
    body = ''.join([func(src, 'sat', 'float'), func(src, 'noise', 'float'), func(src, 'curb_line', 'float'), wall or func(src, 'wall_finish', 'metal::float3')])
    els = re.search(r'\} else \{\n(\s*float _e1137.*?c_19 = _e1154.*?;)', src, re.S).group(1)
    f = f'''namespace {ns} {{ {lit(body)}
 struct S {{ metal::float4 paint; }};
 int run(float w,metal::float3 colour,metal::float3 p,metal::float3 n,float fp,metal::float3& c){{ metal::texture2d<float,metal::access::sample> noise_tex; metal::sampler repeat_samp; S s_22; s_22.paint.w=w; float material_1=metal::rint(w);
  if(material_1 >= 32.0f && ({lit(g[0])})) {{ c = wall_finish({lit(g[1])},colour,p,n,fp,noise_tex,repeat_samp); return 1; }}
  metal::float3 p_42=p,n_12=n,c_19=colour; float fp_6=fp; {lit(els)} c=c_19; return 0; }} }}
'''
    return f, g
src = {k: (F/f'{k}.metal').read_text() for k in ('daylight', 'clear_dusk')}
W = func(src['daylight'], 'wall_finish', 'metal::float3')
base, gate = build(src['daylight'], 'day')
def sub(a, b, n=1):
    assert W.count(a) >= 1, a; return W.replace(a, b, n)
muts = {
 'span39_x': sub('metal::float2(2.7, 1.65)', 'metal::float2(1.35, 1.65)'), 'span39_y': sub('metal::float2(2.7, 1.65)', 'metal::float2(2.7, 0.825)'), 'span40_x': sub('0.356, 0.132', '0.178, 0.132'), 'span41_x': sub('0.84, 1.21', '0.42, 1.21'), 'span40': sub('0.356, 0.132', '0.356, 0.133'), 'span41': sub('0.84, 1.21', '0.85, 1.21'), 'span_default': sub('1.44, 0.68', '1.45, 0.68'),
 'stagger38': sub('(k_2 == 38.0) || (k_2 == 40.0)', '(k_2 == 40.0)'), 'stagger40': sub('(k_2 == 38.0) || (k_2 == 40.0)', '(k_2 == 38.0)'), 'mortar40': sub('0.008', '0.019'), 'lime40': sub('0.44 : -0.39', '-0.39 : -0.39'),
 'wood44_axis': sub('(k_2 == 44.0) ? q_18.yx : q_18', 'q_18'), 'wood44_pitch': sub('0.208', '0.169'), 'wood43_rounded': sub('k_2 == 43.0', 'metal::rint(k_2) == 43.0'), 'metal45_rounded': sub('k_2 == 45.0', 'metal::rint(k_2) == 45.0'),
 'louver_rounded': sub('k_2 == 42.0', 'metal::rint(k_2) == 42.0'), 'louver_freq': sub('29.4', '29.5'), 'read_e275': sub('metal::float2(0.23)', 'metal::float2(0.73)'), 'read_e290_scale': sub('q_18 * 11.0', 'q_18 * 11.5'), 'read_e287': sub('1.31', '1.32'),
 # paths outside the single fixed point
 'floor_projection': sub('(metal::abs(n_13.y) > 0.71) ? p_43.xz :', '(metal::abs(n_13.y) > 9.0) ? p_43.xz :'), 'x_facing': sub('(metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x', 'p_43.x'),
 'metal_flat_roof': sub('(metal::abs(n_13.y) > 0.999)', '(metal::abs(n_13.y) > 9.0)'), 'fade_brick_far': sub('smoothstep(0.23, 0.98', 'smoothstep(0.23, 0.70'), 'fade_wood_far': sub('smoothstep(0.17, 0.87', 'smoothstep(0.17, 0.60'),
 'fade_metal_far': sub('smoothstep(0.04, 0.275', 'smoothstep(0.04, 0.2'), 'fade_louver_far': sub('smoothstep(0.04, 0.21', 'smoothstep(0.04, 0.15')}
code = SHIM+base+build(src['clear_dusk'], 'dusk')[0]+''.join(build(src['daylight'], 'm_'+k, wall=v, gate=gate)[0] for k, v in muts.items())
gm = {'gate_64_exact': (gate[0].replace('material_1 == 64.0', 's_22.paint.w == 64.0'), gate[1]), 'gate_lo_rounded': (gate[0].replace('s_22.paint.w >= 38.0', 'material_1 >= 38.0'), gate[1]), 'gate_hi_rounded': (gate[0].replace('s_22.paint.w <= 45.0', 'material_1 <= 45.0'), gate[1]),
      'arg_rounded': (gate[0], gate[1].replace(': s_22.paint.w', ': material_1')), 'arg_64_unmapped': (gate[0], 's_22.paint.w')}
code += ''.join(build(src['daylight'], 'g_'+k, wall=W, gate=v)[0] for k, v in gm.items())
names = ['day', 'dusk']+['m_'+k for k in muts]+['g_'+k for k in gm]
code += r'''namespace metal { std::vector<float> tex; int reads; std::vector<float2> at; }
using metal::float3; typedef int(*Fn)(float,float3,float3,float3,float,float3&); static uint32_t B(float f){uint32_t u;memcpy(&u,&f,4);return u;}
int main(){ for(uint32_t y=0;y<256;y++)for(uint32_t x=0;x<256;x++){ uint32_t z=(x*0x9E3779B1u)^(y*0x85EBCA77u)^0xA3231F07u; z=(z^(z>>16))*0x7FEB352Du; z=(z^(z>>15))*0x846CA68Bu; z^=z>>16; metal::tex.push_back((z&0xFFFFFF)/16777216.f);} 
Fn f[]={'''+','.join(n+'::run' for n in names)+r'''}; const char*nm[]={'''+','.join(f'"{n}"' for n in names)+r'''};
struct Set{const char*n;float3 p,nn;float fp;}; Set sets[]={{"A3",{137.80f,18.366f,-84.19f},{0,0,1},.04f},{"x_face",{137.80f,18.366f,-84.19f},{1,0,0},.04f},{"flat",{137.80f,18.366f,-84.19f},{0,1,0},.04f},{"far",{137.80f,18.366f,-84.19f},{0,0,1},.12f},{"farther",{137.80f,18.366f,-84.19f},{0,0,1},.5f}};
float ids[]={38,39,40,41,42,43,44,45,64}; for(auto&s:sets)for(size_t k=0;k<sizeof f/sizeof*f;k++)for(float id:ids)for(int o=-1;o<2;o++){ uint32_t u=B(id)+o; float w; memcpy(&w,&u,4); float3 c; metal::reads=0; metal::at.clear(); int in=f[k](w,{.62f,.54f,.46f},s.p,s.nn,s.fp,c); printf("%s %s %g %d %08x %d %d %08x,%08x,%08x",s.n,nm[k],id,o,u,in,metal::reads,B(c.x),B(c.y),B(c.z)); for(auto&a:metal::at)printf(" %08x:%08x",B(a.x),B(a.y)); puts(""); } }'''
(T/'wall.cpp').write_text(code)
subprocess.run(['clang++', '-std=c++17', '-O1', '-ffp-contract=off', '-fno-fast-math', '-w', str(T/'wall.cpp'), '-o', str(T/'wall')], check=True)
rows = [l.split(' ', 8) for l in subprocess.run([str(T/'wall')], capture_output=True, text=True, check=True).stdout.splitlines()]
res = {}
for r in rows: res.setdefault((r[0], r[1]), {})[int(r[2]), int(r[3])] = (r[4], int(r[5]), int(r[6]), r[7], r[8] if len(r) > 8 else '')
a3 = {(int(r['nominal']), int(r['ulp_offset'])): r for r in csv.DictReader(open(E/'frozen/A3/wall27_counterexamples.csv'))}
cmpd = []
ulp = lambda a, b: max(abs(int(x, 16)-int(y, 16)) for x, y in zip(a.split(','), b.split(',')))
for k, v in res['A3', 'day'].items():
    r = a3[k]; uv = [f'{struct.unpack("<I", struct.pack("<f", x))[0]:08x}:{struct.unpack("<I", struct.pack("<f", y))[0]:08x}' for x, y in json.loads(r['sample_uvs_json'])]
    cmpd.append(dict(id=k[0], ulp=k[1], bits=v[0], bits_ok=v[0] == r['raw_w_hex'], wall=v[1], wall_ok=bool(v[1]) == (r['enters_wall_f1_forward'] == 'True'), reads=v[2], reads_ok=v[2] == int(r['sample_count']), rgb=v[3], a3_rgb=r['result_hex'], rgb_ulp=ulp(v[3], r['result_hex']), uv_ok=v[4].split() == uv, a3_branch=r['subbranch']))
sets = ['A3', 'x_face', 'flat', 'far', 'farther']
kill = {n: {s: sum(res[s, n][k][1:] != res[s, 'day'][k][1:] for k in res[s, 'day']) for s in sets} for n in names[1:]}
out = dict(rows=len(cmpd), all_logic_ok=all(c['bits_ok'] and c['wall_ok'] and c['reads_ok'] and c['uv_ok'] for c in cmpd), rgb_exact=sum(c['rgb_ulp'] == 0 for c in cmpd), rgb_max_ulp=max(c['rgb_ulp'] for c in cmpd), distinct_results=len({c['rgb'] for c in cmpd}), detected_rows=kill, blind=[n for n, v in kill.items() if n != 'dusk' and v['A3'] == 0])
with open(E/'wall27.csv', 'w', newline='') as f: w = csv.DictWriter(f, cmpd[0].keys(), lineterminator='\n'); w.writeheader(); w.writerows(cmpd)
(E/'wall.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out)); [print(c) for c in cmpd if not (c['uv_ok'] and c['rgb_ulp'] == 0 and c['wall_ok'] and c['reads_ok'])]
