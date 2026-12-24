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
struct Surface {float3 p,n;float4 paint;};
enum { PERIOD_PURPLE_SKY=1, PERIOD_STRONG_WAVES=16, PERIOD_LIT_WATER=2, PERIOD_COAST_SPRAY=4 };
constexpr float HIGH=3760.f;

unsigned width;
std::vector<uint32_t> trace,addresses;
unsigned firstRead;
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
        if(addresses.empty())firstRead=trace.size()/3;
        addresses.push_back(xy.x);addresses.push_back(xy.y);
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
using PathFn=void(*)(Surface,float3,float,float,const Globals&,Tex,Samp,Tex);
using Predicate=bool(*)(const Globals&);
int exerciseSchedule(const char* lib,std::initializer_list<PathFn> paths,Predicate sunset,Predicate afterglow){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    constexpr unsigned widths[]={1024,1025,1537,4097,8193};
    constexpr float edge[]={-32000,-24576,-24575.998f,0,24575.998f,24576,32000};
    int bad[4]={},lower=0,upper=0,diag=0,guard=0,cloud=0,dusk=0,purple=0,sunsetN=0,afterN=0,moved=0;
    for(int i=0;i<8192;i++){
        width=widths[i%5];
        float3 p={unit()*58000.f-29000.f,unit()*4500.f,unit()*58000.f-29000.f};
        if(i%4==0){p.x=edge[i%7];p.z=edge[(i/7)%7];}
        if(i%8==1){p.x=p.z=24576.f/float(width-1);}
        if(i%9==0)p.y=738.f;
        if(i%9==1)p.y=nextafterf(HIGH,-INFINITY);
        if(i%9==2)p.y=HIGH;
        Globals g={};
        g.eye.w=unit()*9120.f;
        int period=(i/7)%4;
        g.sun={.42f,period==1?.162f:.23f,-.76f,period==0?1.f:period==1?.24f:0.f};
        g.canopy_origin.w=period==2?23.f:0.f;
        g.optics.z=unit();g.optics.w=-unit();g.climate.x=unit();
        dusk+=g.sun.w==.24f;purple+=(unsigned(g.canopy_origin.w)&1u)!=0;
        sunsetN+=sunset(g);afterN+=afterglow(g);
        Surface s={{unit()*250,-1-unit()*130,unit()*360},{.1f,i%2?1.f:-1.f,.05f},{unit(),unit(),unit()*6.f,unit()}};
        float d=metal::length(s.p),fp=.3f+unit()*5.f;
        std::vector<uint32_t> ref,addr;
        unsigned pos=0;int variant=0;
        for(auto call:paths){
            trace.clear();addresses.clear();
            call(s,p,d,fp,g,Tex{},Samp{},Tex{});
            if(addresses.size()!=8 || (trace.size()!=51 && trace.size()!=60))std::abort();
            if(!variant){
                ref=trace;addr=addresses;pos=firstRead;
                guard+=pos==15;cloud+=pos==18;
                float e=float(width-1);
                auto delta=metal::fract(metal::clamp(p.xz*(e/49152.f)+float2(.5f*e),float2(0.f),float2(e-.001f)));
                lower+=delta.x+delta.y<1.f;upper+=delta.x+delta.y>1.f;diag+=delta.x+delta.y==1.f;
            }else{
                if(ref!=trace || addr!=addresses || firstRead+(variant==3?10:0)!=pos){
                    if(!bad[variant]++)std::printf("mismatch sample=%d variant=%d at=%ld/%zu pos=%u/%u\n",i,variant,
                       long(std::mismatch(ref.begin(),ref.end(),trace.begin(),trace.end()).first-ref.begin()),ref.size(),pos,firstRead);
                }
                moved+=variant==3 && firstRead+10==pos;
            }
            ++variant;
        }
    }
    std::printf("%s N=8192 host split/address/prefetch mismatch=%d/%d/%d lower/diagonal/upper=%d/%d/%d beforeRead15/18=%d/%d moved10=%d sunW.24=%d purpleFlag=%d sunset=%d afterglow=%d\n",
        lib,bad[1],bad[2],bad[3],lower,diag,upper,guard,cloud,moved,dusk,purple,sunsetN,afterN);
    return bad[1] || bad[2] || bad[3] || !lower || !upper || !diag || !guard || !dusk || !purple ||
        guard+cloud!=8192 || moved!=8192 || (!std::strcmp(lib,"hardware") && (!sunsetN || !afterN));
}
int main(){
    int rc=0;
    // @RUN
    return rc;
}
