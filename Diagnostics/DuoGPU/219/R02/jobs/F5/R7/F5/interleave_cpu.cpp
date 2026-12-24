// No renderer entry. Synthetic opacity, one optional tied/nearer city and one relief distance.
#include <cassert>
int opaquePolicy,cityPolicy,terrainPolicy;
bool focus=false,inject=false;
int farCut=0,farReplay=0,wrongWin=0;
int changedDistance=0,rejectedMaterial=0,replacedAndRejected=0,smallId=0,cut=0,replayed=0;
float opaque;
bool inside(float t,float lo,float hi,int policy){
    return (policy&1?t>lo:t>=lo) && (policy&2?t<hi:t<=hi);
}
bool inTerrain(float t,float bias,float bound){
    return inside(t,bias,std::max(bound,bias+.001f),terrainPolicy);
}
float2 oracle(float bound,float bias){
    float upper=std::max(bound,bias+.001f);
    order+='C';
    if(!inside(opaque,bias,upper,opaquePolicy))return {bound,-1};
    order+='R';
    if(inside(cityD,std::max(bias,opaque-.002f),std::min(upper,opaque+.002f),cityPolicy) &&
       (cityD<opaque || (cityD==opaque && cityPrim<2)))return {cityD,float(cityPrim)};
    return {opaque,2};
}
float step4(float x,float to){for(int j=0;j<4;++j)x=nextafterf(x,to);return x;}
bool proposed,skipped;
bool preempt(float3 p,float3 r,float reach,bool water,Bounce& h,const Globals& g,Tex n,Samp s,Tex t,Tex ridge){
    assert(water);
    if(!(std::abs(p.z)<7750 && r.y>0 && r.y<=.78f))return false;
    float limit=std::min(reach,h.d);
    order+='P';
    if(!inside(opaque,.11f,std::max(limit,.11f+.001f),opaquePolicy) ||
       !(opaque>6.002f && opaque<step4(limit,0)))return false;
    float lo=std::max(.11f,opaque-.002f);
    proposed=true;order+='t';
    // No tail, no scalar test against the final city distance. All ambiguous,
    // absent and rejected probes fall through to the original full query.
    if(!inTerrain(terrainD,6,opaque) || !(terrainD>step4(6.f+.001f,INFINITY) &&
       terrainD<step4(lo,0) && (p.y+(terrainD*r.y))>step4(p.y+.26f,INFINITY)))return false;
    h=terrainReturn(p,r,terrainD,true,g,n,s,t,ridge);
    return skipped=true;
}
// @GUARDED
enum Route {Lake,Paving,Sea,Glass};
Route route;
struct Stats {int calls=0,early=0,down=0,glassEligible=0,noCity=0,skip=0,fallback=0,wins[4]={};};
Stats stats[4];
int mixedAir=0,mixedCity=0,mixedTerrain=0,mixedSkip=0;
int raw6=0,wrongClosed=0,wrongOpen=0,edgeCount=0,skyCalls=0;
type_15 vehicle={},surface={};
float3 sky_from(float3,float3 r,const Globals&,Tex,Samp,Tex){
    assert(r.y>=.018f);++skyCalls;return r;
}
Bounce observe(float3 p,float3 r,float fp,float dist,bool water,const Globals& g,Tex n,Samp s,Tex ht,Tex tw,
               const type_15& v,AS va,AS ci,const type_15& mat,AS te,Tex ri,const _mslBufferSizes& bs){
    auto& st=stats[route];st.calls++;
    assert(water==(route!=Glass));
    if(route==Sea)assert(p.y==.035f);
    else if(route==Glass)assert(p.x==0 && p.y==(r.y>0?.11f:-.11f));
    else assert(p.y==.04f && r.y>0 && g.origin.w<=.5f);
    if(water)assert(fp==dist*.001f);
    proposed=skipped=false;
    auto run=[&](auto f){
        order.clear();logbook=Trace{};
        auto b=f(p,r,fp,dist,water,g,n,s,ht,tw,v,va,ci,mat,te,ri,bs);
        logbook.d=b.d;
        logbook.put(b.d);logbook.put(b.rgb);logbook.put(b.weight);
        return b;
    };
    auto result=run(scene_ray);
    Trace ref=logbook; const auto originalOrder=order;
    // Only the inland wrappers may request the CPU cut. Sea and glass are controls.
    bool inland=route==Lake || route==Paving;
    // Fault only the distance seen by the speculative probe. No hardware error model.
    float saved=opaque;
    if(inject)opaque=step4(step4(saved,INFINITY),INFINITY);
    run(inland?inland_only:scene_ray);
    opaque=saved;
    if(inject){
        assert(inland && ref.kind==2 && ref.id==1 && ref.d==cityD && cityD<terrainD);
        assert(originalOrder=="CRMT" && order=="Pt" && skipped && logbook.kind==3 && logbook.d==terrainD);
        ++wrongWin;
        return result;
    }
    assert(ref.kind==logbook.kind && ref.id==logbook.id);
    assert(std::equal(ref.queries.end()-5,ref.queries.end(),logbook.queries.end()-5));
    assert(ref.rays==logbook.rays && ref.paints==logbook.paints);
    assert(std::equal(ref.queries.begin(),ref.queries.begin()+11*ref.rays,logbook.queries.begin()));
    if(focus){
        float lo=opaque-.002f;
        bool allow=cityD!=lo || !(cityPolicy&1);
        int id=allow?1:2;
        float d=allow?cityD:opaque;
        bool reject=surface[id].w<.5f;
        bool strict=terrainD<step4(lo,0);
        assert(originalOrder=="CRMT" && order==(strict?"Pt":"PtCRMT"));
        assert(ref.cityBound==1100 && ref.lastMat==id && ref.materials==1);
        assert(ref.reliefBound==(reject?12600.f:d));
        assert(ref.kind==3 && ref.id==11 && ref.d==terrainD && proposed && skipped==strict);
        auto val=[&](size_t i){float x;memcpy(&x,&ref.queries.at(i),4);return x;};
        assert(ref.queries.size()==27 && val(9)==d && val(10)==id && val(19)==6.f);
        if(strict){
            ++cut; changedDistance+=d<opaque; rejectedMaterial+=reject;
            replacedAndRejected+=d<opaque && reject;smallId+=id==1 && d==opaque;
        }else ++replayed;
        if(opaque>1000){
            farCut+=strict;farReplay+=!strict;
            assert(r.x>.47f && r.y>.35f && r.y<.37f);
        }
        std::printf("CASE,%.9g,%.9g,%.9g,%.9g,%d,%d,%d,%s,%.9g,%.0f,%.9g,%.9g,%d,%.9g,%.9g,%s,%s,%d,%d,%08x,%08x,%08x,%08x,%08x\n",
             opaque,r.x,r.y,r.z,opaquePolicy,cityPolicy,terrainPolicy,route==Lake?"lake":"paving",cityD,surface[1].w,
             terrainD,ref.cityBound,id,d,ref.reliefBound,originalOrder.c_str(),order.c_str(),ref.kind,ref.id,
             ref.queries[22],ref.queries[23],ref.queries[24],ref.queries[25],ref.queries[26]);
    }
    if(geometry){
        assert(ref.rays==3 && ref.paints>0 && ref.cityBound<100.f);
        mixedAir+=ref.kind==1;mixedCity+=ref.kind==2;mixedTerrain+=ref.kind==3;mixedSkip+=skipped;
    }
    if(!skipped)assert(ref.queries==logbook.queries && ref.materials==logbook.materials);
    else assert(inland && ref.kind==3 && ref.materials==1 && logbook.materials==0);
    if(!inland)assert(!proposed && !skipped);
    if(water && std::abs(p.z)>=7750){assert(ref.cityBound<0);st.noCity++;}
    if(r.y<=0){
        ++st.down;
        if(route==Sea){
            assert(ref.reliefBound<0);
            if(std::abs(p.z)<7750)assert(ref.cityBound>0);
        }
        if(route==Glass && r.y<0 && ref.cityHits && ref.reliefBound>6 && opaque>6.002f &&
           inTerrain(terrainD,6,opaque) && terrainD<opaque-.002f)++st.glassEligible;
    }
    st.skip+=skipped;st.fallback+=proposed&&!skipped;st.wins[ref.kind]++;
    return result;
}
// @OUTER

// Real call expressions with precomputed upstream inputs. No sea/color approximation
// is passed off as the full sea shader.
void caller(Route which,Globals g,float3 p,float3 ray,float dist){
    route=which;
    Tex noise_tex{},height_tex{},twilight_map{},ridge_mask{};
    AS nativeVehicle{},nativeScene{},nativeRelief{};
    Samp repeat_samp{};_mslBufferSizes _buffer_sizes{};
    const auto& vehicleColors=vehicle;const auto& surfaceColors=surface;
    auto& st=stats[which];
    int before=st.calls,sky=skyCalls;
    bool expect=false;
    if(which==Sea){
        float dist_17=dist;
        float2 delta_5={},chop={};
        float3 v_39={-ray.x,ray.y,-ray.z};
        struct {float3 p;} s_9={p-g.origin.xyz};
        expect=g.optics.x>.5f && dist<3900;
        // @SEA
    }else if(which==Glass){
        float3 normal={0,1,0};
        g.eye.xyz=p-float3{dist,0,0};
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3200;
        city_reflection(p,normal,ray,.3f,float3(0),g,noise_tex,repeat_samp,height_tex,twilight_map,
                        vehicle, nativeVehicle,nativeScene,surface,nativeRelief,ridge_mask,_buffer_sizes);
    }else if(which==Paving){
        float3 p_42=p,ripple={0,1,0};
        // Oblique pavement rays exact at a 3:4:5 ratio.
        g.eye.xyz=p+float3{0,ray.y>0?.6f*dist:-.6f*dist,-.8f*dist};
        if(focus && ray.x!=0)g.eye.xyz=p+float3{-ray.x,ray.y,-ray.z}*dist;
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3900 && ray.y>0;
        // @PAVING
    }else{
        float3 p_72=p,mirror_ray=ray; float dist_16=dist;
        expect=g.optics.x>=.5f && g.origin.w<=.5f && dist<3900 && ray.y>0;
        // @LAKE
    }
    assert(skyCalls-sky==(which==Lake || which==Paving));
    assert(st.calls-before==int(expect));st.early+=!expect;
    if(inject)--st.calls; // account the intentionally wrong trajectory separately
}

int main(){
    Globals g={};g.optics.x=1;g.canopy_origin.z=1;g.atmosphere.x=4000;
    surface[1]={.12f,.24f,.36f,131073};surface[2]={.2f,.4f,.6f,131074};cityPrim=1;
    const float3 ray={0,.6f,.8f};
    float3 p={0,0,0};
    // Test endpoint policies independently. 0 is closed, 1 open low,
    // 2 open high, 3 both open. No claim about the actual Metal intersector.
    for(opaquePolicy=0;opaquePolicy<4;opaquePolicy++)for(cityPolicy=0;cityPolicy<4;cityPolicy++)for(terrainPolicy=0;terrainPolicy<4;terrainPolicy++){
        g.optics.x=1;g.origin.w=0;
        opaque=6.00225f;cityD=6.0003f;terrainD=6.00075f;
        caller(Lake,g,p,ray,300);
        assert(logbook.kind==3 && !skipped && proposed && cityD<terrainD);
        raw6++;
        opaque=8.001f;cityD=8;terrainD=8;
        caller(Lake,g,p,ray,300);
        assert(!skipped && proposed);
        wrongClosed+=logbook.kind!=3;
        wrongOpen+=logbook.kind!=2;
        for(float first:{6.00225f,8.f,1100.f}){
            opaque=first;
            for(float second:{first,first-.002f,first-.001f}){
                cityD=second;
                for(float edge:{6.f,6.001f,first-.002f,first-.001f,first,second,std::max(6.001f,second)}){
                    for(float t:{nextafterf(edge,0),edge,nextafterf(edge,INFINITY)}){
                        terrainD=t;
                        for(float w:{0.f,131073.f}){
                            surface[1].w=w;
                            for(Route k:{Lake,Paving,Sea,Glass}){
                                caller(k,g,p,ray,300);edgeCount++;
                                if(k==Lake || k==Paving)assert(!skipped);
                            }
                        }
                    }
                }
            }
        }
        for(float first:{12.f,1088.f}){
            focus=true;opaque=first;
            float3 direction=first>1000?float3{.48f,.36f,.8f}:ray;
            float lo=opaque-.002f,step=step4(lo,0);
            for(float d:{lo,nextafterf(lo,INFINITY),opaque})for(float w:{0.f,131073.f})
            for(float t:{step,nextafterf(step,0),8.f})for(Route k:{Lake,Paving}){
                cityD=d;surface[1].w=w;terrainD=t;
                caller(k,g,p,direction,300);
            }
            if(first>1000){
                inject=true;
                cityD=nextafterf(lo,INFINITY);terrainD=nextafterf(cityD,INFINITY);
                for(Route k:{Lake,Paving})caller(k,g,p,direction,300);
                inject=false;
            }
            focus=false;
        }
        surface[1].w=131073;
        opaque=cityD=12;
        for(float z:{-7750.f,-7749.f,0.f,7749.f,7750.f}){
            p.z=z;
            for(float y:{-.6f,0.f,.6f,.78f,.8f})for(float d:{300.f,3200.f,3900.f})
            for(float op:{.49f,.5f,1.f})for(float ow:{0.f,1.f})for(float t:{-1.f,8.f,13.f}){
                g.optics.x=op;g.origin.w=ow;terrainD=t;
                float3 r={0,y,sqrtf(1-y*y)};
                for(Route k:{Lake,Paving,Sea,Glass})caller(k,g,p,r,d);
            }
        }
        p.z=0;
        g.optics.x=1;g.origin.w=0;
        // Strict shore rejection need not reveal a farther mountain.
        opaque=cityD=12;terrainD=8;
        for(float y:{nextafterf(.26f/8,0),.26f/8,nextafterf(.26f/8,INFINITY)}){
            caller(Lake,g,p,float3{0,y,sqrtf(1-y*y)},300);
            assert(!skipped && proposed);
        }
        geometry=true;g.canopy_origin.z=0;
        g.origin.xyz=p+float3{0,.04f,0}+ray*30.f;
        g.body[0]={.8f,0,-.6f,0};g.body[1]={0,1,0,0};g.body[2]={.6f,0,.8f,0};
        g.tail={.17f,-.12f,.5f,.7f};
        for(int j=0;j<3;j++){
            vehicle[2*j]={-14,-14,-14,1};vehicle[2*j+1]={14,14,14,1};
            vehicle[18+j]={.2f,.3f,.5f,float(65535+j)};
        }
        for(float c:{12.f,35.f})for(float t:{8.f,40.f}){
            opaque=cityD=c;terrainD=t;
            caller(Lake,g,p,ray,300);
        }
        geometry=false;g.canopy_origin.z=1;g.origin=float4(0);
    }
    assert(mixedAir && mixedCity && mixedTerrain && mixedSkip);
    std::printf("oblique inland flight prefix and bound mixed air/city/terrain=%d/%d/%d skips=%d\n",mixedAir,mixedCity,mixedTerrain,mixedSkip);
    assert(wrongClosed==32 && wrongOpen==32 && raw6==64);
    assert(cut==3072 && replayed==1536 && changedDistance && rejectedMaterial && replacedAndRejected && smallId);
    assert(farCut==1536 && farReplay==768 && wrongWin==128);
    std::printf("far 1088m cut=%d replay=%d step4=%.9g synthetic +8ulp probe wrong winner=%d/128 (excluded from equality counts)\n",
        farCut,farReplay,1088.f-step4(1088.f,0),wrongWin);
    std::printf("directed cut=%d replay=%d cutWithDistanceChange=%d cutWithRejection=%d both=%d lowIdTie=%d\n",
        cut,replayed,changedDistance,rejectedMaterial,replacedAndRejected,smallId);
    std::printf("opaque/query/terrain endpoint models=64 boundaryCalls=%d original6mMismatch=%d scalarLEWrong=%d scalarLTWrong=%d\n",edgeCount,raw6,wrongClosed,wrongOpen);
    const char* names[]={"lake","paving","sea","glass"};
    for(int j=0;j<4;j++){
        auto& st=stats[j];
        assert(st.calls && st.early && st.wins[2] && st.wins[3]);
        if(j<2)assert(st.skip && st.fallback && !st.down);
        if(j==Sea)assert(st.down && st.noCity);
        if(j==Glass)assert(st.glassEligible && !st.noCity);
        std::printf("%s calls=%d early=%d downOrFlat=%d waterZExcluded=%d glassWouldPreempt=%d skip=%d probeThenOriginal=%d sky/air/city/terrain=%d/%d/%d/%d winner/BounceDelta=0\n",
            names[j],st.calls,st.early,st.down,st.noCity,st.glassEligible,st.skip,st.fallback,
            st.wins[0],st.wins[1],st.wins[2],st.wins[3]);
    }
}
