// CPU-only shim. check.py inserts the frozen/generated functions at the marker.
// No Apple APIs, assets, GPU, device, timers or shader binaries.
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
using uint = unsigned;
static const char* current = "init";
#define REQUIRE(cond) do { if (!(cond)) { fprintf(stderr,"%s failed %s at %d\n",current,#cond,__LINE__); exit(1); } } while(0)
#define LOOP_IS_BOUNDED { volatile bool stop = false; if(stop) break; }

namespace metal {
using float2 = float __attribute__((ext_vector_type(2)));
using float3 = float __attribute__((ext_vector_type(3)));
using float4 = float __attribute__((ext_vector_type(4)));
using int2 = int __attribute__((ext_vector_type(2)));
using int3 = int __attribute__((ext_vector_type(3)));
float2 v2(float v){return {v,v};}
float2 v2(float x,float y){return {x,y};}
float3 v3(float v){return {v,v,v};}
float3 v3(float x,float y,float z){return {x,y,z};}
float3 v3(float2 v,float z){return {v.x,v.y,z};}
float3 v3(float x,float2 v){return {x,v.x,v.y};}
float4 v4(float v){return {v,v,v,v};}
float4 v4(float3 v,float w){return {v.x,v.y,v.z,w};}
float min(float a,float b){return fminf(a,b);}
float max(float a,float b){return fmaxf(a,b);}
float3 min(float3 a,float3 b){return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
float3 max(float3 a,float3 b){return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
float abs(float a){return fabsf(a);}
float2 abs(float2 a){return {abs(a.x),abs(a.y)};}
float3 abs(float3 a){return {abs(a.x),abs(a.y),abs(a.z)};}
float2 fract(float2 a){return a-float2{floorf(a.x),floorf(a.y)};}
float dot(float2 a,float2 b){return a.x*b.x+a.y*b.y;}
float dot(float3 a,float3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
template<class T> float length(T a){return sqrtf(dot(a,a));}
float3 normalize(float3 a){return a/length(a);}
float3 reflect(float3 r,float3 n){return r-2.f*dot(r,n)*n;}
float pow(float a,float b){return powf(a,b);}
float cos(float a){return cosf(a);}
float sin(float a){return sinf(a);}
float exp(float a){return expf(a);}
float clamp(float a,float l,float h){return min(h,max(l,a));}
float smoothstep(float l,float h,float a){float t=clamp((a-l)/(h-l),0,1);return t*t*(3.f-2.f*t);}
float2 smoothstep(float2 l,float2 h,float2 a){return {smoothstep(l.x,h.x,a.x),smoothstep(l.y,h.y,a.y)};}
template<class T> T mix(T a,T b,float x){return a+(b-a)*x;}
float2 select(float2 a,float2 b,int2 m){return m?b:a;}
float3 select(float3 a,float3 b,int3 m){return m?b:a;}
struct float3x3 {
    float3 c0,c1,c2;
    float3x3(float3 a,float3 b,float3 c):c0(a),c1(b),c2(c){}
    float3 operator*(float3 x) const {return c0*x.x+c1*x.y+c2*x.z;}
};
float3x3 transpose(float3x3 a) {
    return {float3{a.c0.x,a.c1.x,a.c2.x},float3{a.c0.y,a.c1.y,a.c2.y},float3{a.c0.z,a.c1.z,a.c2.z}};
}
enum class access {sample};
template<class T,access A> struct texture2d {};
struct sampler {};
}
using metal::float2;
using metal::float3;
using metal::float4;
using Texture=metal::texture2d<float,metal::access::sample>;
struct Globals {
    float4 eye{},origin{},sun{.21f,.34f,.73f,1},flap{},tail{},seat{},power{},optics{1,0,0,0};
    float4 canopy_origin{},climate{},atmosphere{};
    float4 body[3]={{1,0,0,0},{0,1,0,0},{0,0,1,0}};
};
struct Bounce {float d;char pad[12];float3 rgb;float weight;};
struct CityHit {float d;char pad[12];float3 face;float4 color;};
using type_15=float4[128];
struct _mslBufferSizes {};
struct Pick {int kind=5,id=-1;float d=12600;};
struct Record {int kind;float3 origin,dir;float lo,hi;int id;float d;};
struct Log {
    Pick final{},pick{};
    float4 material{};
    float3 normal{},color{};
    Bounce bounce{};
    int queries=0,shades=0,airReads=0,tagReads=0,cityReads=0,decodes=0,airId=-1,cityId=-1,skies=0,landId=-1;
    Record calls[12]{};
};
static Log trace;
static void note(int kind,int id,float d,float4 material,float3 n) {
    trace.final={kind,id,d};trace.shades++;trace.material=material;trace.normal=n;
}
struct Triangle {float d;int id;};
struct Fixture {
    Globals g{};
    float3 pos{0,0,0},dir{0,0,1},normal{1,0,0},sky{.71f,.43f,.29f};
    type_15 city{},air{};
    Triangle walls[8]{},land{0,-1},parts[3]={{0,-1},{0,-1},{0,-1}};
    int count=0;
    bool firstCandidate=false;
    Fixture() {
        g.eye.z=-130.f;
        g.atmosphere.x=2600.f;
        g.climate.x=.55f;
        for(int i=0;i<3;++i){air[2*i]={-20,-20,-20,1};air[2*i+1]={20,20,20,1};}
        for(int i=0;i<96;++i) {
            city[i]={.03f*i,.22f,.51f,float(((i%7+2)<<16)|0x8080)};
            air[i+18]={.1f,.04f*i,.38f,float((2<<16)|0x80c8)};
        }
    }
    void wall(float d,int id){REQUIRE(count<8);walls[count++]={d,id};}
};
static Fixture f;
namespace metal::raytracing {
struct primitive_acceleration_structure {int kind;};
struct triangle_data {};
enum class geometry_type {triangle};
enum class forced_opacity {non_opaque};
enum class intersection_type {none,triangle};
struct ray {float3 origin,direction;float min_distance,max_distance;};
struct Result {intersection_type type;float distance;uint primitive_id;};
static bool inRange(ray r,Triangle t){return t.id>=0 && t.d>=r.min_distance && t.d<=r.max_distance;}
static void record(int k,ray r,Triangle t) {
    REQUIRE(trace.queries<12);
    trace.calls[trace.queries++]={k,r.origin,r.direction,r.min_distance,r.max_distance,t.id,t.d};
}
template<class T> struct intersector {
    void accept_any_intersection(bool){}
    Result intersect(ray r,primitive_acceleration_structure as) {
        Triangle t={0,-1};
        int k=as.kind;
        if (k==3) {
            // Feed the opaque hardware simulation the first closest tie.
            for (int i=0;i<f.count;++i) if(inRange(r,f.walls[i]) && (t.id<0||(!f.firstCandidate&&f.walls[i].d<t.d))) t=f.walls[i];
        } else if(k==4) {
            if(inRange(r,f.land)) t=f.land;
            trace.landId=t.id;
        } else {
            k=int(roundf(r.origin.x/64.f));
            REQUIRE(k>=0 && k<3);
            if (inRange(r,f.parts[k])) t=f.parts[k];
        }
        record(k,r,t);
        return {t.id<0?intersection_type::none:intersection_type::triangle,t.d,uint(t.id)};
    }
};
struct intersection_params {
    void assume_geometry_type(geometry_type){}
    void force_opacity(forced_opacity){}
};
template<class T> struct intersection_query {
    ray r;int i;
    void reset(ray q,primitive_acceleration_structure,intersection_params) {
        r=q;i=-1;record(6,r,{0,-1});
    }
    bool next(){while(++i<f.count)if(inRange(r,f.walls[i]))return true;return false;}
    float get_candidate_triangle_distance(){return f.walls[i].d;}
    uint get_candidate_primitive_id(){return uint(f.walls[i].id);}
};
}
static bool sunset(const Globals& g){return g.sun.w==0;}
static float3 sunColor(const Globals& g){return g.sun.xyz*g.sun.w;}
static float3 horizon(const Globals& g){return float3{.37f,.44f,.68f}+g.sun.xyz*.1f;}
static float3 sky_from(float3 p,float3 dir,const Globals& g,Texture,metal::sampler,Texture) {
    trace.skies++;
    return horizon(g)+dir*.05f+p*.0001f;
}
static Bounce terrainReturn(float3 p,float3 r,float d,bool water,const Globals&,Texture,metal::sampler,Texture,Texture) {
    float3 rgb=(p+r*d)*.0001f+float3{.23f,.14f,.09f};
    note(4,trace.landId,d,metal::v4(rgb,float(water)),{});
    return {d,{},rgb,1.f-metal::smoothstep(8200.f,12600.f,d)};
}

/* SELECTED MSL */

static bool same(float3 a,float3 b){return a.x==b.x&&a.y==b.y&&a.z==b.z;}
static bool same(Pick a,Pick b){return a.kind==b.kind&&a.id==b.id&&a.d==b.d;}
static Log run(int mode) {
    trace=Log{};
    auto entry=mode==0?a_entry:(mode==1?gs_entry:g_entry);
    trace.color=entry(f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
    return trace;
}
static void compare(const Log& a,const Log& b){
    REQUIRE(a.queries==b.queries);
    for(int i=0;i<a.queries;i++){
        auto x=a.calls[i],y=b.calls[i];
        REQUIRE(x.kind==y.kind&&same(x.origin,y.origin)&&same(x.dir,y.dir));
        REQUIRE(x.lo==y.lo&&x.hi==y.hi&&x.id==y.id&&x.d==y.d);
    }
    REQUIRE(same(a.final,b.final));
    REQUIRE(same(a.material.xyz,b.material.xyz)&&a.material.w==b.material.w&&same(a.normal,b.normal));
    REQUIRE(a.bounce.d==b.bounce.d&&same(a.bounce.rgb,b.bounce.rgb)&&a.bounce.weight==b.bounce.weight);
    REQUIRE(same(a.color,b.color));
}
static int n=0;
static Log check(const char* name,int kind=-1,int id=-1) {
    current=name;
    Log a=run(0),gs=run(1),g=run(2);
    compare(a,gs);compare(a,g);
    REQUIRE(a.shades==gs.shades&&a.decodes==gs.decodes&&a.skies==gs.skies);
    if(kind>=0) REQUIRE(a.final.kind==kind&&a.final.id==id);
    REQUIRE(same(g.pick,a.final));
    REQUIRE(g.shades==(a.final.kind!=5));
    REQUIRE(g.airReads==(a.final.kind<3));
    REQUIRE(g.cityReads-g.tagReads==(a.final.kind==3) && g.tagReads<=1);
    REQUIRE(g.decodes==(a.final.kind<4));
    REQUIRE(g.skies<=(a.final.kind==3));
    if(kind>=0) printf("  %-27s kind=%d id=%d d=%.9g shaded=%d/%d/%d\n",name,kind,id,a.final.d,a.shades,gs.shades,g.shades);
    n++;
    return g;
}
static uint seed=219;
static uint roll(uint limit){seed=1664525u*seed+1013904223u;return (seed>>8)%limit;}
int main(){
    f=Fixture{};
    check("miss/sky",5);
    f.wall(20,9); f.wall(20,4); f.wall(20.001f,1); f.wall(20.003f,0);
    Log tie=check("coplanar-different-paint",3,4);
    REQUIRE(tie.calls[tie.queries-2].kind==6);
    REQUIRE(tie.calls[tie.queries-2].lo==20.f-.002f && tie.calls[tie.queries-2].hi==20.f+.002f);
    f.city[9]=f.city[4];
    check("same-paint-lower-id",3,4);
    f.wall(nextafterf(20.f,0.f),11);
    check("thin-nearer-higher-id",3,11);
    f.city[11].w=0; f.land={25.f,8};
    check("invalid-nearest-no-retry",4,8);
    f=Fixture{};f.firstCandidate=true;
    f.wall(20,9); f.wall(20.f-.002f,11);f.wall(20.f+.002f,3);
    Log edge=check("candidate-at-near-edge",3,11);
    REQUIRE(edge.calls[edge.queries-2].lo==f.walls[1].d);
    f.walls[1].d=nextafterf(20.f-.002f,0.f);
    check("candidate-outside-edge",3,9);
    f=Fixture{}; f.wall(6,7); f.land={6.0008f,50};
    check("exact-six",3,7);
    f.walls[0].d=nextafterf(6.f,7.f);
    Log shortRay=check("expanded-6-to-6.001",4,50);
    REQUIRE(shortRay.calls[shortRay.queries-1].hi==6.f+.001f);
    f.walls[0].d=6.001f; f.land.d=6.001f;
    check("terrain-tie",4,50);
    f.dir={0,.78f,.62577951f};
    check("ray-y-limit",4,50);
    f.dir.y=nextafterf(.78f,1.f);
    check("ray-y-above-limit",3,7);
    f=Fixture{}; f.wall(8.f,14); f.parts[0]={8,2}; f.parts[1]={8,3}; f.parts[2]={8,4};
    f.g.tail={.11f,-.28f,.5f,-.6f};
    check("air-part-and-city-ties",2,4);
    f.parts[1].d=7.999f;
    check("rotating-tail-wins",1,3);
    f.walls[0].d=7.8f;
    check("air-behind-window",3,14);
    f.land={7.1f,83};
    check("terrain-over-air-and-city",4,83);
    f.g.flap.w=1; f.parts[0].d=6.6f; f.pos.x=1.035f; f.g.power.z=.8f;
    check("air-window-engine",0,2);
    f.g.seat.z=-6;f.parts[0].d=7.05f;
    check("arc49-engine",0,2);
    f.g.canopy_origin.z=1;
    check("air-suppressed",4,83);
    f=Fixture{};f.wall(24,6);f.wall(17,15);f.dir={0,0,1};
    Log before=check("offscreen-grazing-dot-zero",3,15);
    REQUIRE(before.calls[0].origin.x==-.11f);
    f.dir.x=1e-7f;
    REQUIRE(check("grazing-positive",3,15).calls[0].origin.x==.11f);
    f.count=1;
    check("demolish-reveal-rear",3,6);
    f.wall(18,15);f.city[15].x=.93f;
    Log rebuilt=check("rebuild-reused-id",3,15);
    REQUIRE(!same(before.color,rebuilt.color));
    f.city[15].x=.02f;
    REQUIRE(!same(rebuilt.color,check("material-only",3,15).color));
    f.g.optics.x=0; REQUIRE(check("rt-off",5).queries==0);
    f.g.optics.x=1; f.g.origin.w=1; REQUIRE(check("mirror-bypass",5).queries==0);
    f.g.origin.w=0; f.g.eye.z=-3200; REQUIRE(check("far-bypass",5).queries==0);
    f.g.eye.z=-2500; f.walls[0].d=500; f.count=1;
    check("strict-city-limit",5);
    f.walls[0].d=475.f;
    Log fade=check("extinction-and-background",3,6);
    REQUIRE(fade.bounce.weight>0.f&&fade.bounce.weight<1.f&&!same(fade.color,fade.bounce.rgb)&&!same(fade.color,f.sky));
    f=Fixture{}; f.wall(.11f,0); f.wall(.1101f,1);
    check("near-wall-bias",3,0);
    f.city[0].w=.5f; check("validity-exact-half",3,0);
    f.city[0].w=nextafterf(.5f,0.f); check("validity-below-half",5);
    f=Fixture{}; f.parts[0]={10,8}; f.wall(9.999f,12);
    Log clipped=check("coplanar-clip-air-limit",3,12);
    REQUIRE(clipped.calls[clipped.queries-2].hi==10.f);
    f.g.eye.z=-200;f.wall(9.999f,3);f.city[3]=f.city[12];
    check("same-color-neighbor-switch",3,3);
    f=Fixture{}; f.parts[0]={10,8};
    f.g.body[0]={0,1,0,0}; f.g.body[1]={-1,0,0,0};
    check("banked-body",0,8);
    f.parts[2]={9,4}; f.g.tail={.2f,.3f,.5f,-.6f};
    check("banked-moving-tail",2,4);
    f=Fixture{}; f.land={12000.f,45};
    check("far-terrain-fade",4,45);
    f.land={12601.f,42};check("terrain-beyond-cap",5);
    int fixed=n;
    for(int i=0;i<4096;i++){
        f=Fixture{};
        f.dir=metal::normalize(float3{.001f*int(roll(9)),.002f*(int(roll(1000))-500),1});
        f.g.eye.z=-float(roll(3220));f.g.flap.w=float(roll(8)==0);f.g.canopy_origin.z=float(roll(5)==0);
        f.g.sun.w=roll(7)?1.f:0.f;f.g.seat.z=roll(2)?-6.f:0.f;
        f.g.tail={.01f*roll(25),-.01f*roll(17),.6f,.12f};
        f.g.atmosphere.x=roll(5)?float(roll(8000)):0.f;
        for(int k=0;k<3;k++)if(roll(2)) f.parts[k]={.035f+roll(1500)*.01f,int(roll(90))};
        float d=roll(2)?6.f+float(roll(11))*.0001f:roll(11500)*.1f;
        if(roll(5))f.wall(d,int(roll(90)));
        if(roll(3))f.wall(d,int(roll(90)));
        if(roll(2))f.wall(d+.001f,int(roll(90)));
        if(roll(6)==0&&f.count)f.city[f.walls[0].id].w=0;
        if(roll(3))f.land={roll(2)?6.f+float(roll(11))*.0001f:6.f+roll(12600)*1.f,int(roll(500))};
        check("seeded");
    }
    printf("PASS %d named + %d seeded A/GS/G CPU replays\n",fixed,n-fixed);
}
