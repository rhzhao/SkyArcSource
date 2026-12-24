"""render025 · RB · CPU 离线自测（不调用 Metal、GPU 或设备）。

python3 -B selftest.py [N]
1) 对 baseline 中含硬件求交的五份 MSL（及 apple.metal）执行 patch.apply：哈希、重复注入拒绝、
   两函数之外逐字不变、调用点计数；输出写 D/jobs/RB/out。
2) 抽出基线与补丁后的 packet/swell 原文，经最小文本垫片（metal:: → clang ext_vector，字面量加 f）
   编成 CPU C++（xcrun clang++ -O2 -ffp-contract=off），随机输入对比：
   A=基线 FP32（分开乘加），R=Rust-GPU FP32（显式 fma），F=基线 FP64 参照。
   CPU 的 sin/cos 为 libm，非 Metal 实现；只验证文本等价与收缩量级，不代表 GPU 结果。
"""
from pathlib import Path
import hashlib
import importlib.util
import os
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/Materials211')
J = D / 'jobs/RB'
OUT, TEST = J / 'out', J / 'test'
RT = ['hardware', 'clear_dusk', 'daylight', 'night', 'nocturnal']
EXTRA = ['apple']
N = int(sys.argv[1]) if len(sys.argv) > 1 else 2_000_000

spec = importlib.util.spec_from_file_location('rbpatch', HERE / 'patch.py')
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)
sha = lambda b: hashlib.sha256(b).hexdigest()


def fns(src):
    return patch.PACKET_RE.search(src).group(0), patch.SWELL_RE.search(src).group(0)


def to_cpp(text, ns, dbl):
    text = re.sub(r'metal::float([234])\(', r'metal::mk\1(', text)
    if not dbl:
        text = re.sub(r'(?<![\w.])(\d+\.\d+)(?![\w.])', r'\1f', text)
    text = text.replace('metal::float', 'V').replace('metal::', 'M::')
    text = re.sub(r'\bfloat\b', 'S', text)
    return f'namespace {ns} {{\n{text}\n}}\n'


SHIM = r'''
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
template<class T> struct VT;
#define DEFNS(NS, T) namespace NS { typedef T S; \
  typedef T V2 __attribute__((ext_vector_type(2))); typedef T V3 __attribute__((ext_vector_type(3))); \
  typedef T V4 __attribute__((ext_vector_type(4))); \
  namespace M { inline V2 mk2(S a,S b){V2 r={a,b};return r;} inline V3 mk3(S a,S b,S c){V3 r={a,b,c};return r;} \
   inline V4 mk4(S a){V4 r={a,a,a,a};return r;} inline V4 mk4(S a,S b,S c,S d){V4 r={a,b,c,d};return r;} \
   inline S sin(S x){return std::sin(x);} inline S cos(S x){return std::cos(x);} inline S sqrt(S x){return std::sqrt(x);} \
   inline V4 sin(V4 x){return mk4(std::sin(x.x),std::sin(x.y),std::sin(x.z),std::sin(x.w));} \
   inline V4 cos(V4 x){return mk4(std::cos(x.x),std::cos(x.y),std::cos(x.z),std::cos(x.w));} \
   inline V4 sqrt(V4 x){return mk4(std::sqrt(x.x),std::sqrt(x.y),std::sqrt(x.z),std::sqrt(x.w));} \
   inline S dot(V2 a,V2 b){return a.x*b.x+a.y*b.y;} inline S dot(V4 a,V4 b){return a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w;} \
   inline S fma(S a,S b,S c){return std::fma(a,b,c);} } }
'''


def harness(a_txt, r_txt):
    parts = [SHIM, 'DEFNS(fA, float)\nDEFNS(fR, float)\nDEFNS(dF, double)\n']
    parts += [to_cpp('\n\n'.join(a_txt), 'fA', False), to_cpp('\n\n'.join(r_txt), 'fR', False),
              to_cpp('\n\n'.join(a_txt), 'dF', True)]
    parts.append(r'''
static uint64_t st = 0x5eed211ULL;
static double rnd(){ st = st*6364136223846793005ULL + 1442695040888963407ULL; return (st>>11)*(1.0/9007199254740992.0); }
struct Acc { double ar=0, rr=0, af=0, rf=0, n=0, ar2=0, rf2=0; long ne=0; };
static void add(Acc&c, double a, double r, double f){ double d=std::fabs(a-r); c.ar=fmax(c.ar,d); c.ar2+=d*d;
  c.af=fmax(c.af,std::fabs(a-f)); c.rf=fmax(c.rf,std::fabs(r-f)); c.rf2+=(r-f)*(r-f); c.rr+=(a-f)*(a-f); c.n++; if(a!=r) c.ne++; }
static void pr(const char*k, const Acc&c){ printf("%-10s max|A-R|=%.3e rms|A-R|=%.3e  max|A-F|=%.3e rms=%.3e  max|R-F|=%.3e rms=%.3e  bitdiff=%.4f\n",
  k,c.ar,sqrt(c.ar2/c.n),c.af,sqrt(c.rr/c.n),c.rf,sqrt(c.rf2/c.n),(double)c.ne/c.n); }
int main(int argc,char**argv){ long N=atol(argv[1]); double R=atof(argv[2]), T=atof(argv[3]);
  const char* nm[3]={"h","dh/dx","dh/dz"}; Acc sw[3], pk[3];
  float rip[4][4]={{0.106f,0.069f,0.043f,0.026f},{0.198f,0.276f,0.236f,0.406f},{-0.144f,-0.118f,-0.279f,0.082f},{3.24f,1.36f,4.91f,0.77f}};
  for(long i=0;i<N;i++){ float x=(float)((rnd()*2-1)*R), z=(float)((rnd()*2-1)*R), t=(float)(rnd()*T);
    fA::V3 a=fA::swell(fA::M::mk2(x,z),t); fR::V3 r=fR::swell(fR::M::mk2(x,z),t); dF::V3 f=dF::swell(dF::M::mk2(x,z),t);
    for(int k=0;k<3;k++) add(sw[k],a[k],r[k],f[k]);
    // 波纹段 _e263 调用点常量直接打 packet
    fA::V4 A0=fA::M::mk4(rip[0][0],rip[0][1],rip[0][2],rip[0][3]),A1=fA::M::mk4(rip[1][0],rip[1][1],rip[1][2],rip[1][3]),A2=fA::M::mk4(rip[2][0],rip[2][1],rip[2][2],rip[2][3]),A3=fA::M::mk4(rip[3][0],rip[3][1],rip[3][2],rip[3][3]);
    fR::V4 B0=A0,B1=A1,B2=A2,B3=A3;
    dF::V4 C0=dF::M::mk4(rip[0][0],rip[0][1],rip[0][2],rip[0][3]),C1=dF::M::mk4(rip[1][0],rip[1][1],rip[1][2],rip[1][3]),C2=dF::M::mk4(rip[2][0],rip[2][1],rip[2][2],rip[2][3]),C3=dF::M::mk4(rip[3][0],rip[3][1],rip[3][2],rip[3][3]);
    fA::V3 pa=fA::packet(fA::M::mk2(x,z),t,A0,A1,A2,A3); fR::V3 pr_=fR::packet(fR::M::mk2(x,z),t,B0,B1,B2,B3); dF::V3 pf=dF::packet(dF::M::mk2(x,z),t,C0,C1,C2,C3);
    for(int k=0;k<3;k++) add(pk[k],pa[k],pr_[k],pf[k]); }
  printf("N=%ld |xz|<=%.0f m t<=%.0f s\n",N,R,T);
  for(int k=0;k<3;k++){ char b[32]; snprintf(b,32,"swell.%s",nm[k]); pr(b,sw[k]); }
  for(int k=0;k<3;k++){ char b[32]; snprintf(b,32,"packet.%s",nm[k]); pr(b,pk[k]); }
}
''')
    return ''.join(parts)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    TEST.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(J / 'tmp'))
    log = []
    texts = {}
    for name in RT + EXTRA:
        src = (D / 'baseline' / f'{name}.metal').read_text()
        out = patch.apply(src)
        (OUT / f'{name}.metal').write_text(out)
        try:
            patch.apply(out)
            raise SystemExit('重复注入未被拒绝')
        except ValueError:
            pass
        log.append(f'{name:11s} base {sha(src.encode())} out {sha(out.encode())}')
        texts[name] = (fns(src), fns(out))
    ref = texts['hardware']
    for name in RT:
        assert texts[name][1] == ref[1], f'{name} 补丁后函数与 hardware 不一致'
    print('\n'.join(log))
    print('五份 RT 库补丁后 packet/swell 文本一致；重复注入均拒绝')
    cpp = TEST / 'q_cpu.cpp'
    cpp.write_text(harness(ref[0], ref[1]))
    exe = TEST / 'q_cpu'
    subprocess.run(['xcrun', 'clang++', '-std=c++17', '-O2', '-ffp-contract=off', str(cpp), '-o', str(exe)],
                   check=True, env=env)
    for R, T in [(2000, 600), (30000, 7200)]:
        print(subprocess.run([str(exe), str(N), str(R), str(T)], check=True, capture_output=True,
                             text=True, env=env).stdout, end='')


if __name__ == '__main__':
    main()
