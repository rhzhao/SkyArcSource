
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
DEFNS(fA, float)
DEFNS(fR, float)
DEFNS(dF, double)
namespace fA {
V3 packet(
    V2 p_1,
    S t_1,
    V4 amplitude,
    V4 kx,
    V4 kz,
    V4 phase
) {
    V4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (M::sqrt(9.81f * M::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    V4 s_23 = M::sin(theta);
    V4 d_5 = (amplitude * M::cos(theta)) * (M::mk4(1.0f) + (0.44f * s_23));
    return M::mk3(M::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - M::mk4(0.5f)))), M::dot(d_5, kx), M::dot(d_5, kz));
}

V3 swell(
    V2 xz,
    S t_2
) {
    S u_3 = M::dot(xz, M::mk2(0.009f, -0.018f)) + (0.114f * t_2);
    S v_21 = M::dot(xz, M::mk2(0.029f, 0.013f)) - (0.193f * t_2);
    V2 p_67 = xz + M::mk2((7.2f * M::sin(u_3)) + (2.3f * M::cos(v_21)), (4.8f * M::sin(v_21)) - (5.3f * M::cos(u_3)));
    V3 _e52 = packet(p_67, t_2, M::mk4(0.382f, 0.222f, 0.153f, 0.091f), M::mk4(0.07f, 0.098f, 0.137f, 0.178f), M::mk4(0.032f, 0.027f, -0.024f, 0.115f), M::mk4(0.0f, 1.36f, 3.41f, 5.235f));
    V3 _e73 = packet(p_67, t_2, M::mk4(0.041f, 0.037f, 0.026f, 0.018f), M::mk4(-0.066f, 0.24f, 0.169f, 0.045f), M::mk4(0.132f, 0.042f, -0.133f, 0.203f), M::mk4(4.68f, 1.1f, 2.65f, 3.92f));
    V3 h = _e52 + _e73;
    S a_9 = ((7.2f * h.y) * M::cos(u_3)) + ((5.3f * h.z) * M::sin(u_3));
    S b_2 = ((4.8f * h.z) * M::cos(v_21)) - ((2.3f * h.y) * M::sin(v_21));
    return M::mk3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
}
}
namespace fR {
V3 packet(
    V2 p_1,
    S t_1,
    V4 amplitude,
    V4 kx,
    V4 kz,
    V4 phase
) {
    V4 _286 = M::sqrt(M::sqrt(M::mk4(M::fma(kx.x, kx.x, kz.x * kz.x), M::fma(kx.y, kx.y, kz.y * kz.y), M::fma(kx.z, kx.z, kz.z * kz.z), M::fma(kx.w, kx.w, kz.w * kz.w))) * 9.81000041961669921875f);
    V4 _300 = M::mk4(M::fma(-_286.x, t_1, M::fma(kx.x, p_1.x, kz.x * p_1.y)), M::fma(-_286.y, t_1, M::fma(kx.y, p_1.x, kz.y * p_1.y)), M::fma(-_286.z, t_1, M::fma(kx.z, p_1.x, kz.z * p_1.y)), M::fma(-_286.w, t_1, M::fma(kx.w, p_1.x, kz.w * p_1.y))) + phase;
    V4 _301 = M::sin(_300);
    V4 _302 = M::cos(_300);
    S _315 = _301.x;
    S _317 = _301.y;
    S _319 = _301.z;
    S _321 = _301.w;
    V4 _331 = M::mk4((amplitude.x * _302.x) * M::fma(0.439999997615814208984375f, _315, 1.0f), (amplitude.y * _302.y) * M::fma(0.439999997615814208984375f, _317, 1.0f), (amplitude.z * _302.z) * M::fma(0.439999997615814208984375f, _319, 1.0f), (amplitude.w * _302.w) * M::fma(0.439999997615814208984375f, _321, 1.0f));
    return M::mk3(M::dot(amplitude, _301 + M::mk4(0.2199999988079071044921875f * M::fma(_315, _315, -0.5f), 0.2199999988079071044921875f * M::fma(_317, _317, -0.5f), 0.2199999988079071044921875f * M::fma(_319, _319, -0.5f), 0.2199999988079071044921875f * M::fma(_321, _321, -0.5f))), M::dot(_331, kx), M::dot(_331, kz));
}

V3 swell(
    V2 xz,
    S t_2
) {
    S _164 = M::fma(0.114000000059604644775390625f, t_2, M::dot(xz, M::mk2(0.0089999996125698089599609375f, -0.017999999225139617919921875f)));
    S _168 = M::fma(-0.19300000369548797607421875f, t_2, M::dot(xz, M::mk2(0.02899999916553497314453125f, 0.0130000002682209014892578125f)));
    S _169 = M::sin(_164);
    S _171 = M::cos(_168);
    S _174 = M::sin(_168);
    S _176 = M::cos(_164);
    V2 _180 = xz + M::mk2(M::fma(7.19999980926513671875f, _169, 2.2999999523162841796875f * _171), M::fma(4.80000019073486328125f, _174, _176 * (-5.30000019073486328125f)));
    V3 _185 = packet(_180, t_2, M::mk4(0.3819999992847442626953125f, 0.22200000286102294921875f, 0.15299999713897705078125f, 0.090999998152256011962890625f), M::mk4(0.070000000298023223876953125f, 0.097999997437000274658203125f, 0.1369999945163726806640625f, 0.1780000030994415283203125f), M::mk4(0.0320000015199184417724609375f, 0.02700000070035457611083984375f, -0.0240000002086162567138671875f, 0.115000002086162567138671875f), M::mk4(0.0f, 1.36000001430511474609375f, 3.4100000858306884765625f, 5.235000133514404296875f));
    V3 _190 = packet(_180, t_2, M::mk4(0.041000001132488250732421875f, 0.037000000476837158203125f, 0.026000000536441802978515625f, 0.017999999225139617919921875f), M::mk4(-0.06599999964237213134765625f, 0.23999999463558197021484375f, 0.1689999997615814208984375f, 0.04500000178813934326171875f), M::mk4(0.1319999992847442626953125f, 0.0419999994337558746337890625f, -0.13300000131130218505859375f, 0.20299999415874481201171875f), M::mk4(4.679999828338623046875f, 1.10000002384185791015625f, 2.650000095367431640625f, 3.9200000762939453125f));
    S _196 = _185.y + _190.y;
    S _199 = _185.z + _190.z;
    S _206 = M::fma(7.19999980926513671875f * _196, _176, (5.30000019073486328125f * _199) * _169);
    S _213 = M::fma(4.80000019073486328125f * _199, _171, -((2.2999999523162841796875f * _196) * _174));
    return M::mk3((_185.x + _190.x) * 2.24324321746826171875f, M::fma(0.02899999916553497314453125f, _213, M::fma(0.0089999996125698089599609375f, _206, _196)) * 2.24324321746826171875f, M::fma(0.0130000002682209014892578125f, _213, M::fma(-0.017999999225139617919921875f, _206, _199)) * 2.24324321746826171875f);
}
}
namespace dF {
V3 packet(
    V2 p_1,
    S t_1,
    V4 amplitude,
    V4 kx,
    V4 kz,
    V4 phase
) {
    V4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (M::sqrt(9.81 * M::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    V4 s_23 = M::sin(theta);
    V4 d_5 = (amplitude * M::cos(theta)) * (M::mk4(1.0) + (0.44 * s_23));
    return M::mk3(M::dot(amplitude, s_23 + (0.22 * ((s_23 * s_23) - M::mk4(0.5)))), M::dot(d_5, kx), M::dot(d_5, kz));
}

V3 swell(
    V2 xz,
    S t_2
) {
    S u_3 = M::dot(xz, M::mk2(0.009, -0.018)) + (0.114 * t_2);
    S v_21 = M::dot(xz, M::mk2(0.029, 0.013)) - (0.193 * t_2);
    V2 p_67 = xz + M::mk2((7.2 * M::sin(u_3)) + (2.3 * M::cos(v_21)), (4.8 * M::sin(v_21)) - (5.3 * M::cos(u_3)));
    V3 _e52 = packet(p_67, t_2, M::mk4(0.382, 0.222, 0.153, 0.091), M::mk4(0.07, 0.098, 0.137, 0.178), M::mk4(0.032, 0.027, -0.024, 0.115), M::mk4(0.0, 1.36, 3.41, 5.235));
    V3 _e73 = packet(p_67, t_2, M::mk4(0.041, 0.037, 0.026, 0.018), M::mk4(-0.066, 0.24, 0.169, 0.045), M::mk4(0.132, 0.042, -0.133, 0.203), M::mk4(4.68, 1.1, 2.65, 3.92));
    V3 h = _e52 + _e73;
    S a_9 = ((7.2 * h.y) * M::cos(u_3)) + ((5.3 * h.z) * M::sin(u_3));
    S b_2 = ((4.8 * h.z) * M::cos(v_21)) - ((2.3 * h.y) * M::sin(v_21));
    return M::mk3(h.x, (h.y + (0.009 * a_9)) + (0.029 * b_2), (h.z - (0.018 * a_9)) + (0.013 * b_2)) * 2.2432432;
}
}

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
