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
#include <cassert>
int fault,calls;
bool observedWater;
float3 pt,dir;
float sat(float a){return std::clamp(a,0.f,1.f);}
float3 window_sky(float3,float3,float,const Globals&,Tex,Samp,Tex){return float3(0);}
Bounce scene_ray(float3 p,float3 r,float,float,bool water,const Globals&,Tex,Samp,Tex,Tex,
                 const type_15&,AS,AS,const type_15&,AS,Tex,const _mslBufferSizes&){
    ++calls;pt=p;dir=r;observedWater=water;return {};
}
metal::float3 city_reflection(
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5f) || (_e25 > 0.5f)) || (dist_15 >= 3200.0f)) {
        return background;
    }
    metal::float3 o_3 = p_30 + ((fault==1?n_8:(fault==2?-(((metal::dot(n_8, ray_6) > 0.0f) ? n_8 : -(n_8))):(fault==5?((metal::dot(n_8, ray_6) >= 0.0f) ? n_8 : -(n_8)):((metal::dot(n_8, ray_6) > 0.0f) ? n_8 : -(n_8))))) * 0.11f);
    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0f - metal::smoothstep(2350.0f, 3200.0f, dist_15)));
}
void emit(int route,float3 p,float3 n,float3 incoming,float dist,float2 delta_5,float2 chop){
    Globals g={};g.optics.x=1;g.origin.xyz=float3{1,2,-1};g.eye.xyz=(p-g.origin.xyz)-incoming;
    Tex noise_tex{},height_tex{},twilight_map{},ridge_mask{};
    AS nativeVehicle{},nativeScene{},nativeRelief{};
    Samp repeat_samp{};_mslBufferSizes _buffer_sizes{};
    type_15 vehicleColors{},surfaceColors{};
    if(route==0){
        float3 p_41=p,n_11=n,_e165={};float fp_5=.1f;
        metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
metal::float3 _e166 = city_reflection(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    }else if(route==1){
        struct {float3 p;}s_22={p-g.origin.xyz};
        float3 p_72=p,n_27=n;
        float window_1=1,light_5=.4f,vis_3=1,footprint_1=.1f;
        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
}
    }else{
        struct {float3 p;}s_9={p-g.origin.xyz};
        float dist_17=dist;float3 v_39=-metal::normalize(incoming);
        float _e1043 = g.optics.x;
    if ((_e1043 > 0.5f) && (dist_17 < 3900.0f)) {
        metal::float2 slopeRT = metal::mix((delta_5 * 0.44f) + (chop * 0.16f), chop, metal::smoothstep(62.0f, 240.0f, dist_17));
        if(fault==3)slopeRT=metal::make2(0.0f);
 metal::float3 rayRT = metal::reflect(-(v_39), metal::normalize(metal::make3(slopeRT.x, 1.0f, slopeRT.y)));
        metal::float4 _e1067 = g.origin;
        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::make3(0.0f, (fault==4?-0.035f:0.035f), 0.0f), rayRT, dist_17 * 0.001f, dist_17, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
}
    }
}
// High precision scalar reference, independently normalized.
using D=double __attribute__((ext_vector_type(3)));
D widen(float3 a){return {a.x,a.y,a.z};}
double inner(D a,D b){return a.x*b.x+a.y*b.y+a.z*b.z;}
D normalized(D v){return v/std::sqrt(inner(v,v));}
bool near3(float3 got,D expected){
    for(int k=0;k<3;k++)if(!(std::abs(got[k]-expected[k])<.000001))return false;
    return true;
}
// Direct city_reflection inputs avoid losing the tiny component in camera subtraction.
// Axis cases and the products by 1/2 in the cancellation example are exact.
void grazing(){
    Globals g={};g.optics.x=1;
    int plus=0,minus=0,exact=0,ge=0,wideWrong=0;
    auto test=[&](float3 n,float3 r,float expected){
        volatile float xy=n.x*r.x+n.y*r.y;
        float dot=xy+n.z*r.z;
        assert(dot==expected);
        plus+=dot>0;minus+=dot<0;exact+=dot==0;
        wideWrong+=(inner(widen(n),widen(r))>0)!=(dot>0);
        float3 start=(dot>0?n:-n)*.11f;
        for(int mode:{0,5}){
            calls=0;fault=mode;
            city_reflection(float3(0),n,r,.25f,float3(0),g,Tex{},Samp{},Tex{},Tex{},
                            type_15{},AS{},AS{},type_15{},AS{},Tex{},_mslBufferSizes{});
            assert(calls==1 && !observedWater);
            bool ok=true;
            for(int j=0;j<3;++j){assert(dir[j]==r[j]);ok&=pt[j]==start[j];}
            assert(ok==(mode==0 || dot!=0));ge+=!ok;
        }
    };
    for(float x:{-1.e-7f,-0x1p-126f,-0.f,0.f,0x1p-126f,1.e-7f}){
        test(float3{1,0,0},float3{x,.6f,.8f},x);
        test(float3{0,0,-1},float3{.8f,.6f,-x},x);
    }
    // Half products cancel after the middle add rounds away a positive term.
    test(float3{.70710677f,1.e-8f,.70710677f},float3{.5f,.70710677f,-.5f},0);
    assert(plus==4 && minus==4 && exact==5 && ge==5 && wideWrong==1);
    std::printf("direct grazing float + / - / zero=%d/%d/%d minNormal=0x1p-126 doubleSignWrong=%d >= mutant caught=%d\n",
                plus,minus,exact,wideWrong,ge);
}
int main(){
    grazing();
    int count[3]={},positive=0,negative=0,tangent=0,detected[5]={},near=0,mid=0,far=0;
    float3 points[]={{0,0,0},{1,-2,4}};
    float3 normals[]={{1,0,0},{0,1,0},{0,0,-1},{.6f,0,.8f},{-.48f,.6f,.64f}};
    float3 eyes[]={{1,0,0},{-1,0,0},{0,0,1},{0,0,-1},{0,1,0},{0,-1,0},{2,-3,-4},{-2,3,4}};
    for(int k:{0,1})for(auto p:points)for(auto n:normals)for(auto incoming:eyes){
        D v=normalized(widen(incoming)),normal=widen(n);
        D ray=v-2.*inner(v,normal)*normal;
        double sign=inner(ray,normal);
        positive+=sign>0;negative+=sign<0;tangent+=sign==0;
        D start=widen(p)+(sign>0?.11:-.11)*normal;
        for(fault=0;fault<=2;fault++){
            calls=0;emit(k,p,n,incoming,300,float2(0),float2(0));
            assert(calls==1 && !observedWater && near3(dir,ray));
            bool ok=near3(pt,start);
            if(!fault){assert(ok);count[k]++;}
            else {assert(ok==(fault==1 && sign>0));detected[fault]+=!ok;}
        }
    }
    const float2 delta[]={{.51f,-.24f},{-.12f,.39f}},chops[]={{-.18f,.08f},{.19f,-.41f}};
    for(auto p:points)for(float dist:{30.f,62.f,63.f,151.f,239.f,240.f,400.f})
    for(auto d:delta)for(auto c:chops)for(float x:{-.7f,.4f}){
        float3 incoming={x,-.38f,.35f};
        double a=std::clamp((dist-62.)/178.,0.,1.);
        double blend=a*a*(3.-2.*a);
        auto axis=[&](int j){return (1.-blend)*(.44*d[j]+.16*c[j])+blend*c[j];};
        D n=normalized(D{axis(0),1.,axis(1)}),v=normalized(widen(incoming));
        D ray=v-2.*inner(v,n)*n, start=widen(p)+D{0,.035,0};
        near+=dist<=62;mid+=dist>62 && dist<240;far+=dist>=240;
        for(int f:{0,3,4}){
            fault=f;calls=0;emit(2,p,float3(0),incoming,dist,d,c);
            assert(calls==1 && observedWater);
            bool origin=near3(pt,start),direction=near3(dir,ray);
            assert(origin==(f!=4) && direction==(f!=3));
            if(!f)++count[2];else detected[f]+=!origin||!direction;
        }
    }
    assert(positive && negative && tangent && near && mid && far);
    std::printf("signed origins and rays facade/pane/sea=%d/%d/%d dot(+/-/0)=%d/%d/%d near/mid/far=%d/%d/%d mismatches=0 mutants caught alwaysPositive=%d flipGlass=%d zeroSlope=%d flipSea=%d\n",count[0],count[1],count[2],positive,negative,tangent,near,mid,far,detected[1],detected[2],detected[3],detected[4]);
}
