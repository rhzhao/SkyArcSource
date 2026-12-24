// CPU unit fixture only. Resources, sky, lighting and intersections are test doubles.
// verify.py inserts the actual extracted A and hand-written functions before main.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>
namespace metal {
using float2 = float __attribute__((ext_vector_type(2)));
using float3 = float __attribute__((ext_vector_type(3)));
using float4 = float __attribute__((ext_vector_type(4)));
float2 make2(float a) { return float2(a); }
float2 make2(float a,float b) { return {a,b}; }
float3 make3(float a) { return float3(a); }
float3 make3(float a,float b,float c) { return {a,b,c}; }
float4 make4(float a) { return float4(a); }
float4 make4(float a,float b,float c,float d) { return {a,b,c,d}; }
using std::abs; using std::cos; using std::sin; using std::pow; using std::rint;
using std::min; using std::max; using std::clamp;
float2 abs(float2 v) { return {abs(v.x),abs(v.y)}; }
float4 sin(float4 a) { return {sin(a.x),sin(a.y),sin(a.z),sin(a.w)}; }
float4 cos(float4 a) { return {cos(a.x),cos(a.y),cos(a.z),cos(a.w)}; }
float4 sqrt(float4 a) { return {sqrtf(a.x),sqrtf(a.y),sqrtf(a.z),sqrtf(a.w)}; }
float3 exp(float3 a) { return {expf(a.x),expf(a.y),expf(a.z)}; }
float dot(float2 a,float2 b) { return a.x*b.x+a.y*b.y; }
float dot(float3 a,float3 b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
float dot(float4 a,float4 b) { return a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w; }
template<class T> float length(T a) { return sqrtf(dot(a,a)); }
float3 normalize(float3 a) { return a/length(a); }
float3 reflect(float3 i,float3 n) { return i-2.f*dot(i,n)*n; }
float rsqrt(float a) { return 1.f/sqrtf(a); }
float fract(float a) { return a-floorf(a); }
float smoothstep(float a,float b,float v) { float k=clamp((v-a)/(b-a),0.f,1.f); return k*k*(3.f-2.f*k); }
template<class T,class U> T mix(T a,T b,U k) { return a+(b-a)*k; }
enum class access {sample};
template<class T,access A> struct texture2d { int id; };
struct sampler {};
namespace raytracing { struct primitive_acceleration_structure { int id; }; }
}
using metal::float2; using metal::float3; using metal::float4;
using Tex = metal::texture2d<float,metal::access::sample>;
using AS = metal::raytracing::primitive_acceleration_structure;
using Samp = metal::sampler;
struct _mslBufferSizes {};
struct type_15 { int id; };
struct Surface { float3 p,n; float4 paint; };
struct Globals { float4 eye,origin,sun,optics; int flags; bool dusk; };
struct Bounce { float3 rgb; float weight; };
struct CityHit { float d; float3 face; float4 color; };
enum { PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
bool period_has(int flag,const Globals& g) { return (g.flags & flag)!=0; }
bool no_direct_sun(const Globals& g) { return g.sun.w<=0.f; }
bool sunset(const Globals& g) { return g.dusk; }
float twilight(const Globals& g) { return g.dusk ? .79f : .17f; }
float3 sunColor(const Globals& g) { return g.sun.xyz*g.sun.w; }
float2 marine_drift(const Globals& g) { return {g.eye.w,-g.eye.w}; }

std::vector<uint32_t> events;
float bedHeight, cityDistance, hitWeight;
int sceneCalls, cityCalls, misses;
void record(float x) { uint32_t bits; memcpy(&bits,&x,4); events.push_back(bits); }
void record(float2 x) { record(x.x); record(x.y); }
void record(float3 x) { record(x.x); record(x.y); record(x.z); }
float noise(float2 p, Tex tex, Samp) {
    record(1.f); record(p); record(float(tex.id));
    return metal::fract(sinf(p.x+1.53f*p.y)*157.7f);
}
float noise3_(float3 p, Tex tex, Samp) {
    record(2.f); record(p); record(float(tex.id));
    return metal::fract(cosf(p.x+1.53f*p.y+p.z)*43.1f);
}
float bed(float2 p, Tex tex) { record(3.f); record(p); record(float(tex.id)); return bedHeight; }
float3 sky_from(float3 p,float3 r,const Globals&,Tex,Samp,Tex) {
    record(4.f); record(p); record(r); return r*.2f+.43f;
}
Bounce scene_ray(float3 p,float3 r,float fp,float dist,bool water,const Globals&,Tex,Samp,Tex,Tex,
                 const type_15& v,AS a,AS b,const type_15& c,AS d,Tex,const _mslBufferSizes&) {
    record(5.f); record(p); record(r); record(fp); record(dist); record(float(water));
    record(float(v.id)); record(float(a.id)); record(float(b.id)); record(float(c.id)); record(float(d.id));
    ++sceneCalls;
    return {r*.23f+.41f,hitWeight};
}
float3 moon_water(float3 r,float nv,const Globals&,Tex,Samp,Tex) {
    record(6.f); record(r); record(nv); return r*.1f+nv*.43f;
}
CityHit city_ray(float3 p,float3 r,float limit,const Globals&,AS a,const type_15& b,const _mslBufferSizes&) {
    record(7.f); record(p); record(r); record(limit); record(float(a.id)); record(float(b.id));
    ++cityCalls; misses+=cityDistance>=limit;
    return {cityDistance,{.8f,r.y,-.1f},{0.f,0.f,0.f,r.x}};
}
float3 street_lux(float3 p,float3 n,const type_15& table,const _mslBufferSizes&) {
    record(8.f); record(p); record(n); record(float(table.id)); return n*.23f+.31f;
}
float3 room_light(float3 p,float3 n,float fp,bool a,bool b,bool c,Tex,Samp) {
    record(9.f); record(p); record(n); record(fp); record(float(a)); record(float(b)); record(float(c));
    return n*.16f+.24f;
}
float3 fog(float3 c,float3 p,const Globals&,Tex,Samp,Tex,Tex) {
    record(10.f); record(c); record(p); return c*.87f;
}
float4 tonemap(float3 c) { return {c.x,c.y,c.z,1.f}; }

// @MSL

int main() {
    std::mt19937 rng(218);
    auto unit=[&](){ return (rng()>>8)*(1.f/16777216.f); };
    auto edge=[](float k,int i){ return i%3==0 ? k : nextafterf(k,i%3==1 ? INFINITY : -INFINITY); };
    constexpr float distances[]={95,300,530,675,810,1200,1800,1960,2200,2350,3900};
    constexpr float depths[]={0,.16f,.91f,1,4.2f,7};
    constexpr float xs[]={-7936,3276,3500,5071,5637,7300,9048};
    constexpr int count=16384;
    for(int i=0;i<count;++i) {
        float d=edge(distances[(i/3)%11],i);
        float t=(i%5==0 ? edge(.5f/.24f,i) : unit()*4096);
        float x=edge(xs[(i/3)%7],i);
        float z=x<0 ? 4905.2f+unit()*12.f : edge(-5700.f,i/7);
        float3 p={x,0,z};
        float flow=i%4==0 ? edge(.95f,i) : unit();
        float falls=i%5==0 ? edge(.5f,i) : unit()*2.f;
        Surface s={{unit()*d*.3f,-.65f*d,unit()*d*.6f},{.1f,(i&1)?-1.f:1.f,.07f},{flow,unit()*3,unit()*6,falls}};
        float rt=(i%8==0 ? 0.f : 1.f), mirrored=(i%9==0 ? 1.f : 0.f);
        float solar=i%4==0 ? 0.f : (i%4==1 ? .24f : 1.f);
        Globals g={{0,0,0,t},{x-2,120,z-20,mirrored},{.2f,.8f,.3f,solar},{rt,0,0,0},int(rng()&31),i%5==0};
        bedHeight=-edge(depths[(i/3)%6],i);
        cityDistance=i%2==0 ? edge(850.f,i) : unit()*850;
        hitWeight=unit();
        float fp=unit()*6, light=unit()*1.25f, vis=unit()*1.1f;
        float3 ray={.3f,edge(0.f,i),.8f};
        auto run=[&](auto lake,auto river,auto night,auto radiance) {
            events.clear();
            auto a=lake(s,p,d,fp,light,vis,no_direct_sun(g),g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
            record(a.xyz); record(a.w);
            record(river(s.paint,p,light,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
            record(night(s,p,s.n,fp,g,Tex{1},Samp{},Tex{3},AS{7},type_15{8},type_15{10},_mslBufferSizes{}));
            record(radiance(p,ray,d,g,Tex{1},Samp{},Tex{2},Tex{3},type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{}));
        };
        run(ref::f5_lake,ref::f5_river,ref::f5_night,ref::water_radiance);
        auto original=events;
        run(hand::f5_lake,hand::f5_river,hand::f5_night,hand::water_radiance);
        if(events!=original) { std::fprintf(stderr,"event or color mismatch i=%d\n",i); return 1; }
    }
    if(!sceneCalls || !misses || cityCalls==misses) return 2;
    std::printf("CPU fixture PASS: %d pairs x 4 calls, zero event/color bit differences. Per path scene=%d city=%d city_miss=%d\n",count,sceneCalls/2,cityCalls/2,misses/2);
}
