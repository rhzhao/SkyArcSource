"""render025 RA · 离线自测（仅 CPU，不编译 Metal、不碰 GPU）。

python3 -B selftest.py OUTDIR
  1. 对 baseline 的 A1 MSL（hardware、daylight、clear_dusk、nocturnal、night，另加 apple）逐份 apply：
     确定性（两次同结果）、拒重复注入、补丁外文本逐字不变、调用点/noise 次数不变，记录前后 sha256。
  2. CPU 数值对照：把原 Naga MSL 的 kovik_pane 与 kovik_rooms 尾段、补丁后的 Rust-GPU 辅助函数
     机械转成 C++（clang ext_vector + 极小 shim，同一份 mix/smoothstep 定义），宿主 clang++ 编译，
     在 k 枚举与随机输入上逐位比较。分别以 -ffp-contract=off 与 =fast 编译。
     这只验证公式与组合是否一致，不代表 Metal 编译器的实际收缩、fast-math 与 GPU 结果。
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = Path('/Volumes/SkyArcStorage/Diagnostics/Materials211/baseline')
FILES = ['hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night', 'apple']

spec = importlib.util.spec_from_file_location('ra_patch', HERE / 'patch.py')
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()


def library_checks(out: Path):
    rows = []
    for f in FILES:
        src = (BASE / f'{f}.metal').read_text()
        a, b = P.apply(src), P.apply(src)
        assert a == b, f'{f}: 非确定'
        try:
            P.apply(a)
            raise AssertionError(f'{f}: 未拒绝重复注入')
        except ValueError as e:
            assert '重复注入' in str(e)
        mp, mr = P.PANE_RE.search(src), P.ROOMS_RE.search(src)
        np_, nr = P.PANE_RE.search(a), P.ROOMS_RE.search(a)
        h0 = a.index('// render025 RA Rust-GPU P')
        assert a[:h0] == src[:mp.start()], f'{f}: kovik_pane 之前文本被改'
        assert a[np_.end():nr.start()] == src[mp.end():mr.start()], f'{f}: 两函数之间文本被改'
        assert a[nr.end():] == src[mr.end():], f'{f}: kovik_rooms 之后文本被改'
        old_head = mr.group(0).split('    float level', 1)[0]
        assert nr.group(0).startswith(old_head), f'{f}: kovik_rooms 前段（noise/导数）被改'
        (out / f'{f}.metal').write_text(a)
        rows.append({'file': f, 'base_sha256': sha(src), 'out_sha256': sha(a),
                     'lines': [src.count('\n'), a.count('\n')]})
    return rows


SHIM = r'''
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <random>
typedef float float2 __attribute__((ext_vector_type(2)));
typedef float float3 __attribute__((ext_vector_type(3)));
typedef float float4 __attribute__((ext_vector_type(4)));
typedef int bool2 __attribute__((ext_vector_type(2)));
static float2 mk2(float a){return float2{a,a};} static float2 mk2(float a,float b){return float2{a,b};}
static float3 mk3(float a){return float3{a,a,a};} static float3 mk3(float a,float b,float c){return float3{a,b,c};}
static float4 mk4(float2 a,float2 b){return float4{a.x,a.y,b.x,b.y};}
static bool2 mkb2(bool b){return bool2{b?-1:0,b?-1:0};}
static float2 select(float2 a,float2 b,bool2 c){return float2{c.x?b.x:a.x,c.y?b.y:a.y};}
static float mix(float a,float b,float t){return a+(b-a)*t;}
static float3 mix(float3 a,float3 b,float3 t){return a+(b-a)*t;}
static float3 mix(float3 a,float3 b,float t){return a+(b-a)*t;}
static float smoothstep(float e0,float e1,float x){float t=fminf(fmaxf((x-e0)/(e1-e0),0.0f),1.0f);return t*t*(3.0f-2.0f*t);}
'''

MAIN = r'''
static bool same(float a,float b){ if(std::isnan(a)&&std::isnan(b)) return true; uint32_t x,y; memcpy(&x,&a,4); memcpy(&y,&b,4); return x==y; }
static long ulp(float a,float b){ int32_t x,y; memcpy(&x,&a,4); memcpy(&y,&b,4); if(x<0)x=INT32_MIN-x; if(y<0)y=INT32_MIN-y; long d=(long)x-(long)y; return d<0?-d:d; }
int main(){
  const float ks[]={0.f,-0.f,40.f,53.f,54.f,nextafterf(54.f,55.f),55.f,56.f,57.f,nextafterf(57.f,0.f),58.f,59.f,60.f,61.f,NAN,INFINITY,-INFINITY};
  long pane_n=0,pane_bad=0;
  for(float k:ks){ float4 a=orig_pane(k), b=skyarc_rgpu_kovik_pane(k); for(int i=0;i<4;i++){pane_n++; if(!same(a[i],b[i])) pane_bad++;} }
  std::mt19937 rng(20261219u); std::uniform_real_distribution<float> U(-0.05f,1.05f), V(0.f,1.f);
  long n=0,bad=0,maxu=0; double maxabs=0;
  for(float k:ks) for(int it=0; it<200000; it++){
    float s=U(rng), bl=U(rng), bz = it%10==0 ? (float)(it/10%3)*0.5f : V(rng);
    float2 cv{V(rng),V(rng)}; if(it%7==0) cv=float2{1.f,1.f};
    float4 pn=orig_pane(k); float mean=(4.0f*pn.z)*pn.w;
    float3 a=orig_tail(k,s,bl,cv,mean,bz), b=skyarc_rgpu_kovik_rooms_tail(k,s,bl,cv,mean,bz);
    for(int i=0;i<3;i++){ n++; if(!same(a[i],b[i])){ bad++; long u=ulp(a[i],b[i]); if(u>maxu)maxu=u; double d=fabs((double)a[i]-b[i]); if(d>maxabs)maxabs=d; } }
  }
  printf("{\"pane_values\":%ld,\"pane_mismatch\":%ld,\"tail_values\":%ld,\"tail_mismatch\":%ld,\"tail_max_ulp\":%ld,\"tail_max_abs\":%.3e}\n",pane_n,pane_bad,n,bad,maxu,maxabs);
  return 0;
}
'''

FLOAT_LIT = re.compile(r'(?<![\w.])(\d+\.\d+)(?![\w.])')


def to_cpp(msl: str) -> str:
    s = msl
    for t, m in (('float2', 'mk2'), ('float3', 'mk3'), ('float4', 'mk4'), ('bool2', 'mkb2')):
        s = s.replace(f'metal::{t}(', f'{m}(')
    s = s.replace('metal::', '')
    return FLOAT_LIT.sub(r'\1f', s)


def numeric_checks(work: Path):
    src = (BASE / 'hardware.metal').read_text()
    pat = P.apply(src)
    pane = P.PANE_RE.search(src).group(0).replace('kovik_pane(', 'orig_pane(', 1)
    rooms = P.ROOMS_RE.search(src).group(0)
    k = re.match(r'metal::float3 kovik_rooms\(\n    float (\w+),', rooms).group(1)
    call = re.search(r'return skyarc_rgpu_kovik_rooms_tail\(([^)]*)\);', P.ROOMS_RE.search(pat).group(0)).group(1)
    names = [x.strip() for x in call.split(',')]
    assert names[0] == k
    tail_body = rooms[rooms.index('    float level'):]
    orig_tail = ('metal::float3 orig_tail(float {}, float {}, float {}, metal::float2 {}, float {}, float {}) {{\n'
                 .format(*names) + tail_body)
    helpers = pat[pat.index('// render025 RA Rust-GPU P'):P.PANE_RE.search(pat).start()]
    code = SHIM + to_cpp('static ' + pane) + '\n' + to_cpp('static ' + orig_tail) + '\n' + to_cpp(helpers) + MAIN
    cpp = work / 'equiv.cpp'
    cpp.write_text(code)
    res = {}
    for mode in ('off', 'fast'):
        exe = work / f'equiv-{mode}'
        subprocess.run(['xcrun', 'clang++', '-std=c++17', '-O2', f'-ffp-contract={mode}', '-Wno-unused-function',
                        str(cpp), '-o', str(exe)], check=True)
        res[f'fp_contract_{mode}'] = json.loads(subprocess.run([str(exe)], check=True, capture_output=True,
                                                               text=True).stdout)
    # 对照：把原式 level 行同样写成 fma 后应逐位相同，用于确认差异只来自 Rust-GPU 的 Fma 收缩。
    fused = code.replace('(0.71f * {}) + (0.29f * {})'.format(names[1], names[2]),
                         'fma(0.71f, {}, 0.29f * {})'.format(names[1], names[2]), 1)
    assert fused != code
    (work / 'equiv_fused.cpp').write_text(fused)
    exe = work / 'equiv-fused'
    subprocess.run(['xcrun', 'clang++', '-std=c++17', '-O2', '-ffp-contract=off', '-Wno-unused-function',
                    str(work / 'equiv_fused.cpp'), '-o', str(exe)], check=True)
    res['orig_with_fma_fp_contract_off'] = json.loads(subprocess.run([str(exe)], check=True, capture_output=True,
                                                                     text=True).stdout)
    return res


if __name__ == '__main__':
    out = Path(sys.argv[1]).resolve()
    (out / 'patched').mkdir(parents=True, exist_ok=True)
    (out / 'cpu').mkdir(exist_ok=True)
    report = {'patch_sha256': hashlib.sha256((HERE / 'patch.py').read_bytes()).hexdigest(),
              'libraries': library_checks(out / 'patched'),
              'cpu_equivalence': numeric_checks(out / 'cpu')}
    (out / 'selftest.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps(report, indent=1, ensure_ascii=False))
