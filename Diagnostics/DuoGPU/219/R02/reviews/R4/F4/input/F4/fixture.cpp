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
    uint64_t addresses[24];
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
using std::floor;
float2 floor(float2 v) { return {std::floor(v.x),std::floor(v.y)}; }
float3 floor(float3 v) { return {std::floor(v.x),std::floor(v.y),std::floor(v.z)}; }
template<typename T> T fract(T v) { return v-floor(v); }
float2 abs(float2 v) { return {std::abs(v.x),std::abs(v.y)}; }
float sign(float x) {return (x>0.f)-(x<0.f);}
float2 max(float2 a,float2 b){return {std::max(a.x,b.x),std::max(a.y,b.y)};}
bool any(int2 x) { return x.x || x.y; }
uint2 as_uint2(float2 v) {return __builtin_convertvector(v,uint2);}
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
    unsigned sideH=0;
    bool sloped=false;
    int px=0, pz=0;
    int forced=-1;
    unsigned get_width(int=0) const { return side; }
    unsigned get_height(int=0) const { return sideH?sideH:side; }
    float4 sample(sampler, float2 uv, level) const {
        assert(std::isfinite(uv.x) && std::isfinite(uv.y));
        uint64_t key = (uint64_t(bits(uv.x))<<32)|bits(uv.y);
        trace.append(key ^ epoch);
        if(forced>=0) return {float(forced),float(forced),0,1};
        uint32_t h = scramble(bits(uv.x) ^ scramble(bits(uv.y)) ^ epoch);
        return {unit(h), unit(h>>16), 0, 1};
    }
    float4 read(uint2 uv, int mip) const {
        assert(uv.x<side && uv.y<get_height() && mip==0 && trace.reads<24);
        trace.addresses[trace.reads++]=(uint64_t(uv.x)<<32)|uv.y;
        float h=flat ? value : unit(scramble((uv.x+uv.y*side)^epoch))*2230.f - 186.f;
        if(sloped) {
            int dx=int(uv.x)-px, dz=int(uv.y)-pz;
            h=(dx<0 || dx>1 || dz<0 || dz>1) ? value + 127.f*dx - 85.f*dz : value;
        }
        return {h,0,0,1};
    }
};
} // namespace metal

using namespace metal;
using Tex=texture2d<float,access::sample>;
// Synthetic street table plus a sparse 128x128 pavement mask in this snapshot.
struct type_15 {
    float3 pos; bool visible;
    uint32_t tile=0,lo=0,hi=0;
    unsigned base=610000u;
    mutable int maskReads=0;
    float4 operator[](unsigned i) const {
        if(i>=base) {
            assert(i-base<16384u); ++maskReads;
            if(i-base==tile) return {0,0,float(lo),float(hi)};
            return {0,0,0,0};
        }
        if(i<600000) return {600000,visible?1.f:0.f,0,0};
        if(i==600000) return {pos.x+1.f,pos.y,pos.z,1};
        if(i==600001) return {4,15,7,0};
        assert(i==600002);return {0,0,0,1};
    }
};
struct type_20 {unsigned inner[10];};
struct _mslBufferSizes {};
struct Globals {
    float4 origin,eye,sun,climate,canopy_origin,parallel_field;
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
float gear_contact(float3 p,const Globals&) {return .8f+p.y*.000001f;}
float3 field_light(float2 q,float fp,const Globals&) {return v3(q.x,q.y,fp)*.00001f;}
float3 fog(float3 c,float3 p,const Globals&,Tex,sampler,Tex,Tex) {return c+p*.000001f;}
float4 tonemap(float3 c) {return v4(c,1.f);}

// @MSL@

static float randf() { static uint32_t r=519; r=scramble(r+1); return unit(r); }
static float edge(float x,int k) {
    return k%3==0 ? x : std::nextafter(x,k%3==1 ? 1.0e20f : -1.0e20f);
}

static int mismatches=0;
static int delta(float a,float b) {
    return bits(a)!=bits(b) || (bits(a)&0x7f800000u)==0x7f800000u;
}
static int delta(float3 a,float3 b) {return delta(a.x,b.x)+delta(a.y,b.y)+delta(a.z,b.z);}
static int delta(float4 a,float4 b) {return delta(a.xyz,b.xyz)+delta(a.w,b.w);}
static int delta(Bounce a,Bounce b) {return delta(a.rgb,b.rgb)+delta(a.d,b.d)+delta(a.weight,b.weight);}
