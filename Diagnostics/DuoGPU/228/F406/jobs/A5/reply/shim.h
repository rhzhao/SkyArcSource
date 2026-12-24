// CPU stand-in for the MSL subset used by the extracted water code. Not Metal: libm, no fast-math.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <algorithm>
typedef unsigned uint;
namespace metal {
typedef float float2 __attribute__((ext_vector_type(2))); typedef float float3 __attribute__((ext_vector_type(3))); typedef float float4 __attribute__((ext_vector_type(4)));
typedef int int2 __attribute__((ext_vector_type(2))); typedef int int4 __attribute__((ext_vector_type(4))); typedef unsigned uint2 __attribute__((ext_vector_type(2)));
inline float2 mk2(float a){return {a,a};} inline float2 mk2(float a,float b){return {a,b};} inline float2 mk2(float2 a){return a;}
inline float3 mk3(float a){return {a,a,a};} inline float3 mk3(float a,float b,float c){return {a,b,c};} inline float3 mk3(float a,float2 b){return {a,b.x,b.y};} inline float3 mk3(float2 a,float b){return {a.x,a.y,b};} inline float3 mk3(float3 a){return a;}
inline float4 mk4(float a){return {a,a,a,a};} inline float4 mk4(float a,float b,float c,float d){return {a,b,c,d};} inline float4 mk4(float3 a,float b){return {a.x,a.y,a.z,b};}
struct packed_float3{float x,y,z; float operator[](int i)const{return (&x)[i];} packed_float3(){x=y=z=0;} packed_float3(float3 v):x(v.x),y(v.y),z(v.z){} operator float3()const{return {x,y,z};}};
inline float3 operator*(packed_float3 a,float b){return float3(a)*b;} inline float3 operator*(packed_float3 a,float3 b){return float3(a)*b;}
struct float2x2{float2 c[2];float2x2(float2 a,float2 b){c[0]=a;c[1]=b;}}; inline float2 operator*(const float2x2&m,float2 v){return m.c[0]*v.x+m.c[1]*v.y;}
struct float4x4{float4 c[4];const float4&operator[](int i)const{return c[i];}float4&operator[](int i){return c[i];}};
#define F1(n,e) inline float n(float x){return e;} inline float2 n(float2 v){return {n(v.x),n(v.y)};} inline float3 n(float3 v){return {n(v.x),n(v.y),n(v.z)};} inline float4 n(float4 v){return {n(v.x),n(v.y),n(v.z),n(v.w)};}
F1(floor,floorf(x)) F1(fract,x-floorf(x)) F1(sin,sinf(x)) F1(cos,cosf(x)) F1(sqrt,sqrtf(x)) F1(exp,expf(x)) F1(abs,fabsf(x)) F1(rint,rintf(x)) F1(rsqrt,1.0f/sqrtf(x))
inline float pow(float a,float b){return powf(a,b);}
inline float max(float a,float b){return a<b?b:a;} inline float min(float a,float b){return b<a?b:a;}
inline float2 max(float2 a,float2 b){return {max(a.x,b.x),max(a.y,b.y)};}
inline float3 max(float3 a,float3 b){return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
inline float clamp(float x,float a,float b){return min(max(x,a),b);}
inline float2 clamp(float2 x,float2 a,float2 b){return {clamp(x.x,a.x,b.x),clamp(x.y,a.y,b.y)};}
inline float3 clamp(float3 x,float3 a,float3 b){return {clamp(x.x,a.x,b.x),clamp(x.y,a.y,b.y),clamp(x.z,a.z,b.z)};}
inline float smoothstep(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3.f-2.f*t);}
template<class T> inline T mix(T a,T b,float t){return a+(b-a)*t;} inline float3 mix(packed_float3 a,float3 b,float t){return mix(float3(a),b,t);} inline float3 mix(float3 a,packed_float3 b,float t){return mix(a,float3(b),t);}
inline float3 mix(float3 a,float3 b,float3 t){return a+(b-a)*t;}
inline float dot(float2 a,float2 b){return a.x*b.x+a.y*b.y;} inline float dot(float3 a,float3 b){return a.x*b.x+a.y*b.y+a.z*b.z;} inline float dot(float4 a,float4 b){return a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w;}
template<class T> inline float length(T a){return sqrtf(dot(a,a));} template<class T> inline T normalize(T a){return a*(1.0f/length(a));}
inline float3 reflect(float3 i,float3 n){return i-(2.0f*dot(n,i))*n;}
inline float3 refract(float3 i,float3 n,float e){float d=dot(n,i),k=1.f-e*e*(1.f-d*d);return k<0?mk3(0.f):e*i-(e*d+sqrtf(k))*n;}
inline bool all(int2 v){return v.x&&v.y;} inline bool any(int2 v){return v.x||v.y;}
struct level{level(float){}}; struct sampler{};
extern long taps, refl;
struct access{enum E{sample};}; template<class T,int A> struct texture2d{int kind=0;
 static float lat(int x,int y){uint32_t h=uint32_t(x&255)*374761393u+uint32_t(y&255)*668265263u;h=(h^(h>>13))*1274126177u;return float((h^(h>>16))&255u)/255.0f;}
 float4 sample(sampler,float2 u,level)const{ if(kind){refl++; if(kind==2)return {-0.0f,-0.0f,-0.0f,-0.0f}; if(kind==3&&refl>1)return {INFINITY,.2f,.2f,.5f};} else taps++; float2 p=u*256.0f-mk2(0.5f);int x=(int)floorf(p.x),y=(int)floorf(p.y);float2 f=fract(p);
  auto L=[&](int o){return mix(mix(lat(x+o,y),lat(x+1+o,y),f.x),mix(lat(x+o,y+1),lat(x+1+o,y+1),f.x),f.y);};return {L(0),L(37),L(91),L(153)};}
 float4 read(uint2 m,int)const{return mk4((lat(m.x/7,m.y/5)-0.6f)*30.f);} uint get_width(int=0)const{return 4097;}uint get_height(int=0)const{return 4097;}};
template<class T,int A> struct depth2d{};
namespace raytracing{typedef int primitive_acceleration_structure;}
}
