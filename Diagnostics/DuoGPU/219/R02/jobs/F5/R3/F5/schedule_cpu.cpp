// Actual 218 FBM, sun, noise and bed expressions. Only the resource calls are doubles.
// @COMMON
namespace metal {
using int2 = int __attribute__((ext_vector_type(2)));
using uint2 = unsigned __attribute__((ext_vector_type(2)));
int2 makei(int x){return {x,x};}
int2 makei(int x,int y){return {x,y};}
uint2 makeu(unsigned x,unsigned y){return {x,y};}
uint2 makeu(int2 i){return __builtin_convertvector(i,uint2);}
int2 trunc2(float2 p){return __builtin_convertvector(p,int2);}
float2 clamp(float2 x,float2 a,float2 b){return {clamp(x.x,a.x,b.x),clamp(x.y,a.y,b.y)};}
float2 floor(float2 v){return {floorf(v.x),floorf(v.y)};}
float3 floor(float3 v){return {floorf(v.x),floorf(v.y),floorf(v.z)};}
float2 fract(float2 v){return v-floor(v);}
float3 fract(float3 v){return v-floor(v);}
struct float2x2{
    float2 a,b;
    float2x2(float2 x,float2 y):a(x),b(y){}
    float2 operator*(float2 x)const{return a*x.x+b*x.y;}
};
float level(float x){return x;}
}
struct Globals {float4 eye,origin,sun,optics,canopy_origin,climate;};
struct Surface {float part;};
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
constexpr float HIGH=3760.f;
float2 marine_drift(const Globals& g){return {g.eye.w,-g.eye.w};}
unsigned width;
std::vector<uint32_t> trace;
void put(float x){
    if(!std::isfinite(x))std::abort();
    uint32_t v; memcpy(&v,&x,4);trace.push_back(v);
}
namespace metal{
template<class T,access A> struct texture2d {
    unsigned get_width(int)const{return width;}
    unsigned get_height(int)const{return width;}
    float4 read(uint2 xy,int lod)const{
        if(xy.x>=width || xy.y>=width || lod)std::abort();
        trace.push_back(xy.x);trace.push_back(xy.y);
        float v=float((xy.x*7127u+xy.y*1657u)%11033u)*.247f-72.f;
        return {v,0,0,1};
    }
    float4 sample(sampler,float2 uv,float lod)const{
        put(uv.x);put(uv.y);put(lod);
        return {fract(uv.x*23.3f-uv.y*5.4f),fract(uv.x*.3f+uv.y*11.7f),0,1};
    }
};
}
using Tex = metal::texture2d<float,metal::access::sample>;
using Samp = metal::sampler;
// @KERNELS
template<class H,class L>
int exerciseSchedule(const char* lib,H height,L light){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    constexpr unsigned widths[]={1024,1025,1537,4097,8193};
    constexpr float edge[]={-32000,-24576,-24575.998f,0,24575.998f,24576,32000};
    int splitBad=0,onBad=0,uvBad=0,valueBad=0,hbad=0,lbad=0,lake=0,cloud=0,guard=0,lower=0,upper=0,diag=0;
    for(int i=0;i<8192;i++){
        width=widths[i%5];
        float3 p={unit()*58000.f-29000.f,unit()*4500.f,unit()*58000.f-29000.f};
        if(i%4==0){p.x=edge[i%7];p.z=edge[(i/7)%7];}
        if(i%8==1){p.x=p.z=24576.f/float(width-1);}
        if(i%9==0)p.y=738.f;
        if(i%9==1)p.y=nextafterf(HIGH,-INFINITY);
        if(i%9==2)p.y=HIGH;
        Globals g={};g.eye.w=unit()*9120.f;g.sun={.42f,i%4==0?.001f:.23f,-.76f,i%3==0?0.f:1.f};
        g.climate.x=unit();
        Surface s={i%5==0?3.5f:7.f};
        lake+=s.part==7.f;
        std::vector<uint32_t> refH,refL;
        for(int variant=0;variant<3;++variant){
            trace.clear();
            put(height(variant,p.xz));
            if(trace.size()!=9)std::abort();
            if(!variant){
                refH=trace;
                float e=float(width-1);
                auto d=metal::fract(metal::clamp(p.xz*(e/49152.f)+float2(.5f*e),float2(0.f),float2(e-.001f)));
                lower+=d.x+d.y<1.f;upper+=d.x+d.y>1.f;diag+=d.x+d.y==1.f;
            }else if(refH!=trace)++hbad;
            trace.clear();
            put(light(variant,s,p,g));
            if(trace.size()!=16 && trace.size()!=25)std::abort();
            if(!variant){
                refL=trace;cloud+=trace.size()==25;guard+=trace.size()==16;
            }else if(refL!=trace){
                splitBad+=variant==1;onBad+=variant==2;
                uvBad+=trace.size()!=refL.size() || !std::equal(trace.begin(),trace.end()-1,refL.begin());
                valueBad+=trace.back()!=refL.back();
                if(lbad++==0){
                    auto j=std::mismatch(trace.begin(),trace.end(),refL.begin(),refL.end()).first-trace.begin();
                    std::printf("first light divergence i=%d variant=%d at=%ld/%zu A=%08x B=%08x\n",i,variant,long(j),refL.size(),j<refL.size()?refL[j]:0,j<trace.size()?trace[j]:0);
                }
            }
        }
    }
    std::printf("%s N=8192 A/split/on bed mismatch=%d lower/diagonal/upper=%d/%d/%d light mismatch=%d lake=%d original_other=%d 5/8-sample paths=%d/%d\n",
                lib,hbad,lower,diag,upper,lbad,lake,8192-lake,guard,cloud);
    std::printf("light splitBad=%d onBad=%d UV/LOD=%d output=%d\n",splitBad,onBad,uvBad,valueBad);
    return hbad || lbad || !lower || !upper || !diag || !guard;
}
int main(){
    int rc=0;
    // @RUN
    return rc;
}
