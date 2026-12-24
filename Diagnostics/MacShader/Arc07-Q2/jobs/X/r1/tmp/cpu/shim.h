// Minimal CPU stand-in for the part of Metal used by F's facade closure.
// Same source text runs in both paths, so it tests the data path, not Apple's compiler.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>
typedef unsigned uint;
namespace metal {
typedef ::uint uint;
template<class T,int N> using V = T __attribute__((ext_vector_type(N)));
typedef V<float,2> float2; typedef V<float,3> float3; typedef V<float,4> float4;
typedef V<int,2> int2; typedef V<int,3> int3; typedef V<int,4> int4;
typedef V<uint,2> uint2; typedef V<uint,3> uint3; typedef V<uint,4> uint4;
typedef float3 packed_float3;
// constructors
inline float2 mkfloat2(float a){return {a,a};} inline float2 mkfloat2(float a,float b){return {a,b};} inline float2 mkfloat2(float2 a){return a;}
inline float3 mkfloat3(float a){return {a,a,a};} inline float3 mkfloat3(float a,float b,float c){return {a,b,c};}
inline float3 mkfloat3(float2 a,float b){return {a.x,a.y,b};} inline float3 mkfloat3(float a,float2 b){return {a,b.x,b.y};} inline float3 mkfloat3(float3 a){return a;}
inline float4 mkfloat4(float a){return {a,a,a,a};} inline float4 mkfloat4(float a,float b,float c,float d){return {a,b,c,d};}
inline float4 mkfloat4(float3 a,float b){return {a.x,a.y,a.z,b};} inline float4 mkfloat4(float a,float3 b){return {a,b.x,b.y,b.z};}
inline float4 mkfloat4(float2 a,float2 b){return {a.x,a.y,b.x,b.y};} inline float4 mkfloat4(float2 a,float b,float c){return {a.x,a.y,b,c};}
inline float4 mkfloat4(float a,float2 b,float c){return {a,b.x,b.y,c};} inline float4 mkfloat4(float4 a){return a;}
inline int2 mkint2(int a){return {a,a};} inline int2 mkint2(int a,int b){return {a,b};}
inline int3 mkint3(int a){return {a,a,a};} inline int4 mkint4(int3 a,int b){return {a.x,a.y,a.z,b};}
inline uint2 mkuint2(uint a,uint b){return {a,b};} inline uint2 mkuint2(int2 a){return __builtin_convertvector(a,uint2);}
template<class T,class S> inline T cv(S a){return __builtin_convertvector(a,T);}
// componentwise helpers
template<class T> struct N_; template<> struct N_<float2>{enum{n=2};typedef int2 I;}; template<> struct N_<float3>{enum{n=3};typedef int3 I;}; template<> struct N_<float4>{enum{n=4};typedef int4 I;};
#define U1(name,expr) inline float name(float x){return expr;} \
 template<class T,int n=N_<T>::n> inline T name(T v){T r;for(int i=0;i<n;i++){r[i]=name(float(v[i]));}return r;}
U1(sin,::sinf(x)) U1(cos,::cosf(x)) U1(exp,::expf(x)) U1(exp2,::exp2f(x)) U1(floor,::floorf(x)) U1(ceil,::ceilf(x))
U1(sqrt,::sqrtf(x)) U1(rsqrt,1.f/::sqrtf(x)) U1(abs,::fabsf(x)) U1(rint,::rintf(x)) U1(fract,std::min(x-::floorf(x),0x1.fffffep-1f)) U1(sign,float((x>0)-(x<0)))
#define B1(name,expr) inline float name(float x,float y){return expr;} \
 template<class T,int n=N_<T>::n> inline T name(T a,T b){T r;for(int i=0;i<n;i++)r[i]=name(float(a[i]),float(b[i]));return r;}
B1(min,::fminf(x,y)) B1(max,::fmaxf(x,y)) B1(pow,::powf(x,y)) B1(fmod,::fmodf(x,y)) B1(step,y<x?0.f:1.f) B1(atan2,::atan2f(x,y))
inline float clamp(float x,float a,float b){return min(max(x,a),b);}
template<class T,int n=N_<T>::n> inline T clamp(T v,T a,T b){return min(max(v,a),b);}
inline float mix(float a,float b,float t){return a+(b-a)*t;}
template<class T,int n=N_<T>::n> inline T mix(T a,T b,T t){return a+(b-a)*t;}
template<class T,int n=N_<T>::n> inline T mix(T a,T b,float t){return a+(b-a)*t;}
inline float smoothstep(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3.f-2.f*t);}
template<class T,int n=N_<T>::n> inline T smoothstep(T a,T b,T x){T r;for(int i=0;i<n;i++)r[i]=smoothstep(float(a[i]),float(b[i]),float(x[i]));return r;}
template<class T,int n=N_<T>::n> inline float dot(T a,T b){float r=0;for(int i=0;i<n;i++)r+=a[i]*b[i];return r;}
template<class T,int n=N_<T>::n> inline float length(T a){return ::sqrtf(dot(a,a));}
template<class T,int n=N_<T>::n> inline T normalize(T a){return a*rsqrt(dot(a,a));}
template<class T,int n=N_<T>::n> inline T reflect(T i,T m){return i-2.f*dot(m,i)*m;}
inline float3 cross(float3 a,float3 b){return a.yzx*b.zxy-a.zxy*b.yzx;}
template<class I> inline bool all(I v){for(size_t i=0;i<__builtin_vectorelements(I);i++)if(!v[i])return false;return true;}
template<class I> inline bool any(I v){for(size_t i=0;i<__builtin_vectorelements(I);i++)if(v[i])return true;return false;}
template<class T,int n=N_<T>::n> inline T select(T a,T b,typename N_<T>::I c){T r;for(int i=0;i<n;i++)r[i]=c[i]?b[i]:a[i];return r;}
struct float2x2{float2 c[2];}; struct float3x3{float3 c[3];}; struct float4x4{float4 c[4];float4&operator[](int i){return c[i];}const float4&operator[](int i)const{return c[i];}};
inline float2x2 mkfloat2x2(float2 a,float2 b){return {{a,b}};} inline float3x3 mkfloat3x3(float3 a,float3 b,float3 d){return {{a,b,d}};}
inline float2 operator*(const float2x2&m,float2 v){return m.c[0]*v.x+m.c[1]*v.y;}
inline float3 operator*(const float3x3&m,float3 v){return m.c[0]*v.x+m.c[1]*v.y+m.c[2]*v.z;}
inline float4 operator*(const float4x4&m,float4 v){return m.c[0]*v.x+m.c[1]*v.y+m.c[2]*v.z+m.c[3]*v.w;}
inline float3x3 transpose(const float3x3&m){float3x3 r;for(int i=0;i<3;i++)for(int j=0;j<3;j++)r.c[i][j]=m.c[j][i];return r;}
// quad derivatives: legal only for the one value the harness declares
struct Quad{bool open=false;float3 value,dx,dy;long uses=0;};
inline thread_local Quad quad;
[[noreturn]] inline void bad(const char*m){fprintf(stderr,"shim: %s\n",m);abort();}
inline void check(float3 v){if(!quad.open)bad("derivative outside raster stage");if(v.x!=quad.value.x||v.y!=quad.value.y||v.z!=quad.value.z)bad("derivative of undeclared value");quad.uses++;}
inline float3 dfdx(float3 v){check(v);return quad.dx;} inline float3 dfdy(float3 v){check(v);return quad.dy;}
inline float3 fwidth(float3 v){check(v);return abs(quad.dx)+abs(quad.dy);}
// resources
enum class access{sample}; struct sampler{}; struct level{float l;explicit level(float x):l(x){}};
inline sampler site(int i,sampler s);
struct Image{int w=1,h=1;std::vector<float4> px{float4{0,0,0,0}};};
inline thread_local struct Count{long tex=0,ray=0,at[4]={},imp=0;} count;
// a map whose answer depends on the coordinate, the reference and the level
inline float shade(float2 u,float z,float l){float v=::sinf(u.x*37.f+l*2.f)*::cosf(u.y*29.f)+::sinf(z*41.f);return .5f+.5f*::sinf(v*3.f);}
inline sampler site(int i,sampler s){count.at[i]++;return s;}
template<class T,access A> struct texture2d{const Image*i;
 uint get_width(int=0)const{return i->w;} uint get_height(int=0)const{return i->h;}
 float4 read(uint2 p,int=0)const{count.tex++;return i->px[std::min<uint>(p.y,i->h-1)*i->w+std::min<uint>(p.x,i->w-1)];}
 float4 sample(sampler,float2 uv,level)const{count.tex++;float x=uv.x*i->w-.5f,y=uv.y*i->h-.5f;float fx=::floorf(x),fy=::floorf(y);x-=fx;y-=fy;
  auto at=[&](long a,long b){a%=i->w;if(a<0)a+=i->w;b%=i->h;if(b<0)b+=i->h;return i->px[b*i->w+a];};long a=long(fx),b=long(fy);
  return mix(mix(at(a,b),at(a+1,b),x),mix(at(a,b+1),at(a+1,b+1),x),y);}};
template<class T,access A> struct depth2d{float sample_compare(sampler,float2 u,float z)const{count.tex++;count.imp++;return shade(u,z,0.f);}
 float sample_compare(sampler,float2 u,float z,level l)const{count.tex++;return shade(u,z,l.l);}
 uint get_width(int=0)const{return 1024;} uint get_height(int=0)const{return 1024;}};
namespace raytracing{
 struct Tri{float3 a,b,c;};  struct Node{float3 lo,hi;int l,r,a,n;}; // plain BVH; results are order-independent for closest, any for shadow
 struct Scene{std::vector<Tri> t;std::vector<Node> b;std::vector<uint> id;
  int make(int a,int n){Node q{mkfloat3(1e30f),mkfloat3(-1e30f),-1,-1,a,n};for(int i=a;i<a+n;i++){auto&k=t[id[i]];q.lo=min(q.lo,min(k.a,min(k.b,k.c)));q.hi=max(q.hi,max(k.a,max(k.b,k.c)));}int me=b.size();b.push_back(q);if(n>4){float3 e=q.hi-q.lo;int x=e.x>e.y?(e.x>e.z?0:2):(e.y>e.z?1:2);std::nth_element(id.begin()+a,id.begin()+a+n/2,id.begin()+a+n,[&](uint i,uint j){float u=t[i].a[x]+t[i].b[x]+t[i].c[x],v=t[j].a[x]+t[j].b[x]+t[j].c[x];return u<v||(u==v&&i<j);});int l=make(a,n/2),r=make(a+n/2,n-n/2);b[me].l=l;b[me].r=r;b[me].n=0;}return me;}
  void build(){id.resize(t.size());for(uint i=0;i<id.size();i++)id[i]=i;if(!t.empty())make(0,t.size());}
  template<class F>void visit(const float3 o,const float3 d,float lo,float&hi,F f)const{if(b.empty())return;int st[64],n=0;st[n++]=0;while(n){const Node&q=b[st[--n]];float u=lo,v=hi;bool ok=true;for(int k=0;k<3&&ok;k++){float i=1/d[k],x=(q.lo[k]-o[k])*i,y=(q.hi[k]-o[k])*i;if(x!=x||y!=y)continue;if(x>y)std::swap(x,y);u=::fmaxf(u,x-::fabsf(x)*1e-5f-1e-3f);v=::fminf(v,y+::fabsf(y)*1e-5f+1e-3f);ok=u<=v;}if(!ok)continue;if(q.l<0){for(int i=q.a;i<q.a+q.n;i++)if(f(id[i]))return;}else{st[n++]=q.l;st[n++]=q.r;}}}}; typedef const Scene* primitive_acceleration_structure;
 struct ray{float3 origin,direction;float min_distance,max_distance;};
 enum class intersection_type{none,triangle}; enum class geometry_type{triangle}; enum class forced_opacity{non_opaque}; struct triangle_data{};
 struct Hit{intersection_type type;float distance;uint primitive_id;};
 inline bool cut(const Tri&t,const ray&r,float&d){float3 e=t.b-t.a,f=t.c-t.a,p=cross(r.direction,f);float k=dot(e,p);if(::fabsf(k)<1e-12f)return false;k=1/k;float3 s=r.origin-t.a;float u=dot(s,p)*k;if(u<0||u>1)return false;float3 q=cross(s,e);float v=dot(r.direction,q)*k;if(v<0||u+v>1)return false;d=dot(f,q)*k;return d>=r.min_distance&&d<=r.max_distance;}
 struct intersection_params{void assume_geometry_type(geometry_type){}void force_opacity(forced_opacity){}};
 template<class> struct intersector{bool anyhit=false;void accept_any_intersection(bool b){anyhit=b;}
  Hit intersect(ray r,primitive_acceleration_structure s){count.ray++;Hit h{intersection_type::none,0,0};if(s)s->visit(r.origin,r.direction,r.min_distance,r.max_distance,[&](uint i){float d;if(cut(s->t[i],r,d)&&(h.type==intersection_type::none||d<h.distance||i<h.primitive_id)){h={intersection_type::triangle,d,i};r.max_distance=d;return anyhit;}return false;});return h;}};
 template<class> struct intersection_query{std::vector<std::pair<uint,float>> c;int i;void reset(ray r,primitive_acceleration_structure s,intersection_params){count.ray++;c.clear();i=-1;if(s)s->visit(r.origin,r.direction,r.min_distance,r.max_distance,[&](uint k){float d;if(cut(s->t[k],r,d))c.push_back({k,d});return false;});}bool next(){return ++i<(int)c.size();}float get_candidate_triangle_distance(){return c[i].second;}uint get_candidate_primitive_id(){return c[i].first;}};
}}
