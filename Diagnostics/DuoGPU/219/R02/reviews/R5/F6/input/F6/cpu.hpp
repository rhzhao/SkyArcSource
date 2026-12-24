// Standalone scalar fixtures only. No Metal API, device access or image output.
// Clang vector swizzles and binary32, with both separate and contractible expressions.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
using uint = unsigned;
using F2 = float __attribute__((ext_vector_type(2)));
using F3 = float __attribute__((ext_vector_type(3)));
using F4 = float __attribute__((ext_vector_type(4)));
using U4 = uint __attribute__((ext_vector_type(4)));
struct Matrix {
    F4 col[4];
    F4 operator[](int i) const {return col[i];}
    F4 operator*(F4 v) const {return col[0]*v.x + col[1]*v.y + col[2]*v.z + col[3]*v.w;}
};
// Host model of packed_float3: no member swizzles, 12 bytes, lane indexing.
struct PackedF3 {
    float values[3];
    PackedF3() = default;
    PackedF3(F3 v):values{v.x,v.y,v.z} {}
    operator F3() const {return F3{values[0],values[1],values[2]};}
    float operator[](uint i) const {return values[i];}
    float& operator[](uint i) {return values[i];}
};
static_assert(sizeof(PackedF3)==12 && alignof(PackedF3)==4);
struct Surface { F4 clip; F3 p,n; F4 paint; PackedF3 local; float part; F2 occlusion; };
struct Globals {
    Matrix body;
    F4 eye, origin, sun, controls, flap, power, direction, flight, panel, engine, seat, page, system, pulse, aero, climate, optics, atmosphere;
    bool sunset;
};
struct Out {F4 v;};
struct CityHit {float d; F3 face; F4 color;};
struct MistPixel {F4 color; float z;};
struct Trace {
    uint n, words[256];
#if F6_ZERO || F6_LIFETIME || F6_ROUGH
    int used, kind[64];
    uint start[64];
#endif
    void put(float a) {if(n>=256) abort(); memcpy(words+n++,&a,4);}
    void put(F2 v){put(v.x);put(v.y);}
    void put(F3 v){put(v.x);put(v.y);put(v.z);}
    void put(F4 v){put(v.x);put(v.y);put(v.z);put(v.w);}
} events;
static int calls[32];
template<class... Args> void record(int k, Args... args) {
#if F6_ZERO || F6_LIFETIME || F6_ROUGH
    if(events.used>=64) abort();
    events.start[events.used]=events.n;
    events.kind[events.used++]=k;
#endif
    ++calls[k]; events.put(float(k)); (events.put(args),...);
}
float footprint;
struct QuadInputs {
    F3 points[4];
    int lane;
    int branch;
};
QuadInputs quad;
int flipped,degenerate,brightSky,closeHit,backHit,farHit,missHit;

struct Resource {
    int id;
    F4 sample(Resource sampler, F2 uv, float lod) const {
        record(1, float(id), float(sampler.id), uv, lod);
        return F4{0.36f+0.18f*uv.x,0.28f+0.17f*uv.y,0.53f,0.23f+0.07f*uv.y};
    }
};
namespace metal {
using float2=F2; using float3=F3; using float4=F4; using float4x4=Matrix; using uint4=U4;
F2 make2(float x,float y){return F2{x,y};}
F2 make2(float x){return F2{x,x};}
F3 make3(float x,float y,float z){return F3{x,y,z};}
F3 make3(float x){return F3{x,x,x};}
F3 make3(F3 v){return v;}
F3 make3(float x,F2 yz){return F3{x,yz.x,yz.y};}
F4 make4(F3 v,float w){return F4{v.x,v.y,v.z,w};}
U4 makeU4(uint a,uint b,uint c,uint d){return U4{a,b,c,d};}
Matrix transpose(Matrix m){Matrix q{};for(int i=0;i<4;i++)for(int j=0;j<4;j++)q.col[i][j]=m.col[j][i];return q;}
float min(float a,float b){return fminf(a,b);}
float max(float a,float b){return fmaxf(a,b);}
float clamp(float x,float a,float b){return max(a,min(x,b));}
float abs(float x){return fabsf(x);}
float sign(float x){return x>0?1:x<0?-1:0;}
float floor(float x){return floorf(x);}
float fract(float x){return x-floor(x);}
float sin(float x){return sinf(x);}
float cos(float x){return cosf(x);}
float asin(float x){return asinf(x);}
float pow(float x,float y){return powf(x,y);}
float exp(float x){return expf(x);}
float level(float x){return x;}
float dot(F2 a,F2 b){return a.x*b.x+a.y*b.y;}
float dot(F3 a,F3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
F3 cross(F3 a,F3 b){return a.yzx*b.zxy-a.zxy*b.yzx;}
template<class V> float length(V a){return sqrtf(dot(a,a));}
F3 normalize(F3 a){return a/length(a);}
F3 reflect(F3 a,F3 n){return a-2.f*dot(a,n)*n;}
F3 refract(F3 a,F3 n,float eta){
    float d=dot(a,n), k=1.f-eta*eta*(1.f-d*d);
    return k<0?make3(0):eta*a-(eta*d+sqrtf(k))*n;
}
template<class V> V mix(V a,V b,float t){return a+(b-a)*t;}
float smoothstep(float a,float b,float x){float u=clamp((x-a)/(b-a),0,1);return u*u*(3.f-2.f*u);}
F2 max(F2 a,F2 b){return F2{max(a.x,b.x),max(a.y,b.y)};}
F3 max(F3 a,F3 b){return F3{max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
F3 min(F3 a,F3 b){return F3{min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
F3 clamp(F3 a,F3 b,F3 c){return min(max(a,b),c);}
F3 pow(F3 a,F3 b){return F3{pow(a.x,b.x),pow(a.y,b.y),pow(a.z,b.z)};}
F2 sign(F2 x){return F2{sign(x.x),sign(x.y)};}
F2 abs(F2 x){return F2{abs(x.x),abs(x.y)};}
F2 floor(F2 x){return F2{floor(x.x),floor(x.y)};}
F2 fract(F2 x){return x-floor(x);}
F3 dfdx(F3 x){record(2,x);int first=quad.lane & 2;
    return quad.points[first+1]-quad.points[first];}
F3 dfdy(F3 x){record(3,x);int first=quad.lane & 1;
    if(quad.branch==1) ++flipped;
    if(quad.branch==2) ++degenerate;
    return quad.points[first+2]-quad.points[first];}
float fwidth(float x){record(4,x);return footprint;}
F2 fwidth(F2 x){record(5,x);return F2{footprint,0.83f*footprint};}
void discard_fragment(){record(6);throw 1;}
}
const float PI=3.1415927f, LOW=1660.f, HIGH=3760.f;
const F3 mint{0.055f,1.f,0.57f}, amber{1.f,0.452f,0.037f}, MOON{-0.48f,0.6f,-0.64f};
float noise(F2 a,Resource t,Resource s){
    record(7,a,float(t.id),float(s.id));return 0.5f+0.497f*sinf(a.x*1.23f+a.y*0.49f);
}
float fbm(F2 a,Resource t,Resource s){record(8,a);return noise(a,t,s);}
float fuselage_sun(F3 p,F3 n,float nl,const Globals&,Resource t,Resource s){record(9,p,n,nl,float(t.id),float(s.id));return 0.83f;}
float sun_visibility(F3 p,const Globals&,Resource t,Resource s){record(10,p,float(t.id),float(s.id));return 0.78f;}
float town_sun(F3 p,float h,const Globals&,Resource a,Resource b,Resource c,Resource d){record(11,p,h,float(a.id),float(b.id),float(c.id),float(d.id));return 0.89f;}
float district_shadow(F3 p,const Globals&,Resource a,Resource b){record(12,p,float(a.id),float(b.id));return 0.91f;}
F3 late_fill(const Globals&){return F3{0.8f,0.6f,0.9f};}
F3 sunColor(const Globals& g){return F3{1.05f,0.95f,0.7f}*g.sun.w;}
F3 skyBase(F3 r,const Globals&,Resource a,Resource b,Resource c){record(13,r,float(a.id),float(b.id),float(c.id));if(quad.lane==2){ ++brightSky; return F3{2.6f,1.3f,0.4f}+r*0.16f; }
    return 0.47f+r*0.2f;}
F2 marine_drift(const Globals& g){return g.eye.xz+0.33f;}
F3 night_air_reflection(F3 p,F3 n,F3 r,float rough,const Globals&,Resource a,Resource b,Resource c,Resource d,Resource e,Resource f,Resource h,Resource i){
    record(14,p,n,r,rough,float(a.id),float(b.id),float(c.id),float(d.id),float(e.id),float(f.id),float(h.id),float(i.id));
    return (0.41f+r*0.31f)*(1.f-rough);
}
MistPixel mist_volume(F3 v,float d,F2 uv,const Globals&,Resource t,Resource s){
    record(15,v,d,uv,float(t.id),float(s.id));return {F4{0.09f,0.1f,0.11f,0.21f},d};
}
float moon_strength(const Globals&){return 0.65f;}
F3 horizon(const Globals&){return F3{0.1f,0.2f,0.5f};}
F3 display(F2 q,float part,const Globals&,Resource a,Resource b,Resource c){record(16,q,part,float(a.id),float(b.id),float(c.id));return F3{0.4f,0.7f,0.5f};}
F3 standby(F2 q,bool right,const Globals&,Resource a,Resource b){record(17,q,float(right),float(a.id),float(b.id));return F3{0.5f,0.45f,0.3f};}
float deck_light(F3 p,const Globals&){record(18,p);return 0.52f;}
CityHit city_ray(F3 p,F3 r,float limit,const Globals&,Resource a,Resource b,Resource c){
    record(19,p,r,limit,float(a.id),float(b.id),float(c.id));
    float d=quad.lane==0?129.f:quad.lane==1?410.f:quad.lane==2?509.f:620.f;
    bool back=quad.lane==0 || quad.lane==2;
    closeHit+=d<410.f; farHit+=d>410.f && d<620.f; missHit+=d>=620.f;
    backHit+=back && d<620.f;
    return {d,F3{0,back?-1.f:1.f,0},F4{0.5f,0.2f,0.7f,49}};
}
float readout(F2 q,float v,int digits){record(20,q,v,float(digits));return fabsf(q.x)<1.f?0.21f:0.f;}
float label4_(F2 q,U4 glyph,Resource a,Resource b){
    record(21,q,float(glyph.x),float(glyph.y),float(glyph.z),float(glyph.w),float(a.id),float(b.id));return fabsf(q.y)<0.1f?0.7f:0.f;
}
float bed(F2 q,Resource h){record(22,q,float(h.id));return -1.f;}
float field(F3 q,const Globals&,Resource a,Resource b){record(23,q,float(a.id),float(b.id));return 0.83f;}
// Inputs span the three material families, mixed/interpolated finish tags,
// pilot and mirror cuts, cold and hot nozzles, and the full lighting matrix.
static uint seed=219;
static float r() {seed=1664525u*seed+1013904223u;return float(seed>>8)/16777216.f;}
static float sym() {return 2.f*r()-1.f;}
static int checked=0;
#if F6_ZERO || F6_LIFETIME || F6_ROUGH
#include "trial_trace.hpp"
#else
static bool verifyEvents(const char*,const Trace& a,const Trace& b) {
    return !memcmp(&a,&b,sizeof(Trace));
}
#endif
template<class A, class B> void compare(const char* label, int index, A original, B candidate) {
    events={};
    Out ref{}, got{};
    bool cutA=false, cutB=false;
    try {ref=original();} catch(int) {cutA=true;}
    const Trace before=events;
    events={};
    try {got=candidate();} catch(int) {cutB=true;}
    if (cutA!=cutB || !verifyEvents(label,before,events) || memcmp(&ref,&got,sizeof(Out))) {
        fprintf(stderr,"FAIL %s fixture %d, events %u/%u, cuts %d/%d, RGBa %a %a %a %a vs %a %a %a %a\n",
            label,index,before.n,events.n,cutA,cutB,ref.v.x,ref.v.y,ref.v.z,ref.v.w,got.v.x,got.v.y,got.v.z,got.v.w);
        exit(1);
    }
    ++checked;
}
