// CPU only. The translated A, M3 and F5 kernels share these ray and shading doubles.
// @COMMON
namespace metal {
float3 make3(float x,float2 yz){ return {x,yz.x,yz.y}; }
float3 make3(float2 xy,float z){ return {xy.x,xy.y,z}; }
float4 make4(float3 xyz,float w){ return {xyz.x,xyz.y,xyz.z,w}; }
float3 abs(float3 a){ return {abs(a.x),abs(a.y),abs(a.z)}; }
float3 min(float3 a,float3 b){ return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)}; }
float3 max(float3 a,float3 b){ return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)}; }
template<class V,class W> V select(V a,V b,W mask){ return mask ? b : a; }
using std::exp;
struct float3x3 {
    float3 x,y,z;
    float3x3(float3 a,float3 b,float3 c):x(a),y(b),z(c){}
    float3 operator*(float3 v)const{return x*v.x+y*v.y+z*v.z;}
};
float3x3 transpose(float3x3 m){
    return {float3{m.x.x,m.y.x,m.z.x},float3{m.x.y,m.y.y,m.z.y},float3{m.x.z,m.y.z,m.z.z}};
}
}
using uint=unsigned;
using type_15=float4[32];
struct Globals {
    float4 flap,seat,power,origin,sun,tail,optics,canopy_origin,atmosphere;
    float4 body[3];
};
struct Bounce {float d;char pad[12];float3 rgb;float weight;};
struct CityHit {float d;char pad[12];float3 face;float4 color;};
#define LOOP_IS_BOUNDED
float3 sunColor(const Globals& g){return g.sun.xyz*.92f;}
float3 horizon(const Globals& g){return g.sun.xyz*.07f+.15f;}

struct Trace {
    std::vector<uint32_t> queries;
    int kind=0,id=-1,lastMat=-1;
    int paints=0,materials=0,buildings=0,terrains=0;
    void put(float x) { uint32_t u; memcpy(&u,&x,4); queries.push_back(u); }
    void put(float3 v){ put(v.x);put(v.y);put(v.z); }
    void query(float tag,float3 o,float3 r,float bound,float bias,float2 result){
        put(tag);put(o);put(r);put(bound);put(bias);put(result.x);put(result.y);
    }
} logbook;
float airD[3],cityD,terrainD;
int cityPrim;
float2 airHit(float3 o,float3 r,float bound,float bias,AS){
    int part=int(std::rint(o.x/64.f));
    if (part<0 || part>=3) std::abort();
    float d=airD[part];
    float2 hit=d>=bias && d<=std::max(bound,bias+.001f) ? float2{d,float(part)} : float2{bound,-1};
    logbook.query(1,o,r,bound,bias,hit);
    return hit;
}
float2 reflectedHit(float3 o,float3 r,float bound,float bias,AS){
    // The unchanged shared resolver supplies distance and the tie-broken ID.
    float2 hit=cityD>=bias && cityD<=std::max(bound,bias+.001f) ? float2{cityD,float(cityPrim)} : float2{bound,-1};
    logbook.query(2,o,r,bound,bias,hit);return hit;
}
float2 reliefHit(float3 o,float3 r,float bound,float bias,AS){
    float2 hit=terrainD>=bias && terrainD<=std::max(bound,bias+.001f) ? float2{terrainD,11} : float2{bound,-1};
    logbook.query(3,o,r,bound,bias,hit);return hit;
}
float2 nativeAny(float3,float3,float,float,AS){std::abort();}
float2 nativeHit(float3,float3,float,float,AS){std::abort();}
float4 material(float id,const type_15& table,const _mslBufferSizes&){
    ++logbook.materials;logbook.lastMat=int(id);return table[uint(id)];
}
float4 vehiclePaint(float id,const type_15& table,const _mslBufferSizes&){
    ++logbook.paints;logbook.kind=1;logbook.id=int(id);return table[18+uint(id)];
}
float3 building_light(float3,float3,CityHit b,float fp,float dist,const Globals&,Tex,Samp,Tex){
    ++logbook.buildings;logbook.kind=2;logbook.id=logbook.lastMat;
    return b.color.xyz+b.face*.03f+fp*.013f+dist*.0001f;
}
Bounce terrainReturn(float3,float3,float d,bool water,const Globals&,Tex,Samp,Tex,Tex){
    ++logbook.terrains;logbook.kind=3;logbook.id=11;
    return {d,{},float3{.2f,.3f,water?.1f:.2f},1.f-metal::smoothstep(8200.f,12600.f,d)};
}
// @KERNELS

int main(){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    auto edge=[](float v,int i){return i%3==0?v:nextafterf(v,i%3==1?INFINITY:-INFINITY);};
    constexpr float city[]={-1,.11f,5.99f,6,6.0005f,8,9,10,12,500,1100,2000};
    constexpr float land[]={-1,6,6.0005f,8,9,10,12,500,1100,12600};
    constexpr float slope[]={0,.26f/8,.26f/6,.27f,.78f,.8f};
    type_15 vehicle={},surface={};
    for(int part=0;part<3;++part){
        vehicle[part*2]={-14,-14,-14,1};vehicle[part*2+1]={14,14,14,1};
        vehicle[18+part]={.2f,.3f,.5f,float(65535+part)};
    }
    int winners[4]={}, equal=0,invalid=0,shore=0;
    long wrong=0,changedRay=0,changedID=0,m3bad=0;
    long f5bad=0,m3rays=0,m3id=0,m3result=0;
    long paints[3]={}, mats[3]={}, lights[3]={};
    constexpr int N=32768;
    for(int i=0;i<N;++i){
        Globals g={};g.body[0].x=1;g.body[1].y=1;g.body[2].z=1;
        g.tail={unit()*.15f,-unit()*.17f,.5f,.7f};
        g.seat.z=i&1?-6.f:1.f;g.power.z=.9f;g.flap.w=i%13==0;
        g.optics.x=i%19!=0;g.canopy_origin.z=i%5==0;
        g.atmosphere.x=i%7==0?4500.f:0.f;
        g.sun={-.41f,.14f,-.9f,.24f};
        float y=edge(slope[(i/3)%6],i);
        float3 r={0,y,sqrtf(std::max(0.f,1.f-y*y))};
        float3 p={2,i%3==0?738.f:0.f,i%4==0?edge(7750.f,i):45.f};
        g.origin.xyz=p+r*10.f;
        if(i%17==0) g.origin.x+=20.f;
        for(int a=0;a<3;++a) airD[a]=rng()%2 ? 8.f+float(rng()%6) : -1.f;
        cityPrim=1+int(rng()%6);
        cityD=edge(city[rng()%12],rng()%3);
        terrainD=edge(land[rng()%10],rng()%3);
        float w=i%6==0 ? -1.f : i%6==1 ? 0.f : 131073.f;
        if(i%23==0){ // exact city/terrain tie or a shoreline adjacent float
            g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=terrainD=8;w=131073.f;
            r.y=edge(.26f/8,i);r.z=sqrtf(1-r.y*r.y);++shore;
        }
        if(i%29==0){g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=6;terrainD=8;r.y=.5f;w=-1;++invalid;}
        if(i%31==0){g.canopy_origin.z=1;g.optics.x=1;p.z=0;cityD=terrainD=9;w=131073.f;r.y=.5f;++equal;}
        surface[cityPrim]={.11f,.21f,.31f,w};
        float dist=i%2 ? 300.f : 2600.f;
        auto run=[&](auto kernel,int index){
            logbook=Trace{};
            auto result=kernel(p,r,dist*.001f,dist,true,g,Tex{},Samp{},Tex{},Tex{},vehicle,AS{},AS{},surface,AS{},Tex{},_mslBufferSizes{});
            logbook.put(result.d);logbook.put(result.rgb);logbook.put(result.weight);
            if(logbook.kind==0) logbook.id=-1;
            paints[index]+=logbook.paints;mats[index]+=logbook.materials;lights[index]+=logbook.buildings;
            return logbook;
        };
        Trace a=run(scene_ray,0), b=run(f5_water_scene,1), m=run(m3_scene_ray,2);
        auto same=[&](const Trace& x){return a.queries==x.queries && a.kind==x.kind && a.id==x.id;};
        if(!same(b)||!same(m)||b.paints!=(b.kind==1)||b.materials!=(b.kind==2)||
           b.buildings!=(b.kind==2)||b.terrains!=(b.kind==3)){
            f5bad+=!same(b);
            m3bad+=!same(m);
            m3id+=a.kind!=m.kind || a.id!=m.id;
            m3rays+=a.queries.size()!=m.queries.size() ||
                    !std::equal(a.queries.begin(),a.queries.end()-5,m.queries.begin());
            m3result+=!std::equal(a.queries.end()-5,a.queries.end(),m.queries.end()-5);
            changedID+=a.kind!=b.kind || a.id!=b.id;
            bool rayMismatch=a.queries.size()!=b.queries.size();
            for(size_t k=0;k<std::min(a.queries.size(),b.queries.size());++k) {
                if(a.queries[k]!=b.queries[k] || (k<m.queries.size() && a.queries[k]!=m.queries[k])){
                    if(wrong<5) std::printf("mismatch i=%d index=%zu/%zu A=%08x F5=%08x M3=%08x kind=%d/%d/%d\n",i,k,a.queries.size(),a.queries[k],b.queries[k],k<m.queries.size()?m.queries[k]:0,a.kind,b.kind,m.kind);
                    if(k+5<a.queries.size() && a.queries[k]!=b.queries[k])rayMismatch=true;
                }
            }
            changedRay+=rayMismatch;++wrong;
        }
        ++winners[b.kind];
    }
    if(wrong){
        std::printf("N=%d F5 mismatch=%ld query=%ld kind/id=%ld M3 mismatch=%ld query=%ld kind/id=%ld Bounce=%ld\n",
                    N,f5bad,changedRay,changedID,m3bad,m3rays,m3id,m3result);
        return (!f5bad && wrong==m3bad)?5:1;
    }
    for(int w:winners) if(!w)return 2;
    std::printf("A/F5/M3: %d identical query traces, winning kind/ID and Bounce bits. sky/air/city/terrain=%d/%d/%d/%d; tie/invalid/shore fixtures=%d/%d/%d (may overlap). vehiclePaint=%ld/%ld/%ld material=%ld/%ld/%ld building_light=%ld/%ld/%ld (admission lane excluded)\n",
        N,winners[0],winners[1],winners[2],winners[3],equal,invalid,shore,paints[0],paints[1],paints[2],mats[0],mats[1],mats[2],lights[0],lights[1],lights[2]);
}
