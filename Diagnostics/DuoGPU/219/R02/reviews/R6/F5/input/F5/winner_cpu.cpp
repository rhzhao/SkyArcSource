// CPU only. The translated A (= F5) and pinned M3 kernels share these ray and shading doubles.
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
    float4 eye,flap,seat,power,origin,sun,tail,optics,canopy_origin,atmosphere;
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
    int rays=0,cityHits=0,shortSpan=0,shortLimit=0,expanded=0,refused=0;
    float cityBound=-1,reliefBound=-1;
    float firstZ=0,red=0,d=0;
    float3 firstO={},firstR={};
    void put(float x) { uint32_t u; memcpy(&u,&x,4); queries.push_back(u); }
    void put(float3 v){ put(v.x);put(v.y);put(v.z); }
    void query(float tag,float3 o,float3 r,float bound,float bias,float2 result){
        put(tag);put(o);put(r);put(bound);put(bias);put(result.x);put(result.y);
    }
} logbook;
float airD[3],cityD,terrainD;
int cityPrim;
bool geometry=false;
// Synthetic local parts, after the original inverse body and tail rotations.
// The fixture's wide vehicleBox remains the broad phase.
float slab(float3 o,float3 r,int part){
    const float3 centers[]={{0,0,0},{-1.8f,.65f,1.7f},{1.8f,.65f,1.7f}};
    const float3 extent[]={{.72f,.68f,3.f},{1.25f,.42f,1.1f},{1.25f,.42f,1.1f}};
    o.x-=part*64.f;
    o-=centers[part];
    float near=-INFINITY,far=INFINITY;
    for(int i=0;i<3;i++){
        float e=extent[part][i];
        if(r[i]==0){if(std::abs(o[i])>e)return -1;continue;}
        float a=(-e-o[i])/r[i],b=(e-o[i])/r[i];
        near=std::max(near,std::min(a,b));
        far=std::min(far,std::max(a,b));
    }
    return near<=far?near:-1;
}
float2 airHit(float3 o,float3 r,float bound,float bias,AS){
    int part=int(std::rint(o.x/64.f));
    if (part<0 || part>=3) std::abort();
    if(!logbook.rays++){logbook.firstZ=o.z;logbook.firstO=o;logbook.firstR=r;}
    logbook.shortSpan+=bound>.035f && bound<.036f;
    float d=geometry?slab(o,r,part):airD[part];
    float2 hit=d>=bias && d<=std::max(bound,bias+.001f) ? float2{d,float(part)} : float2{bound,-1};
    logbook.query(1,o,r,bound,bias,hit);
    return hit;
}
float2 reflectedHit(float3 o,float3 r,float bound,float bias,AS){
    // The unchanged shared resolver supplies distance and the tie-broken ID.
    float2 hit=cityD>=bias && cityD<=std::max(bound,bias+.001f) ? float2{cityD,float(cityPrim)} : float2{bound,-1};
    logbook.cityBound=bound;
    logbook.shortLimit+=bound<.111f;
    logbook.cityHits+=hit.y>=0;
    logbook.refused+=hit.y>=0 && hit.x>=bound;
    logbook.query(2,o,r,bound,bias,hit);return hit;
}
float2 reliefHit(float3 o,float3 r,float bound,float bias,AS){
    float2 hit=terrainD>=bias && terrainD<=std::max(bound,bias+.001f) ? float2{terrainD,11} : float2{bound,-1};
    logbook.reliefBound=bound;
    logbook.expanded+=hit.y>=0 && hit.x>bound;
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
    long paints[2]={}, reads[2]={}, admissions[2]={}, lights[2]={}, outside[2]={};
    constexpr int N=32768;
    int wrong=0,lit[2]={},rotated=0,farStart=0,nonWater=0;
    auto compare=[&](int i,const Globals& g,float3 p,float3 r,float dist,bool water){
        auto run=[&](auto kernel,int index){
            logbook=Trace{};
            auto result=kernel(p,r,dist*.001f,dist,water,g,Tex{},Samp{},Tex{},Tex{},vehicle,AS{},AS{},surface,AS{},Tex{},_mslBufferSizes{});
            logbook.put(result.d);logbook.put(result.rgb);logbook.put(result.weight);
            logbook.red=result.rgb.x;logbook.d=result.d;
            paints[index]+=logbook.paints;reads[index]+=logbook.materials;
            admissions[index]+=logbook.cityHits;lights[index]+=logbook.buildings;
            outside[index]+=logbook.refused;
            return logbook;
        };
        Trace a=run(scene_ray,0), m=run(m3_scene_ray,1);
        if(a.queries!=m.queries || a.kind!=m.kind || a.id!=m.id ||
           a.paints!=m.paints || a.materials!=a.cityHits ||
           m.materials!=m.cityHits+(m.kind==2) || m.buildings!=(m.kind==2)){
            if(!wrong++)std::printf("FAIL sample %d kind %d/%d id %d/%d\n",i,a.kind,m.kind,a.id,m.id);
        }
        ++winners[a.kind];
        nonWater+=!water;
        return a;
    };
    auto require=[](bool flag,const char* name){
        if(!flag){std::fprintf(stderr,"coverage error: %s\n",name);std::exit(2);}
    };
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
        compare(i,g,p,r,dist,true);
    }
    auto counts=[&](const char* name){
        std::printf("%s A(=F5)/M3 vehiclePaint=%ld/%ld admission=%ld/%ld re-read=%ld/%ld totalSurface=%ld/%ld atOrPastLimit=%ld/%ld building_light=%ld/%ld\n",
           name,paints[0],paints[1],admissions[0],admissions[1],
           reads[0]-admissions[0],reads[1]-admissions[1],reads[0],reads[1],
           outside[0],outside[1],lights[0],lights[1]);
    };
    counts("seed219 N=32768");
    // Three nonzero Euler angles, oblique local rays and nonzero impact parameters.
    int parts[4]={},mixed[4]={};
    int bodyChanged=0,tailChanged=0,cityChanged=0,reliefChanged=0;
    geometry=true;
    cityPrim=2;surface[2]={.2f,.5f,.3f,131073.f};
    // The expected distance to the body exceeds 15, exercising start + local d.
    int serial=N;
    for(int i=0;i<4096;++i){
        float a=unit()*.9f+.1f,b=-unit()*.55f-.05f,c=unit()*.6f+.05f;
        float ca=cosf(a),sa=sinf(a),cb=cosf(b),sb=sinf(b),cc=cosf(c),sc=sinf(c);
        Globals g={};
        g.body[0]={ca*cb,sa*cb,-sb,0};
        g.body[1]={ca*sb*sc-sa*cc,sa*sb*sc+ca*cc,cb*sc,0};
        g.body[2]={ca*sb*cc+sa*sc,sa*sb*cc-ca*sc,cb*cc,0};
        float3 xAxis=g.body[0].xyz,yAxis=g.body[1].xyz,zAxis=g.body[2].xyz;
        float sx=(.07f+.41f*unit())*(i&1?-1.f:1.f);
        float sy=(.06f+.33f*unit())*(i&2?-1.f:1.f);
        float3 r=metal::normalize(zAxis+xAxis*sx+yAxis*sy);
        float angle=unit()*6.2831853f;
        float3 offset=metal::normalize((xAxis-zAxis*sx)*cosf(angle)+(yAxis-zAxis*sy)*sinf(angle))*(.3f+unit()*2.5f);
        float3 p={0,738,32};
        float center=20.f+unit()*60.f;
        g.origin.xyz=p+r*center+offset;
        g.sun={.4f,.6f,.5f,.2f};g.optics.x=1;
        g.tail={unit()*.25f,-unit()*.18f,.5f,.7f};
        g.seat.z=i%3?-6.f:1.f;
        bool both=i%4>=2, water=i%2==0;
        cityD=both?center+unit()*14.f-6.f:-1;
        terrainD=both?center+unit()*14.f-6.f:-1;
        auto x=compare(serial++,g,p,r,500,water);
        require(x.rays==3,"rotated 3-part trace");
        if(both)++mixed[x.kind];
        else ++parts[x.kind?x.id:3];
        // Keep world ray, origin, scene, flap and all other inputs fixed.
        auto negate=[&](Globals changed,bool identity){
            if(identity){
                changed.body[0]={1,0,0,0};changed.body[1]={0,1,0,0};changed.body[2]={0,0,1,0};
            }else changed.tail.xy=float2(0);
            logbook=Trace{};
            scene_ray(p,r,.5f,500,water,changed,Tex{},Samp{},Tex{},Tex{},vehicle,AS{},AS{},surface,AS{},Tex{},_mslBufferSizes{});
            if(both && identity){
                cityChanged+=x.cityBound!=logbook.cityBound;
                reliefChanged+=x.reliefBound!=logbook.reliefBound;
            }
            return x.kind!=logbook.kind || x.id!=logbook.id;
        };
        bodyChanged+=negate(g,true);
        tailChanged+=negate(g,false);
        float projection=metal::dot(x.firstO,x.firstR);
        float impact=metal::length(x.firstO-x.firstR*projection);
        rotated+=std::abs(x.firstR.x)>.04f && std::abs(x.firstR.y)>.04f &&
                 std::abs(x.firstR.z)<.999f && impact>.25f && impact<3.f;
        farStart+=std::abs(projection+15.f)<.001f;
    }
    geometry=false;
    require(bodyChanged && tailChanged && cityChanged && reliefChanged,"negative control insensitive");
    require(mixed[1] && mixed[2] && mixed[3],"mixed scene");
    std::printf("slab mixed air/city/terrain=%d/%d/%d identityWinnerDelta=%d zeroTailWinnerDelta=%d mixedCityBoundDelta=%d mixedReliefBoundDelta=%d\n",mixed[1],mixed[2],mixed[3],bodyChanged,tailChanged,cityChanged,reliefChanged);
    for(int hits:parts)require(hits>0,"missing part or miss");
    std::printf("oblique off-axis body/tail1/tail2/miss=%d/%d/%d/%d\n",parts[0],parts[1],parts[2],parts[3]);
    Globals g={};g.body[0].x=1;g.body[1].y=1;g.body[2].z=1;
    g.optics.x=1;g.sun={.4f,.6f,.5f,.2f};
    float3 p={0,0,0},r={0,0,1};
    auto trial=[&](bool water=true){return compare(serial++,g,p,r,300,water);};
    g.origin={-.925f,0,10,0};
    airD[1]=airD[2]=cityD=terrainD=-1;
    for(int plane=0;plane<2;++plane){
        g.seat.z=plane?-6.f:1.f;
        for(float z:{6.1f,6.35f,6.6f,7.f,7.3f}){
            airD[0]=10.f+z;
            g.power.z=0;auto dark=trial();
            g.power.z=1;auto hot=trial();
            bool glow=(z>6.29f && z<6.81f);
            require(dark.kind==1 && hot.kind==1 && (glow ?
                    std::abs(hot.red-dark.red-2.15f)<.0001f : hot.red==dark.red),"nozzle power response");
            lit[plane]+=glow;
        }
    }
    g.origin={0,0,10,0};g.flap.w=1;airD[0]=10;
    vehicle[0].w=0;require(trial().rays==0,"disabled box");
    vehicle[0].w=1;vehicle[0].x=.0001f;
    require(trial().rays==0,"AABB just outside");
    vehicle[0].x=0;require(trial().rays==1,"AABB touching");
    vehicle[0].x=-14;g.flap.w=0;
    cityD=.1105f;cityPrim=3;surface[3]={.2f,.5f,.3f,131073.f};
    airD[0]=.035f;airD[1]=airD[2]=.03575f;
    auto cutoff=trial();
    require(cutoff.rays==1 && cutoff.shortLimit && cutoff.refused && cutoff.materials==1 && cutoff.kind==1,"span cutoff / city reject");
    airD[0]=.0355f;
    auto shortRay=trial();
    require(shortRay.shortSpan==2 && shortRay.id==2 && shortRay.shortLimit && shortRay.refused,"expanded air upper bound");
    airD[0]=airD[1]=airD[2]=-1;
    p.z=7800;cityD=12;terrainD=9;
    require(trial().kind==0 && trial(false).kind==3,"non-water outside city and horizontal");
    p.z=0;r={0,.5f,sqrtf(.75f)};cityD=6.00025f;terrainD=6.00075f;
    auto ultra=trial();
    require(ultra.kind==3 && ultra.expanded,"terrain 6..6.001");
    cityD=-1;terrainD=8;r={0,.26f/8.f,0};r.z=sqrtf(1.f-r.y*r.y);
    require(trial().kind==0 && trial(false).kind==3,"strict shore equality");
    r.y=nextafterf(r.y,INFINITY);require(trial().kind==3,"shore plus one ULP");
    for(int w:winners)require(w>0,"missing winner");
    require(lit[0] && lit[1] && rotated==4096 && farStart==4096 && nonWater>0,"coverage");
    counts("including directed cases");
    std::printf("N=%d query/kind/ID/Bounce mismatches=%d sky/air/city/terrain=%d/%d/%d/%d nozzle[seat>=-5,< -5]=%d/%d rotated=%d start>0=%d nonWater=%d boxOff=1 boxMiss=1 boxEdge=1 span<=.035=2 .035<span<.036=%d cityLimit<.111=2 reliefExpanded=1 shore[=,+ULP]=1/1\n",
        serial,wrong,winners[0],winners[1],winners[2],winners[3],lit[0],lit[1],rotated,farStart,nonWater,shortRay.shortSpan);
    return wrong?1:0;
}
