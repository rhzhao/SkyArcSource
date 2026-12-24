// Lightweight host fixture for the actual MSL expressions extracted by check.py.
// CPU fp32, deterministic stand-ins for textures, external lighting and city helpers.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#undef assert
#define assert(x) do { if (!(x)) { std::fprintf(stderr, "FAIL line %d: %s\n",__LINE__,#x); std::exit(2); } } while (0)

static uint32_t bits(float x) { uint32_t u; std::memcpy(&u, &x, 4); return u; }
static uint32_t scramble(uint32_t u) {
    u ^= u >> 16; u *= 0x7feb352du; u ^= u >> 15; u *= 0x846ca68bu;
    return u ^ (u >> 16);
}
static float unit(uint32_t u) { return (u & 0xffffu) / 65536.f; }
struct Trace {
    uint64_t samples[160];
    int count, reads;
    void append(uint64_t k) { assert(count < 160); samples[count++] = k; }
    void subset(Trace other) const {
        auto before=*this;
        assert(other.count<=count);
        std::sort(before.samples,before.samples+before.count);
        std::sort(other.samples,other.samples+other.count);
#ifndef PROBE
        assert(std::includes(before.samples,before.samples+before.count,other.samples,other.samples+other.count));
#endif
    }
    void check(Trace& other) {
        assert(count == other.count);
        std::sort(samples, samples + count);
        std::sort(other.samples, other.samples + count);
#ifndef PROBE
        assert(std::equal(samples, samples + count, other.samples));
#endif
    }
};
static Trace trace;

namespace metal {
using float2 = float __attribute__((ext_vector_type(2)));
using float3 = float __attribute__((ext_vector_type(3)));
using float4 = float __attribute__((ext_vector_type(4)));
using int2 = int __attribute__((ext_vector_type(2)));
using uint2 = unsigned __attribute__((ext_vector_type(2)));
using packed_float3 = float3;
float2 v2(float a) { return {a,a}; }
float2 v2(float a, float b) { return {a,b}; }
float3 v3(float3 a) { return a; }
float3 v3(float a) { return {a,a,a}; }
float3 v3(float a, float b, float c) { return {a,b,c}; }
float4 v4(float x) { return {x,x,x,x}; }
float4 v4(float3 a, float b) { return {a.x,a.y,a.z,b}; }
uint2 u2(unsigned a, unsigned b) { return {a,b}; }
uint2 u2(int2 v) { return __builtin_convertvector(v, uint2); }
int2 i2(int a, int b) { return {a,b}; }
int2 i2(int a) { return {a,a}; }
int2 as_int2(float2 v) { return __builtin_convertvector(v, int2); }
float2 as_float2(uint2 v) { return __builtin_convertvector(v, float2); }
struct float2x2 {
    float2 a, b;
    float2x2(float2 x, float2 y):a(x),b(y){}
    float2 operator*(float2 v) const { return a*v.x + b*v.y; }
};
using std::rint; using std::exp2; using std::abs; using std::sin; using std::cos; using std::pow; using std::exp;
using std::max; using std::min; using std::clamp;
float2 floor(float2 v) { return {std::floor(v.x),std::floor(v.y)}; }
float3 floor(float3 v) { return {std::floor(v.x),std::floor(v.y),std::floor(v.z)}; }
template<typename T> T fract(T v) { return v-floor(v); }
float2 abs(float2 v) { return {std::abs(v.x),std::abs(v.y)}; }
bool all(int2 x) { return x.x && x.y; }
float2 clamp(float2 v, float2 a, float2 b) { return {clamp(v.x,a.x,b.x),clamp(v.y,a.y,b.y)}; }
float smoothstep(float a,float b,float v) {
    float t=clamp((v-a)/(b-a),0.f,1.f);
    return (t*t)*(3.f-2.f*t);
}
float dot(float2 a,float2 b) {return a.x*b.x+a.y*b.y;}
float dot(float3 a, float3 b) { return (a.x*b.x+a.y*b.y)+a.z*b.z; }
float length(float3 a) { return std::sqrt(dot(a,a)); }
float length(float2 a) { return std::sqrt(a.x*a.x+a.y*a.y); }
float3 normalize(float3 a) { return a/length(a); }
float3 reflect(float3 a,float3 n) { return a - (2.f*dot(a,n))*n; }
template<typename T> T mix(T a,T b,float f) { return a+(b-a)*f; }
float3 width;
int widths;
float3 fwidth(float3) { ++widths; return width; }
struct sampler {};
struct level { level(float x) { assert(x==0.f); } };
namespace raytracing { using primitive_acceleration_structure = int; }
enum class access {sample};
template<typename T,access A> struct texture2d {
    unsigned side, epoch;
    bool flat;
    float value;
    unsigned get_width(int=0) const { return side; }
    unsigned get_height(int=0) const { return side; }
    float4 sample(sampler, float2 uv, level) const {
        assert(std::isfinite(uv.x) && std::isfinite(uv.y));
        uint64_t key = (uint64_t(bits(uv.x))<<32)|bits(uv.y);
        trace.append(key ^ epoch);
        uint32_t h = scramble(bits(uv.x) ^ scramble(bits(uv.y)) ^ epoch);
        return {unit(h), unit(h>>16), 0, 1};
    }
    float4 read(uint2 uv, int mip) const {
        assert(uv.x<side && uv.y<side && mip==0);
        ++trace.reads;
        float h=flat ? value : unit(scramble((uv.x+uv.y*side)^epoch))*2230.f - 186.f;
        return {h,0,0,1};
    }
};
} // namespace metal

using namespace metal;
using Tex=texture2d<float,access::sample>;
using type_15=float4[1];
struct _mslBufferSizes {};
struct Globals {
    float4 origin,eye,sun,climate,canopy_origin;
    struct { float4 inner[3]; } pavement;
    bool night, ridges;
};
struct Surface { float4 clip; float3 p,n; float4 paint; float3 local; float part; float2 occlusion; };
struct Bounce { float d; char pad[12]; float3 rgb; float weight; };
const float SNOW_START=1340, SNOW_BASE=1600, SNOW_BAND=160, SNOW_MARGIN=100;
const float3 MOON={-0.48f,0.6f,-0.64f};
const unsigned PERIOD_SUNSET_RIDGES=8;
using uint=unsigned;
const unsigned PERIOD_PURPLE_SKY=1;
float twilight(const Globals& g) { return 1.f-g.sun.w; }
float3 late_fill(const Globals& g) { return v3(.9f,.7f,.6f)+g.sun.w; }
float3 sunColor(const Globals& g) { return v3(1.1f,.8f,.5f)*g.sun.w; }
float3 horizon(const Globals& g) { return v3(.3f,.5f,.75f)+g.sun.w; }
float moon_strength(const Globals& g) { return g.night ? .8f : .45f; }
float3 street_contact(float3 p,float d,const type_15&,const _mslBufferSizes&) {
    return v3(.89f,p.x>0 ? .52f : 0.f, d<1100 ? .22f : 0.f);
}
float3 neighbourhood(float3 c,float3 p,float fp,float3 n,Tex,sampler) {return c+n*.009f+fp*.0001f+p*.000001f;}
float3 city_floor(float3 c,float3 p,float fp,const Globals&,Tex,sampler,const type_15&,const _mslBufferSizes&) {
    return c+p*.000003f+fp*.0002f;
}
float3 runway(float3 c,float2 q,float grit,float dist,float fp,const Globals&,Tex,sampler) {
    return c+v3(q.x,grit*1000.f,q.y)*.00001f+(fp+dist)*.00002f;
}
float gear_contact(float3 p,const Globals&) {return .8f+p.y*.000001f;}
float3 field_light(float2 q,float fp,const Globals&) {return v3(q.x,q.y,fp)*.00001f;}
float3 fog(float3 c,float3 p,const Globals&,Tex,sampler,Tex,Tex) {return c+p*.000001f;}
float4 tonemap(float3 c) {return v4(c,1.f);}

// @MSL@

enum Phase { Boundary, Fbm, Slope, Extended, Pairs, Serial, NightScene, Hills, Blend, Control, Glass, Center, Gradient, Shore, Epoch, Count };
static Phase phase=Boundary;
static int deltas, diff[Count];
static const char *labels[Count]={"boundary","fbm","slope","extended","paired","serial","night","hills","blend","A/A","glassRGB","center","gradient","shore","epoch"};
static void same(float a,float b) {
    if (!std::isfinite(a) || bits(a)!=bits(b)) {
        ++deltas;
        if (++diff[phase]==1) std::printf("first FP delta %s %08x %08x\n", labels[phase],bits(a),bits(b));
#ifndef PROBE
        std::exit(2);
#endif
    }
}
static void same(float3 a,float3 b) { for(int j=0;j<3;j++) same(a[j],b[j]); }
static void same(float4 a,float4 b) { for(int j=0;j<4;j++) same(a[j],b[j]); }
static void same(Bounce a,Bounce b) {same(a.d,b.d);same(a.weight,b.weight);same(a.rgb,b.rgb);}
static float randf() { static uint32_t r=519; r=scramble(r+1); return unit(r); }
static float edge(float x,int k) {
    return k%3==0 ? x : std::nextafter(x,k%3==1 ? 1.0e20f : -1.0e20f);
}
static void precision() {
    // Probe the four documented interior carry sites in both axes.
    float xs[]={-8192.0009765625f,-16368.0009765625f,-8176.0009765625f,8207.998046875f};
    int offsets=0, fallbacks=0, diagonal=0, shore=0;
    float2 step={16,0};
    Tex height={3073,1937,false,0};
    for(float x:xs) for(int k=0;k<3;k++) for(int axis=0;axis<2;axis++) {
        float2 p=axis?v2(2.25f,edge(x,k)):v2(edge(x,k),2.25f);
        trace={};
        auto hit=glass::f4GlassBed(p,height);
        if(trace.reads==16) ++fallbacks;
#ifndef PROBE
        if(k==0) assert(trace.reads==16);
#endif
        same(hit.h,bed(p,height));
        same(hit.dx,bed(p+step,height)-bed(p-step,height));
        same(hit.dz,bed(p+step.yx,height)-bed(p-step.yx,height));
        ++offsets;
    }
    for(int k=0;k<3;k++) {
        float sum=edge(1.f,k);
        float2 uv=v2(.25f,sum-.25f);
        assert(uv.x+uv.y==sum);
        float a=91.125f,b=.15f,c=.25f,e=23.375f;
        float want=sum>1.f ? ((e+((c-e)*(1.f-uv.x)))+((b-e)*(1.f-uv.y)))
                           : ((a+((b-a)*uv.x))+((c-a)*uv.y));
        same(glass::f4BedTriangle(uv,a,b,c,e),want);
        ++diagonal;
    }
    for(int k=0;k<3;k++) for(float x:xs) {
        float h=edge(.2f,k);
        height.flat=true; height.value=h;
        float2 p=v2(x,8.f);
        auto hit=glass::f4GlassBed(p,height);
        same(h,hit.h);
        same(hit.h,bed(p,height));
        same(float(hit.h<.2f),float(k==2));
        same(float(hit.h>.2f),float(k==1));
        ++shore;
    }
    std::printf("interior=%d one-axis fallback=%d triangular ULP=%d shore ULP=%d\n",offsets,fallbacks,diagonal,shore);
}

int main() {
    precision();
    type_15 table={};
    sampler smp;
    _mslBufferSizes sizes;
    const float ys[]={-2.5f,-.42f,0,.2f,.36f,.55f,1,1.9f,2.48f,3,5.8f,5.9f,6.8f,15,20,90,540,690,738,760,1010,1190,1264,1292,1340,1460,1600,1860,2050};
    const float fps[]={.01f,.08f,.18f,.41f,.6f,.8f,2,2.2f,6,15};
    const float ds[]={0,380,430,740,2170,3290,5180,8200,12600};
    const int N=6000;
    int fast=0, partial=0, fallback=0;
    int slopeSkips=0, hillSkips=0, nightSkips=0, blends=0, endpoints=0, extendedMax=0;
    int airport=0, high=0, low=0;
    int mixMismatch=0;
    for(int j=1;j<1000;j++) {
        volatile float a=j*.00037f, b=.652f;
        if(bits(mix(float(a),float(b),1.f))!=bits(float(b))) ++mixMismatch;
    }
#ifndef PROBE
    assert(mixMismatch>0);
#endif
    std::printf("mix(a,b,1) differs from directly returning b in %d of 999 synthetic pairs\n",mixMismatch);
    for(int i=0;i<N;i++) {
        float y=edge(ys[i%std::size(ys)],i/29);
        float3 p=v3((randf()-.5f)*52000.f,y,(randf()-.5f)*52000.f);
        switch((i/3)%9) {
        case 0: p.x=-6800; p.z=4340; break;
        case 1: p.x=8920; p.z=-7930; break;
        case 2: p.x=edge(-805,i); p.z=edge(-1210,i/9); break;
        case 3: p.x=edge(429,i); p.z=edge(-2410,i/9); break;
        case 4: p.x=2160; p.z=-2430; break;
        case 5: p.x=edge(24576,i); p.z=edge(-24576,i/9); break;
        case 6: p.x=edge((int(randf()*3050)-1525)*16.f,i); p.z=8.f; break;
        case 7: p.x=-100; p.z=100; break;
        }
        float fp=edge(fps[(i/7)%std::size(fps)],i);
        width=v3(fp*.36f,fp*.48f,fp*.8f);
        float dist=edge(ds[(i/11)%std::size(ds)],i);
        float3 n=normalize(v3(randf()-.5f,randf()+.01f,randf()-.5f));
        if(i%5==0)n=v3(0,1,0);
        Globals g={};
        g.eye={-5,13,8,0}; g.origin={30,40,50,0};
        g.sun={.15f, i%2 ? .01f : .7f,.68f, i%4==0?1.f:i%4==1?.24f:0.f};
        g.climate.x=randf();g.ridges=(i/13)%2;g.night=(i%4==3);
        g.pavement.inner[0]={30,20,55,66};
        g.canopy_origin.w=float((g.ridges?8:0)+(i%4==2?1:0));
        Surface s={};s.local=p; s.p=p-g.origin.xyz;s.n=n;s.paint={.2f,.7f,.3f,randf()};
        unsigned epoch=unsigned(i/2);
        Trace ref={};
        Tex tex={256,epoch}, ridge={1024,epoch+7}, height={3073,epoch,i%3==0,y};
        if(i%19==0) height.side=4097;
        if(i%23==0) height.side=1537;
        phase=Fbm;
        // Verify each accumulation and the full thirty-sample schedule in isolation.
        trace={};
        for (int pair=0;pair<3;++pair) {
            float2 a=p.xz*(.0031f*(pair+1)), b=p.xy*(.026f*(pair+1));
            auto ab=paired::f4Octaves(a,b,tex,smp);
            same(ab.x,fbm(a,tex,smp)); same(ab.y,fbm(b,tex,smp));
        }
        assert(trace.count==60);
        float3 ca={},cb={},na=n,nb=n;
        float va=.83f,vb=va;
        trace={};
        reference::f4Slopes(s,p,na,ca,fp,dist,va,g,tex,smp,table,sizes);
        ref=trace; trace={};
        trial::f4Slopes(s,p,nb,cb,fp,dist,vb,g,tex,smp,table,sizes);
        phase=Slope; same(na,nb);same(ca,cb);same(va,vb);ref.subset(trace);
        slopeSkips+=trace.count<ref.count;
        endpoints=std::max(endpoints,ref.count-trace.count);
        trace={}; nb=n; cb=v3(0); vb=.83f;
        extra::f4Slopes(s,p,nb,cb,fp,dist,vb,g,tex,smp,table,sizes);
        phase=Extended; extendedMax=std::max(extendedMax,ref.count-trace.count);
        same(na,nb); same(ca,cb); same(va,vb); ref.subset(trace);
        trace={};
        auto ea=reference::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
        trace={};
        auto eb=extra::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
        same(ea,eb);
        for(auto variant : {paired::f4Slopes,serial::f4Slopes}) {
            trace={}; nb=n; cb=v3(0); vb=.83f;
            phase=variant==paired::f4Slopes ? Pairs : Serial;
            variant(s,p,nb,cb,fp,dist,vb,g,tex,smp,table,sizes);
            same(na,nb); same(ca,cb); same(va,vb); ref.check(trace);
        }
        trace={};
        auto u=reference::night_scene(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
        ref=trace;trace={};
        auto v=trial::night_scene(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
        phase=NightScene; same(u,v);ref.subset(trace);nightSkips+=trace.count<ref.count;
        if(p.y>SNOW_START) ++high;
        else if(std::abs(p.x-30.f+150.f)<584.f && std::abs(p.z-20.f)<1792.f && p.y>20.f) ++airport;
        else ++low;
        trace={};
        widths=0;
        auto a=reference::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
        ref=trace;trace={};
        auto b=trial::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
        phase=Hills; same(a,b);ref.subset(trace);hillSkips+=trace.count<ref.count;
        assert(widths==2);
        trace={};
        auto blend=extra::f4BlendHills(dist,s,g,tex,smp,tex,tex,0,table,table,sizes);
        assert(widths==3);
        float w=smoothstep(3290.f,5180.f,dist);
        auto nearColor=v4(ca,1.f);
        phase=Blend; same(mix(nearColor,a,w),mix(nearColor,blend,w));
        if(trace.count==0) {assert(w==0.f);++blends;}
        ref.subset(trace);
        float3 ray=normalize(v3(.7f,randf()-.4f,.2f));
        float d=i%2?dist:0.f;
        float3 start=p-(d*ray);
        trace={};
        auto ra=reference::terrainReturn(start,ray,d,(i/3)%2,g,tex,smp,height,ridge);
        ref=trace;trace={};
        auto rb=trial::terrainReturn(start,ray,d,(i/3)%2,g,tex,smp,height,ridge);
        assert(ref.reads==20 && trace.reads==20);
        phase=Control; same(ra,rb);
#ifndef PROBE
        ref.check(trace);
#endif
        trace={};
        auto ga=reference::terrainReturn(start,ray,d,false,g,tex,smp,height,ridge);
        ref=trace;trace={};
        auto gb=glass::f4GlassReturn(start,ray,d,false,g,tex,smp,height,ridge);
        phase=Glass; same(ga,gb);
#ifndef PROBE
        ref.check(trace);
#endif
        trace={};
        auto cross=glass::f4GlassBed(p.xz,height);
        if(trace.reads==12) ++fast;
        else if(trace.reads==16) ++partial;
        else { assert(trace.reads==20); ++fallback; }
        float2 step={16,0};
        phase=Shore;
        float baselineH=bed(p.xz,height);
        same(float(cross.h<.2f),float(baselineH<.2f));
        same(float(cross.h>.2f && cross.h<90.f),float(baselineH>.2f && baselineH<90.f));
        phase=Center; same(cross.h,bed(p.xz,height));
        phase=Gradient; same(cross.dx,bed(p.xz+step,height)-bed(p.xz-step,height));
        same(cross.dz,bed(p.xz+step.yx,height)-bed(p.xz-step.yx,height));
    }
    assert(fast>0 && partial>0 && fallback>0);
#ifndef PROBE
    assert(low && airport && high && slopeSkips && hillSkips && nightSkips);
    std::printf("PASS slope/hills/night reduced UV sets %d/%d/%d, extended blend helper zero exits %d, max omitted slope samples primary/extended %d/%d, night low/airport/high %d/%d/%d\n",
        slopeSkips,hillSkips,nightSkips,blends,endpoints,extendedMax,low,airport,high);
#endif
    phase=Epoch;
    // Repeat a single cell through changes to every source, including undo.
    // Check the strict 0.2 m and 90 m transitions with constant-height texels.
    const float thresholds[] = {0.2f,90.f,970.f,1340.f,1600.f,1860.f};
    const int epochs[] = {1,2,3,2,1};
    int changes=0;
    for(int i=0;i<18;i++) {
        const float h=edge(thresholds[i/3],i%3);
        for(unsigned gen:epochs) {
            Globals g={};
            g.sun={.4f,.02f,.7f,gen==3 ? 0.f : .24f};
            g.eye={2,5,9,0}; g.climate.x=gen*.125f; g.ridges=true;
            Tex tex={256,gen}, ridge={1024,gen+7}, height={3073,gen,true,h};
            float3 p=v3(2160.125f,23.f,-2430.75f), ray=v3(0,1,0);
            trace={};
            auto old=reference::terrainReturn(p,ray,18.f,false,g,tex,smp,height,ridge);
            auto now=glass::f4GlassReturn(p,ray,18.f,false,g,tex,smp,height,ridge);
            auto regular=trial::terrainReturn(p,ray,18.f,false,g,tex,smp,height,ridge);
            same(old,now); same(old,regular);
            // Changing terrain and noise use the same xz as the preceding query.
            height.flat=false;
            auto newSurface=reference::terrainReturn(p,ray,18.f,false,g,tex,smp,height,ridge);
            auto newGlass=glass::f4GlassReturn(p,ray,18.f,false,g,tex,smp,height,ridge);
            same(newSurface,newGlass);
            ++changes;
        }
    }
    int active=deltas-diff[Pairs]-diff[Serial]-diff[Extended]-diff[Blend];
    std::printf("primary and independent glass FP differences=%d\n",active);
    std::printf("FP deltas by component");
    for(int k=0;k<Count;k++) std::printf(" %s=%d",labels[k],diff[k]);
    std::printf("\n");
    std::printf("CPU glass samples=%d reads 12/16/20=%d/%d/%d, local epochs 1/2/3/2/1=%d, fp32 deltas=%d\n",N,fast,partial,fallback,changes,deltas);
}
