// CPU stand-ins for the MSL library, from 231 A2 shim.h. Shader arithmetic comes from the real source, not from here.
// r2 adds: work counters, ordered ray hash, terrain-like or fixed heights, live period switches, forward dispatch inputs.
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <type_traits>
#define constant const
#define device
#define VEC(T,B) typedef B T##2 __attribute__((ext_vector_type(2)));typedef B T##3 __attribute__((ext_vector_type(3)));typedef B T##4 __attribute__((ext_vector_type(4)));
typedef unsigned uint;
struct Tally{long shadow_ray,reflect_ray,sample,compare,read,sky,skyfrom,albedo,powers;unsigned trace;};extern Tally tally;
extern unsigned g_bits;extern bool g_nosun,g_night;extern float g_fix;
extern float g_salt;
inline float hashf(const float*v,int n,uint s){uint h=2166136261u^s;for(int i=0;i<n;i++){uint b;memcpy(&b,v+i,4);h=(h^b)*16777619u;h^=h>>13;}h*=0x5bd1e995u;h^=h>>15;return (h>>8)/16777216.f;}
namespace metal{ VEC(float,float) VEC(int,int) VEC(uint,uint) VEC(bool,int)
typedef ::uint uint; typedef float3 packed_float3;
template<class V>struct tr;
#define TR(T,B,N) template<>struct tr<T##N>{typedef B S;enum{n=N};typedef int##N M;};
TR(float,float,2)TR(float,float,3)TR(float,float,4)TR(int,int,2)TR(int,int,3)TR(int,int,4)TR(uint,uint,2)TR(uint,uint,3)TR(uint,uint,4)
template<class V>using S=typename tr<V>::S;
#define F1V(NAME,EX) inline float NAME(float a){return EX;} template<class V,int N=tr<V>::n>V NAME(V v){V r;for(int i=0;i<N;i++){float a=v[i];r[i]=EX;}return r;}
F1V(floor,floorf(a))F1V(sin,sinf(a))F1V(cos,cosf(a))F1V(exp,expf(a))F1V(sqrt,sqrtf(a))F1V(rsqrt,1.f/sqrtf(a))F1V(rint,rintf(a))F1V(ceil,ceilf(a))F1V(log,logf(a))F1V(exp2,exp2f(a))F1V(sign,(a>0)-(a<0))F1V(acos,acosf(a))F1V(asin,asinf(a))F1V(tan,tanf(a))F1V(atan,atanf(a))F1V(trunc,truncf(a))F1V(round,roundf(a))F1V(log2,log2f(a))F1V(fract,fminf(a-floorf(a),0x1.fffffep-1f))
inline float abs(float a){return fabsf(a);}inline int abs(int a){return a<0?-a:a;}
template<class V,int N=tr<V>::n>V abs(V v){for(int i=0;i<N;i++)v[i]=v[i]<0?-v[i]:v[i];return v;}
inline float atan2(float a,float b){return atan2f(a,b);}inline float fmod(float a,float b){return fmodf(a,b);}
inline float pow(float a,float b){tally.powers++;return powf(a,b);}template<class V,int N=tr<V>::n>V pow(V a,V b){for(int i=0;i<N;i++)a[i]=powf(a[i],b[i]);return a;}
#define M2(NAME,OP) inline float NAME(float a,float b){return f##NAME##f(a,b);}inline int NAME(int a,int b){return a OP b?a:b;}inline uint NAME(uint a,uint b){return a OP b?a:b;}template<class V,int N=tr<V>::n>V NAME(V a,V b){for(int i=0;i<N;i++)a[i]=NAME(a[i],b[i]);return a;}
M2(min,<)M2(max,>)
template<class T>T clamp(T x,T a,T b){return min(max(x,a),b);}
inline float mix(float a,float b,float t){return a+(b-a)*t;}
template<class V,int N=tr<V>::n>V mix(V a,V b,float t){return a+(b-a)*t;}
template<class V,int N=tr<V>::n>V mix(V a,V b,V t){return a+(b-a)*t;}
inline float smoothstep(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3.f-2.f*t);}
template<class V,int N=tr<V>::n>V smoothstep(V a,V b,V x){for(int i=0;i<N;i++)x[i]=smoothstep(a[i],b[i],x[i]);return x;}
inline float step(float a,float x){return x<a?0.f:1.f;}
template<class V,int N=tr<V>::n>float dot(V a,V b){float r=0;for(int i=0;i<N;i++)r+=a[i]*b[i];return r;}
template<class V,int N=tr<V>::n>float length(V a){return sqrtf(dot(a,a));}
template<class V,int N=tr<V>::n>float distance(V a,V b){return length(V(a-b));}
template<class V,int N=tr<V>::n>V normalize(V a){return a*(1.f/sqrtf(dot(a,a)));}
inline float3 cross(float3 a,float3 b){return a.yzx*b.zxy-a.zxy*b.yzx;}
inline float3 reflect(float3 i,float3 n){return i-2.f*dot(n,i)*n;}
template<class M,int N=tr<M>::n>bool all(M m){for(int i=0;i<N;i++)if(!m[i])return false;return true;}
template<class M,int N=tr<M>::n>bool any(M m){for(int i=0;i<N;i++)if(m[i])return true;return false;}
template<class V,int N=tr<V>::n>V select(V a,V b,typename tr<V>::M m){for(int i=0;i<N;i++)if(m[i])a[i]=b[i];return a;}
inline float select(float a,float b,bool m){return m?b:a;}
#define MK(T,B) inline T##2 mk_##T##2(B a){T##2 r={a,a};return r;}inline T##3 mk_##T##3(B a){T##3 r={a,a,a};return r;}inline T##4 mk_##T##4(B a){T##4 r={a,a,a,a};return r;}\
inline T##2 mk_##T##2(B a,B b){T##2 r={a,b};return r;}inline T##3 mk_##T##3(B a,B b,B c){T##3 r={a,b,c};return r;}inline T##4 mk_##T##4(B a,B b,B c,B d){T##4 r={a,b,c,d};return r;}\
inline T##3 mk_##T##3(T##2 a,B c){T##3 r={a.x,a.y,c};return r;}inline T##3 mk_##T##3(B a,T##2 c){T##3 r={a,c.x,c.y};return r;}\
inline T##4 mk_##T##4(T##3 a,B c){T##4 r={a.x,a.y,a.z,c};return r;}inline T##4 mk_##T##4(T##2 a,T##2 c){T##4 r={a.x,a.y,c.x,c.y};return r;}inline T##4 mk_##T##4(B a,T##2 c,B d){T##4 r={a,c.x,c.y,d};return r;}inline T##4 mk_##T##4(B a,T##3 c){T##4 r={a,c.x,c.y,c.z};return r;}inline T##4 mk_##T##4(T##2 a,B c,B d){T##4 r={a.x,a.y,c,d};return r;}
MK(float,float)MK(int,int)MK(uint,uint)
#define CV(T,N) template<class V,int K=tr<V>::n,class=std::enable_if_t<K==N>>T##N mk_##T##N(V v){return __builtin_convertvector(v,T##N);}
CV(float,2)CV(float,3)CV(float,4)CV(int,2)CV(int,3)CV(int,4)CV(uint,2)CV(uint,3)CV(uint,4)
template<class V,int N>struct Mat{V c[N];Mat(){}template<class...A>Mat(A...a):c{a...}{}V&operator[](int i){return c[i];}const V&operator[](int i)const{return c[i];}};
template<class V,int N>V operator*(const Mat<V,N>&m,V v){V r=m.c[0]*v[0];for(int i=1;i<N;i++)r+=m.c[i]*v[i];return r;}
template<class V,int N>V operator*(V v,const Mat<V,N>&m){V r;for(int i=0;i<N;i++)r[i]=dot(m.c[i],v);return r;}
template<class V,int N>Mat<V,N> transpose(const Mat<V,N>&m){Mat<V,N>r;for(int i=0;i<N;i++)for(int j=0;j<N;j++)r.c[i][j]=m.c[j][i];return r;}
typedef Mat<float2,2>float2x2;typedef Mat<float3,3>float3x3;typedef Mat<float4,4>float4x4;
extern float3 ddx,ddy;inline float3 dfdx(float3){return ddx;}inline float3 dfdy(float3){return ddy;}inline float3 fwidth(float3){return abs(ddx)+abs(ddy);}
inline float dfdx(float){return ddx.x;}inline float dfdy(float){return ddy.x;}inline float fwidth(float){return fabsf(ddx.x);}inline float2 fwidth(float2){return abs(ddx.xz);}
inline void discard_fragment(){}
struct sampler{};struct level{float v;level(float a):v(a){}};enum class access{sample,read,write};
template<class T,access A=access::sample>struct texture2d{uint id=0;uint get_width(uint=0)const{return 256;}uint get_height(uint=0)const{return 256;}
 float4 at(float2 p)const{float v[3]={p.x,p.y,g_salt};float4 r;for(int i=0;i<4;i++)r[i]=hashf(v,3,id*16+i);if(id==2){if(g_fix<1e8f){for(int i=0;i<4;i++)r[i]=g_fix;return r;}float w[3]={floorf(p.x/8),floorf(p.y/8),g_salt};float k=hashf(w,3,9);return k<.2f?r*8.f-9.f:k<.75f?r*85.f+.3f:r*(k<.9f?600.f:2400.f);}return r;}
 float4 sample(sampler,float2 p,level=level(0))const{tally.sample++;return at(p);}
 float4 read(uint2 p,uint=0)const{tally.read++;return at(mk_float2(p));}};
template<class T,access A=access::sample>struct depth2d{uint id=0;uint get_width(uint=0)const{return 2048;}uint get_height(uint=0)const{return 2048;}
 float sample_compare(sampler,float2 p,float z,level=level(0))const{tally.compare++;float v[4]={p.x,p.y,z,g_salt};return hashf(v,4,id);}};
}
template<class T,class U>T as_type(U u){T t;memcpy(&t,&u,sizeof t);return t;}

struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics_x,flap,canopy;
 unsigned bits;bool nosun,night,flag;int mode;float fix,hd,hfp,hdist;metal::float3 ho,hr,hf;metal::float4 hc;};
struct Out{metal::float4 c;Tally t;long l[6];};
extern long leafc[6];extern bool g_miss,g_helper;
namespace metal{inline bool simd_is_helper_thread(){return g_helper;}}
