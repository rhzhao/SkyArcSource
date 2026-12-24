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
using uint = unsigned;
struct Globals { float4 eye,origin,sun,optics,canopy_origin,climate; };
struct Bounce { float3 rgb; float weight; };
struct CityHit { float d; float3 face; float4 color; };
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
float faceY, tintW;
float3 capturedNormal;
float alignment;
float2 marine_drift(const Globals& g) { return {g.eye.w,-g.eye.w}; }

std::vector<uint32_t> events;
int washCalls=0, faceMask=0;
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
    record(faceY); record(tintW);
    return {cityDistance,{.8f,faceY,-.1f},{0.f,0.f,0.f,tintW}};
}
float3 street_lux(float3 p,float3 n,const type_15& table,const _mslBufferSizes&) {
    record(8.f); record(p); record(n); record(float(table.id)); return n*.23f+.31f;
}
float3 room_light(float3 p,float3 n,float fp,bool a,bool b,bool c,Tex,Samp) {
    if(tintW==0.f) faceMask |= n.y<-.5f?1:n.y==-.5f?2:n.y<0.f?4:n.y<.5f?8:n.y==.5f?16:32;
    record(9.f); record(p); record(n); record(fp); record(float(a)); record(float(b)); record(float(c));
    return n*.16f+.24f;
}
float3 fog(float3 c,float3 p,const Globals&,Tex,Samp,Tex,Tex) {
    record(10.f); record(c); record(p); return c*.87f;
}
float4 tonemap(float3 c) { return {c.x,c.y,c.z,1.f}; }

// @MSL

uint32_t ordered(uint32_t bits) {
    return (bits>>31) ? 0x80000000u-(bits&0x7fffffffu) : 0x80000000u+bits;
}
struct Stats {
    unsigned long diffs=0;
    uint32_t maxULP=0;
    void compare(const std::vector<uint32_t>& a,const std::vector<uint32_t>& b) {
        if (a.size()!=b.size()) { std::fprintf(stderr,"event count changed\n"); std::exit(73); }
        for(size_t i=0;i<a.size();i++) {
            if((a[i]&0x7f800000u)==0x7f800000u || (b[i]&0x7f800000u)==0x7f800000u) std::exit(3);
            auto x=ordered(a[i]),y=ordered(b[i]);
            maxULP=std::max(maxULP,x>y ? x-y : y-x);
            if(a[i]!=b[i] && diffs==0) {
                for (int j=0;j<int(a.size());j++) {
                    float x,y; memcpy(&x,&a[j],4); memcpy(&y,&b[j],4);
                    if(x!=y) std::printf("word=%d A=%g B=%g %08x %08x\n",j,x,y,a[j],b[j]);
                }
            }
            diffs+=a[i]!=b[i];
        }
    }
};
template<class A,class B,class C,class Dispatch>
int exercise(const char* lib,int slot,A original,B split,C hand,Dispatch nightDispatch) {
    std::mt19937 rng(218);
    auto unit=[&](){ return (rng()>>8)*(1.f/16777216.f); };
    auto edge=[](float k,int i){ return i%3==0 ? k : nextafterf(k,i%3==1 ? INFINITY : -INFINITY); };
    constexpr float distances[]={95,300,530,675,810,1200,1800,1960,2200,2350,3900};
    constexpr float depths[]={-1.f,0,.16f,.91f,1,4.2f,7};
    constexpr float xs[]={-7936,3276,3500,5071,5637,7300,9048};
    const float3 sunDirs[]={{.63f,.92f,.42f},{-.46f,.162f,-1.f},{-.285f,-.038128457f,-1.f},{-.46f,.162f,-1.f}};
    constexpr float power[]={1,.24f,0,0};
    constexpr int count=8192;
    Stats control,candidate;
    faceMask=0; sceneCalls=cityCalls=misses=washCalls=0;
    int peaks[4]={},dry=0,negative=0,high=0,night=0;
    for(int i=0;i<count;++i) {
        int period=slot==0 ? (i/7)%4 : slot==1 ? 0 : slot==2 ? 1 : 3;
        float d=edge(distances[(i/3)%11],i);
        float t=i%5==0 ? edge(.5f/.24f,i) : unit()*4096;
        float x=edge(xs[(i/3)%7],i);
        float z=x<0 ? 4905.2f+unit()*12.f : edge(-5700.f,i/7);
        float3 p={x,i%4==0 ? 738.f : unit()*970.f-12.f,z};
        float flow=i%4==0 ? edge(.95f,i) : unit();
        float falls=i%5==0 ? edge(.5f,i) : unit()*2.f;
        Surface s={{unit()*d*.3f,-.65f*d,unit()*d*.6f},{.1f,(i&1)?-1.f:1.f,.07f},{flow,unit()*3,unit()*6,falls}};
        float rt=(i%8==0 ? 0.f : 1.f), mirrored=(i%9==0 ? 1.f : 0.f);
        Globals g={{unit()*120-60,unit()*40+1,unit()*96-48,t},{x-2,p.y+120,z-20,mirrored},
                   {0,0,0,power[period]},{rt,0,0,0},{0,0,0,period==2 ? 23.f : 0.f},{unit(),0,0,0}};
        g.sun.xyz=metal::normalize(sunDirs[period]);
        bedHeight=p.y-edge(depths[(i/3)%7],i);
        dry+=bedHeight>p.y; high+=p.y==738.f;
        cityDistance=i%2==0 ? edge(850.f,i) : unit()*850;
        faceY=edge((i/33)%2==0 ? -.5f : .5f,i/11);
        tintW=i%5==0 ? -1.f : i%7==0 ? 1.f : 0.f;
        hitWeight=unit();
        float fp=unit()*6,light=unit()*1.25f,vis=unit()*1.1f;
        float3 ray={.3f,edge(0.f,i),.8f};
        float4 riverPaint=s.paint;
        riverPaint.y=(i%3 ? -1.f : 1.f)*edge(.9f,i);
        negative+=riverPaint.y<0;
        if(nightDispatch(g)!=(period==3)) return 4;
        night+=nightDispatch(g);
        auto run=[&](auto path) {
            events.clear();
            path(s,p,d,fp,light,vis,g,riverPaint,ray);
        };
        if(i%5==0) {
            run(original);
            s.p=g.eye.xyz+metal::reflect(g.sun.xyz,capturedNormal)*d;
        }
        run(original);
        peaks[period]+=alignment>=.99f;
        auto reference=events;
        run(split);
        control.compare(reference,events);
        run(hand);
        candidate.compare(reference,events);
    }
    std::printf("%s N=%d nightDispatch=%d (nonreachable helpers also stress-tested) peaks[day,dusk,twilight,night]=%d/%d/%d/%d dry=%d y738=%d wallNeg=%d faceMask=%d washCalls=%d A/split changed=%lu maxULP=%u A/on changed=%lu maxULP=%u\n",
        lib,count,night,peaks[0],peaks[1],peaks[2],peaks[3],dry,high,negative,faceMask,washCalls,
        control.diffs,control.maxULP,candidate.diffs,candidate.maxULP);
    if(!sceneCalls || !misses || cityCalls==misses || faceMask!=63 || !dry || !high || !negative ||
       (!slot && (!peaks[0] || !peaks[1] || !peaks[2] || !washCalls))) return 2;
    return control.diffs || candidate.diffs;
}
int main() {
    int rc=0;
    // @RUN
    return rc;
}
