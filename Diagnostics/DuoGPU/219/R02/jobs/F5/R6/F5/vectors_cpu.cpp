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
// @GLASS
void emit(int route,float3 p,float3 n,float3 incoming,float dist,float2 delta_5,float2 chop){
    Globals g={};g.optics.x=1;g.origin.xyz=float3{1,2,-1};g.eye.xyz=(p-g.origin.xyz)-incoming;
    Tex noise_tex{},height_tex{},twilight_map{},ridge_mask{};
    AS nativeVehicle{},nativeScene{},nativeRelief{};
    Samp repeat_samp{};_mslBufferSizes _buffer_sizes{};
    type_15 vehicleColors{},surfaceColors{};
    if(route==0){
        float3 p_41=p,n_11=n,_e165={};float fp_5=.1f;
        // @FACADE
    }else if(route==1){
        struct {float3 p;}s_22={p-g.origin.xyz};
        float3 p_72=p,n_27=n;
        float window_1=1,light_5=.4f,vis_3=1,footprint_1=.1f;
        // @PANE
    }else{
        struct {float3 p;}s_9={p-g.origin.xyz};
        float dist_17=dist;float3 v_39=-metal::normalize(incoming);
        // @SEA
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
int main(){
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
