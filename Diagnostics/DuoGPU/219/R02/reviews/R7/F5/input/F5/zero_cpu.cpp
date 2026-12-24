// CPU only. One target group per translation unit. No Metal code path or switch.
#include <cassert>
constexpr bool lakeMode=@LAKE;
uint bits(float v){uint u;memcpy(&u,&v,4);return u;}
// Texture format and explicit LOD are properties checked by zero.py.
// This experiment is restricted to the bounded, finite fixture inputs.
bool canSkip(float x){return x==0.f;}
struct Sample {int target;uint u,v,level,value;
    bool operator==(const Sample& b)const{
        return target==b.target && u==b.u && v==b.v && level==b.level && value==b.value;
    }
};
struct Capture{
    float rapid=0,riff=0,white=0,product=0,initial=0,foam=0,burst=0,froth=0,spray=0,weight=0;
    bool falls=false;
    float2 pivot={};
    float3 normal={},ray={},surface={};
    float4 out={};
    std::vector<Sample> reads;
    std::vector<uint> other;
}obs;
int target;
template<class T,metal::access A> float4 metal::texture2d<T,A>::sample(sampler,float2 uv,float lod)const{
    assert(id==1 && lod==0 && std::isfinite(uv.x) && std::isfinite(uv.y));
    // Deterministic finite UNORM surrogate. Coordinates use the original noise() expression.
    uint j=(bits(uv.x)*2654435761u+bits(uv.y)*97u)>>24;
    float v=float(j)/255.f;
    obs.reads.push_back({target,bits(uv.x),bits(uv.y),bits(lod),bits(v)});
    return {v,0,0,1};
}
// @KERNELS
bool diff(float a,float b){assert(std::isfinite(a)&&std::isfinite(b));return bits(a)!=bits(b);}
bool diff(float3 a,float3 b){return diff(a.x,b.x)||diff(a.y,b.y)||diff(a.z,b.z);}
struct Delta{
    int texture=0,dead=0,active=0,gate=0,riff=0,term=0,foam=0,normal=0,ray=0,surface=0,other=0,out=0,any=0;
    void add(const Capture& a,const Capture& b,bool skip){
        auto inputs=a.reads;
        if(skip)inputs.erase(std::remove_if(inputs.begin(),inputs.end(),[](Sample x){return x.target!=0;}),inputs.end());
        bool u=inputs!=b.reads;
        bool temp=diff(a.white,b.white)||diff(a.spray,b.spray);
        bool g=diff(a.rapid,b.rapid)||diff(a.froth,b.froth)||diff(a.burst,b.burst);
        bool r=diff(a.riff,b.riff);
        bool t=diff(a.product,b.product)||diff(a.weight,b.weight);
        bool f=diff(a.initial,b.initial)||diff(a.foam,b.foam);
        bool n=diff(a.normal,b.normal),q=diff(a.ray,b.ray),s=diff(a.surface,b.surface);
        bool o=diff(a.out.xyz,b.out.xyz)||diff(a.out.w,b.out.w),e=a.other!=b.other;
        texture+=u;dead+=skip&&temp;active+=!skip&&temp;gate+=g;riff+=r;term+=t;foam+=f;
        normal+=n;ray+=q;surface+=s;other+=e;out+=o;
        any+=u||(!skip&&temp)||g||r||t||f||n||q||s||e||o;
    }
    void print(const char* mode)const{
        std::printf(" %s liveAny=%d retainedSamples=%d deadWhiteOrSpray=%d activeWhiteOrSpray=%d gate=%d riffles=%d weighted=%d foam=%d normal=%d ray=%d surface=%d otherEvents=%d output=%d\n",
          mode,any,texture,dead,active,gate,riff,term,foam,normal,ray,surface,other,out);
    }
};
template <typename Fn>void run(const char* lib,int slot,Fn a,Fn split,Fn on){
    std::mt19937 rng(219);
    auto unit=[&](){return (rng()>>8)*(1.f/16777216.f);};
    float x[]={-0.f,0.f,-.1f,.29f,.999f,1.f,.85f,.41f};
    float y[]={0,.06f,nextafterf(.06f,0),nextafterf(.06f,1),.42f,1.5f,3.f,.8f};
    float w[]={.5f,nextafterf(.5f,1),1.f,1.01f,nextafterf(1.01f,2),1.16f,1.8f,.3f};
    float2 pivots[]={{3276,-4989},{9048,-4722},{5071,-7345},{5637,-4207}};
    Delta control,experiment;
    int skips=0,reads[3]={},rp=0,rn=0,tiny=0,inside=0,mask=0,threshold=0,nonzeroGate=0;
    washCalls=0;
    for(int i=0;i<8192;i++){
        int k=(i/512)%4,period=slot==0?(i/256)%4:slot==1?0:slot==2?1:3;
        float2 xz=pivots[k]+float2{unit()*10,unit()*8};
        if(i>=4096)xz={unit()*49000-24500,unit()*49000-24500};
        float3 p={xz.x,i%2==0?738.f:unit()*400,xz.y};
        float d=i%3?300:1960;
        float4 paint={x[i%8],y[(i/8)%8],unit()*6,w[(i/64)%8]};
        threshold+=paint.y==.06f;
        Surface surface={{3,-.5f*d,2},{0,1,0},paint};
        Globals g={};g.eye={10,30,8,unit()*10000};g.optics.x=1;
        g.sun={.5f,.22f,-.8f,period==0?1.f:period==1?.24f:0.f};
        g.canopy_origin.w=period==2?23.f:0;
        bedHeight=p.y-(i%2?.15f:6.f);hitWeight=unit();
        auto execute=[&](Fn call,int index){
            obs=Capture{};events.clear();target=0;
            obs.out=call(surface,p,d,.4f,.8f,.75f,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},
                     type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
            obs.other=events;
            for(auto z:obs.reads)reads[index]+=z.target!=0;
            return obs;
        };
        Capture ref=execute(a,0),base=execute(split,1),trial=execute(on,2);
        assert(ref.falls==(paint.w>.5f));
        if(ref.falls && i<4096){
            assert(ref.pivot.x==pivots[k].x && ref.pivot.y==pivots[k].y);
            mask|=1<<k;
        }
        if(ref.falls && ref.burst<=.01f)assert(ref.froth==0);
        rp+=bits(ref.rapid)==0;rn+=bits(ref.rapid)==0x80000000u;
        float gate=lakeMode?ref.rapid:ref.froth;
        inside+=ref.falls;nonzeroGate+=gate!=0;
        tiny+=gate!=0 && std::abs(gate)<1e-5f;
        bool skip=(lakeMode||ref.falls)&&canSkip(gate);
        skips+=skip;
        if(skip && !experiment.dead && (diff(ref.white,trial.white)||diff(ref.spray,trial.spray))){
            std::printf("first unused change i=%d gate=%08x original=%08x placeholder=%08x weighted=%08x/%08x\n",
               i,bits(gate),bits(lakeMode?ref.white:ref.spray),bits(lakeMode?trial.white:trial.spray),
               bits(lakeMode?ref.product:ref.weight),bits(lakeMode?trial.product:trial.weight));
        }
        if(!experiment.out && (diff(ref.out.xyz,trial.out.xyz)||diff(ref.out.w,trial.out.w))){
            for(int j=0;j<4;++j)if(diff(ref.out[j],trial.out[j])){
                std::printf("first output change i=%d lane=%d gate=%08x skip=%d A=%08x split=%08x on=%08x\n",
                            i,j,bits(gate),int(skip),bits(ref.out[j]),bits(base.out[j]),bits(trial.out[j]));
                break;
            }
        }
        control.add(ref,base,false);experiment.add(ref,trial,skip);
    }
    #ifndef __FAST_MATH__
    assert(rp && rn);
#endif
    assert(skips && nonzeroGate && threshold && mask==15 && (slot!=0||washCalls));
    assert(reads[0]==(lakeMode?8192*3:inside) && reads[1]==reads[0]);
    std::printf("%s N=8192 rapid(+0/-0)=%d/%d y=.06=%d falls=%d pivots=%d washCallsAll=%d tinyNonzero=%d skip=%d targetReads=%d/%d/%d\n",
        lib,rp,rn,threshold,inside,mask,washCalls,tiny,skips,reads[0],reads[1],reads[2]);
    control.print("split");experiment.print("on");
    #ifndef __FAST_MATH__
    assert(reads[2]==reads[0]-(lakeMode?3:1)*skips && !control.any && !control.dead && experiment.dead);
#else
    std::printf(" fast-math stress only: splitDelta=%d readCountDelta=%d signedZeroNotGuaranteed=1\n",
                control.any,reads[2]-reads[0]+(lakeMode?3:1)*skips);
#endif
    if(experiment.any || experiment.dead)
        std::printf(" HOLD %s: original intermediate or live bit pattern changed\n",lib);
}
int main(){
#ifndef __FAST_MATH__
    assert(canSkip(+0.f)&&canSkip(-0.f)&&!canSkip(nextafterf(0,1))&&!canSkip(-1.e-9f));
    assert(!canSkip(NAN)&&!canSkip(INFINITY));
    volatile float z=0.f,bad=-1.f,inf=INFINITY;
    assert(bits(z*bad)!=bits(z*0.f) && std::isnan(z*inf));
    std::printf("IEEE CPU only: +/-0, adjacent nonzero and NaN gate. Negative and infinite operands are counterexamples.\n");
#else
    std::printf("CPU fast-math finite samples only. No IEEE signed-zero or nonfinite assertions. Not Metal.\n");
#endif
    // @RUN
}
