// The proof is scoped to the frozen layout and a small, explicit test domain.
// A changed generation may call its full current reference, never use this shortcut.
#include <cassert>
struct State{
    unsigned scene=218,layout=218;
    bool canonical=true,validFrame=true,nondegenerate=true;
} snapshot;
struct Pair{float h,c;bool fast;};
Pair seen;
bool took;
float packetX;
float3 mirror,normal;
uint bits(float f){uint u;memcpy(&u,&f,4);return u;}
bool same(Pair a,Pair b){return bits(a.h)==bits(b.h)&&bits(a.c)==bits(b.c);}
bool bounded(float v,float lim){return std::isfinite(v)&&std::abs(v)<=lim;}
bool admit(float3 p,float wave,State s){
    return s.scene==s.layout && s.canonical && s.validFrame && s.nondegenerate &&
        bounded(p.x,32768) && bounded(p.y,32768) && bounded(p.z,32768) &&
        bounded(wave,1) && std::abs(p.x+7936.f)>=32.f;
}
Pair full(float3 p_72,float3 _e263){
    // @FULL
    return {hull_ao,contact_2,false};
}
Pair upper(){
    // @SATURATED
    return {hull_ao,contact_2,true};
}
Pair evaluate(float3 p,float3 wave,bool on,State s){
    if(on && admit(p,wave.x,s))return upper();
    return full(p,wave);
}
void directed(){
    int n=0,far=0,guards=0,centres=0,halves=0;
    auto probe=[&](float3 p,float wave,bool expect,State s=State{}){
        float3 w={wave,0,0};
        Pair a=full(p,w),b=evaluate(p,w,true,s);
        assert(b.fast==expect && same(a,b));
        ++n;far+=b.fast;
        return b;
    };
    for(float sign:{-1.f,1.f}){
        float edge=-7936+sign*32;
        for(float x:{nextafterf(edge,-65536.f),edge,nextafterf(edge,65536.f)})
        for(float z:{4905.2f,4908.f,4912.f,4916.f,4948.f,4980.f})
        for(float w:{-1.f,0.f,1.f,nextafterf(1.f,0),nextafterf(-1.f,0),
                     nextafterf(1.f,65536.f),nextafterf(-1.f,-65536.f)}){
            bool xOK=sign>0?x>=edge:x<=edge;
            probe(float3{x,738,z},w,xOK&&w>=-1&&w<=1);
        }
        for(int axis=0;axis<3;++axis){
            float3 p={edge,738,4912};
            p[axis]=sign*32768;probe(p,0,true);
            p[axis]=nextafterf(p[axis],sign*65536.f);probe(p,0,false);
        }
        // Hull-only and stale-local-origin mutants both erase real pier contact.
        float3 end={-7936+sign*17,738,4912};
        Pair orig=probe(end,0,false);
        assert(!same(orig,upper()) && std::abs(end.x+7936.f)>12);
        float3 cameraLocal=end-float3{sign*2048,0,-512};
        assert(admit(cameraLocal,0,State{}) && !same(orig,upper()));
        // Translated layout, using the inverse translation as the current exact reference.
        float3 shift={sign*16384,0,-8192},now=end+shift;
        State moved{219,219,false,true,true};
        auto current=[&](float3 world,State s){
            if(admit(world,0,s))return upper();
            return full(world-shift,float3(0));
        };
        assert(same(current(now,moved),orig) && !same(current(now,State{}),orig));
        assert(same(current(end,moved),upper()) && !same(current(end,moved),orig));
    }
    for(int i=0;i<=10;++i){
        float x=-7936+4.8f*(i*.5f-2.5f);
        for(float px:{nextafterf(x,-65536.f),x,nextafterf(x,65536.f)}){
            Pair b=probe(float3{px,738,4905.2f},0,false);
            if(i%2)++halves;else{assert(b.h<1);++centres;}
        }
    }
    for(float x:{-7954.f,-7918.f,-7938.5f,-7933.5f})
        for(float z:{4908.f,4912.f,4916.f,4980.f})probe(float3{x,738,z},0,false);
    for(State invalid:{State{219,218},State{219,219,false},State{218,218,true,false},
                       State{218,218,true,true,false}}){
        probe(float3{1024,0,4912},0,false,invalid);++guards;
    }
    // Large wave invalidates the bound even at exactly 32 m.
    assert(!same(probe(float3{-7904,738,4912},-32,false),upper()));
    int rejected=0;
#ifndef __FAST_MATH__
    for(float v:{NAN,INFINITY,-INFINITY})for(int k=0;k<4;++k){
        float3 p={1024,738,4912},w={0,0,0};
        if(k<3)p[k]=v;else w.x=v;
        assert(!evaluate(p,w,true,State{}).fast);++rejected; // no claim on invalid reference value
    }
#endif
    std::printf("contact directed=%d far=%d centers=%d halfSlots=%d invalidState=%d nonfiniteFallback=%d hullOnly/localOrigin/movedLayout/largeWave mutants detected\n",
                n,far,centres,halves,guards,rejected);
}
// @KERNELS
struct Capture{
    Pair ao;
    float wave;
    float3 n,r;
    float4 out;
    std::vector<uint> events;
    int hits;
};
struct Delta{
    int ao=0,wave=0,normal=0,ray=0,out=0,events=0,hits=0;
    int changed=0,fastChanged=0,preFog=0,farAO=0,farOut=0;
    void add(int index,const char* tag,const Capture& a,const Capture& b){
        int before=ao+wave+normal+ray+out+events+hits;

        // Last seven words are fog marker, color, position. All service calls precede it.
        for(auto stream:{&a.events,&b.events})
            assert(stream->size()>=7 && (*stream)[stream->size()-7]==bits(10.f));
        preFog+=a.events.size()!=b.events.size() ||
                !std::equal(a.events.begin(),a.events.end()-7,b.events.begin());
        farAO+=b.ao.fast&&!same(a.ao,b.ao);
        farOut+=b.ao.fast&&memcmp(&a.out,&b.out,16)!=0;
        if(!out && memcmp(&a.out,&b.out,16)!=0){
            for(int j=0;j<4;++j)if(bits(a.out[j])!=bits(b.out[j])){
                std::printf(" first output %s i=%d fast=%d lane=%d out=%08x/%08x packet=%08x/%08x hull=%08x/%08x contact=%08x/%08x\n",
                    tag,index,int(b.ao.fast),j,bits(a.out[j]),bits(b.out[j]),bits(a.wave),bits(b.wave),
                    bits(a.ao.h),bits(b.ao.h),bits(a.ao.c),bits(b.ao.c));
                break;
            }
        }
        ao+=!same(a.ao,b.ao);wave+=bits(a.wave)!=bits(b.wave);
        normal+=memcmp(&a.n,&b.n,12)!=0;ray+=memcmp(&a.r,&b.r,12)!=0;
        out+=memcmp(&a.out,&b.out,16)!=0;events+=a.events!=b.events;hits+=a.hits!=b.hits;
        if(before!=ao+wave+normal+ray+out+events+hits){
            if(!changed)std::printf(" first %s i=%d fast=%d packet=%08x/%08x hull=%08x/%08x contact=%08x/%08x\n",
                tag,index,int(b.ao.fast),bits(a.wave),bits(b.wave),bits(a.ao.h),bits(b.ao.h),bits(a.ao.c),bits(b.ao.c));
            ++changed;fastChanged+=b.ao.fast;
        }
    }
    void report(const char* tag){
        std::printf(" %s delta AO=%d wave=%d normal=%d ray=%d output=%d eventTrace=%d callCount=%d\n",
                    tag,ao,wave,normal,ray,out,events,hits);
        std::printf(" %s beforeFog=%d farAO=%d farOut=%d\n",tag,preFog,farAO,farOut);
        std::printf(" %s changed=%d onFar=%d onFallback=%d %s\n",tag,changed,fastChanged,changed-fastChanged,
                    changed?"HOLD divergence":"no delta in sample");
#ifndef __OPTIMIZE__
        assert(!changed);
#endif
    }
};
template<class Fn>void run(const char* lib,int slot,Fn a,Fn split,Fn on){
    Delta ds,dt;
    int far=0,contacts=0,hits=0,forced=0;
    for(int i=0;i<4096;++i){
        float side=i%2?-1.f:1.f,edge=-7936+side*32;
        float xs[]={nextafterf(edge,-65536.f),edge,nextafterf(edge,65536.f),
                    -7936+side*17,-7936+4.8f*((i/16)%6-2.5f),-7936+4.8f*((i/16)%5-2.f),
                    side*20000,-7936.f};
        float zs[]={4905.2f,4912,4908,4916,4948,4980,18000,-20000};
        float3 p={xs[(i/2)%8],738,zs[(i/96)%8]};
        Globals g={};g.origin={i%3?0.f:2048.f,0,-512,0};
        float3 local=p-g.origin.xyz;
        g.eye.xyz=local+float3{8,120,12};g.eye.w=.13f*i;g.optics.x=i%11?1:0;
        g.sun={.5f,.22f,-.8f,slot==1?1.f:slot==2?.24f:0.f};
        Surface surf={local,{0,1,0},{.42f,.28f,1.2f,i%4?.3f:1.01f}};
        bedHeight=737;hitWeight=.7f;
        snapshot=State{};if(i%13==0)snapshot.layout=217;
        auto exec=[&](Fn f){
            events.clear();sceneCalls=0;took=false;
            float4 out=f(surf,p,121,.4f,.8f,.75f,g,Tex{1},Samp{},Tex{2},Tex{3},Tex{4},
                         type_15{5},AS{6},AS{7},type_15{8},AS{9},Tex{10},_mslBufferSizes{});
            return Capture{seen,packetX,normal,mirror,out,events,sceneCalls};
        };
        auto ref=exec(a),base=exec(split),trial=exec(on);
        assert(!ref.ao.fast && !base.ao.fast && trial.ao.fast==admit(p,trial.wave,snapshot));
        assert(ref.hits==int(g.optics.x>.5f) && !ref.events.empty());
        for(int j=0;j<4;++j)assert(std::isfinite(ref.out[j]));
        far+=trial.ao.fast;contacts+=ref.ao.c<1;hits+=ref.hits;
        forced+=i%13==0 && std::abs(p.x+7936.f)>=32 && !trial.ao.fast;
        ds.add(i,"split",ref,base);dt.add(i,"on",ref,trial);
    }
    assert(far && contacts && hits && forced);
    std::printf("%s N=4096 fast=%d contact=%d rayCalls=%d staleFallback=%d\n",lib,far,contacts,hits,forced);
    ds.report("split");dt.report("on");
}
int main(){
    directed();
    // @CALLS
}
