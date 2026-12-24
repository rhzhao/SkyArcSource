// Only the shadow form of CityHit is needed. External intersections, physical
// projection, fog, tonemap, sky and reflected radiance are deterministic doubles.
struct CityHit {float d;float3 n,rgb;float4 paint;};
struct type_18 {float2 inner[9];};
const unsigned PERIOD_STRONG_WAVES=16,PERIOD_COAST_SPRAY=4,PERIOD_LIT_WATER=2;
const float HIGH=3760;
struct Observation {
    int route,cloudReads,detail,district,town,taps,leafTaps,depthTaps,rays,closest,eclipse;
    bool landing,airport,direct;
    float vis,light,jet,initial,flight,dist;
};
static Observation obs;
static int sceneCase;
static float2 nativeAny(float3,float3,float limit,float,int) {
    ++obs.rays;
    return sceneCase==0?v2(limit,-1):v2(limit*(sceneCase==1?.5f:.95f),1);
}
static float2 nativeHit(float3,float3,float limit,float,int) {++obs.closest;return v2(.89f*limit,1);}
static float3 district_normal(float3 n,float3,bool facade,const Globals&) {assert(!facade);return n;}
template<class...T> float building_eclipse(const T&...) {++obs.eclipse;return .25f;}
template<class...T> float shore_wash(const T&...) {return .3f;}
template<class...T> float3 water_radiance(const T&...) {return v3(.23f,.14f,.21f);}
template<class...T> float3 sky_from(const T&...) {return v3(.4f,.3f,.2f);}
