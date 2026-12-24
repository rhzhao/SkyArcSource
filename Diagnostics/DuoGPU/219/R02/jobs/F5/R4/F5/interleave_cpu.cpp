// JF5-R3-02 CPU-only cutout. No renderer calls. Origin, direction, reach and
// aircraft use the translated A kernels above. One terrain return per query.
#include <string>
#include <cassert>
struct Counts {
    int raw=0,fixed=0,moved=0,strict=0,tails=0,shore=0,sameLo=0,lowId=0,off=0;
    int boundary=0,reads=0,reference=0,probes=0,referenceT=0,boundChanges=0;
} stats;
float first=-1;
struct Winner {float d;int kind,id;};
struct Slice {
    std::string trail;
    std::vector<float> bounds;
    Winner result;
    bool fast=false,skip=false,tail=false,shore=false,onLo=false,tie=false;
    void terrain(float b){bounds.push_back(b);trail+='T';}
};
Slice candidate(const Globals& g,float3 p,float3 r,float dist,bool water,
                const type_15& vehicle,const type_15& surface,bool expanded){
    Slice s;
    logbook=Trace{};
    Bounce h={12600,{},float3(0),0};
    s.result={h.d,0,-1};
    if(g.optics.x<.5f)return s;
    if(g.canopy_origin.z<.5f){
        h=flying(p,r,h,g,vehicle,AS{},_mslBufferSizes{});
        s.trail.append(logbook.rays,'V');
        s.result={h.d,logbook.kind,logbook.id};
    }
    float reach=metal::mix(500.f,1100.f,1.f-metal::smoothstep(650.f,2450.f,dist));
    float limit=std::min(reach,h.d);
    bool slope=r.y<=.78f && (!water || r.y>0);
    auto terrain=[&](float b,float bias){
        s.terrain(b);
        return terrainD>=bias && terrainD<=std::max(b,bias+.001f);
    };
    auto visible=[&](){return !water || (p.y+(terrainD*r.y))>(p.y+.26f);};
    auto land=[&](){s.result={terrainD,3,11};};
    if(!water || std::abs(p.z)<7750.f){
        s.trail+='C';
        float d0=first>0?first:cityD;
        int id0=first>0?2:cityPrim;
        float upper=std::max(limit,.11f+.001f);
        if(d0>=.11f && d0<=upper){
            float lo=std::max(.11f,d0-.002f);
            s.fast=slope && d0>6.002f && lo>6 && d0<=limit;
            bool found=s.fast && terrain(d0,6);
            s.shore=found && !visible();
            s.onLo=found && terrainD==lo;
            if(found && !s.shore && terrainD<lo){
                s.skip=true; land(); return s;
            }
            s.trail+='R';
            float d=d0; int id=id0;
            if(cityD>=lo && cityD<=std::min(upper,d0+.002f) &&
               (cityD<d || (cityD==d && cityPrim<id))){
                s.tie=cityD==d;
                d=cityD; id=cityPrim;
            }
            s.trail+='M';
            bool admitted=!(surface[id].w<.5f) && d<limit;
            if(admitted)s.result={d,2,id};
            if(s.fast){
                // Original B uses d. A relief query actually uses max(d,6+.001).
                float hi=expanded?std::max(d,6.f+.001f):d;
                if(found && !s.shore && (!admitted || terrainD<=hi))land();
                if(!found && !admitted){
                    s.tail=true;
                    if(terrain(h.d,std::max(6.f,d0-.001f)) && visible())land();
                }
                return s;
            }
        }
    }
    if(slope && s.result.d>6 && terrain(s.result.d,6) && visible())land();
    return s;
}
void audit(const Trace& a,const Globals& g,float3 p,float3 r,float dist,bool water,
           const type_15& vehicle,const type_15& surface){
    auto raw=candidate(g,p,r,dist,water,vehicle,surface,false);
    auto alt=candidate(g,p,r,dist,water,vehicle,surface,true);
    auto wrong=[&](Winner b){return a.kind!=b.kind || a.id!=b.id || memcmp(&a.d,&b.d,4)!=0;};
    if(wrong(raw.result)){
        ++stats.raw;
        std::printf("raw B counterexample opaque=%.9g lo=%.9g city=%.9g terrain=%.9g effective=%.9g A/raw/fixed=%d/%d/%d\n",
            first,first-.002f,cityD,terrainD,6.f+.001f,a.kind,raw.result.kind,alt.result.kind);
    }
    stats.fixed+=wrong(alt.result);
    assert(a.rays==logbook.rays && a.paints==logbook.paints &&
           std::equal(logbook.queries.begin(),logbook.queries.end(),a.queries.begin()));
    std::string order;
    std::vector<float> bounds;
    auto scalar=[&](size_t i){float x;memcpy(&x,&a.queries[i],4);return x;};
    assert(a.queries.size()%11==5);
    for(size_t i=0;i+10<a.queries.size();i+=11){
        int tag=int(scalar(i));
        if(tag==1)order+='V';
        else if(tag==2)order+=scalar(i+10)>=0?"CRM":"C";
        else {assert(tag==3);order+='T';bounds.push_back(scalar(i+7));}
    }
    stats.off+=g.optics.x<.5f;
    std::string prefix(a.rays,'V');
    if(alt.fast){
        assert(order==prefix+"CRMT");
        assert(alt.trail==prefix+(alt.skip?"CT":alt.tail?"CTRMT":"CTRM"));
    }else assert(order==alt.trail && bounds==alt.bounds);
    assert(!alt.shore || !alt.tail);
    assert(!alt.onLo || !alt.skip);
    stats.reference+=a.materials; stats.reads+=alt.trail.find('M')!=std::string::npos;
    stats.probes+=alt.bounds.size(); stats.referenceT+=bounds.size();
    stats.boundChanges+=alt.bounds!=bounds; stats.moved+=order!=alt.trail;
    stats.strict+=alt.skip; stats.tails+=alt.tail; stats.shore+=alt.shore;
    stats.sameLo+=alt.onLo; stats.lowId+=alt.tie; stats.boundary+=alt.fast&&!alt.skip&&!alt.tail;
}
void summary(int n){
    std::printf("N=%d disabled=%d rawMismatch=%d correctedMismatch=%d orderChanged=%d terrainBoundsChanged=%d CT=%d CTRM=%d CTRMT=%d shoreReject=%d equalLo=%d lowId=%d material(A/cut)=%d/%d terrain(A/cut)=%d/%d\n",
        n,stats.off,stats.raw,stats.fixed,stats.moved,stats.boundChanges,stats.strict,stats.boundary,
        stats.tails,stats.shore,stats.sameLo,stats.lowId,stats.reference,stats.reads,stats.referenceT,stats.probes);
    assert(stats.reference-stats.reads==stats.strict && stats.probes-stats.referenceT==stats.tails);
}
std::string calls;
float3 sky_from(float3,float3 r,const Globals&,Tex,Samp,Tex){
    assert(r.y>=.018f); calls+='S';return r;
}
Bounce observe_scene(float3 p,float3,float fp,float dist,bool water,const Globals&,Tex,Samp,Tex,Tex,
                    const type_15&,AS,AS,const type_15&,AS,Tex,const _mslBufferSizes&){
    assert(p.y==.04f && fp==dist*.001f && water); calls+='Q';return {};
}
// @WATER
void water_gates(const type_15& v,const type_15& s){
    int early=0,enter=0;
    for(float optics:{.49f,.5f,1.f})for(float w:{0.f,.5f,.51f})
    for(float d:{2350.f,nextafterf(3900.f,0),3900.f,3901.f})
    for(float y:{-.1f,0.f,.001f,.018f,.78f,.8f}){
        Globals g={};g.optics.x=optics;g.origin.w=w;calls.clear();
        water_radiance(float3(0),float3{0,y,1},d,g,Tex{},Samp{},Tex{},Tex{},v,AS{},AS{},s,AS{},Tex{},_mslBufferSizes{});
        bool go=optics>=.5f && w<=.5f && d<3900 && y>0;
        assert(calls==(go?"SQ":"S")); early+=!go;enter+=go;
    }
    std::printf("outer skyOnly=%d skyThenScene=%d\n",early,enter);
}
