
static int errData(const reuse::F4RockData& a,const reuse::F4RockData& b) {
    return delta(a.patina,b.patina)+delta(a.stone,b.stone)+delta(a.noise110,b.noise110)+
           delta(a.noise82,b.noise82)+delta(a.splits,b.splits)+delta(a.ledge,b.ledge);
}
static float detail(float foot,const reuse::F4RockData& r) {
    return 1.f+((1.f-smoothstep(.7f,6.f,foot))*((.59f*(r.noise110-.5f))+(.34f*(r.noise82-.5f))));
}
struct Result {float3 normal,albedo;float vis;float4 rgb;Trace calls;};
static bool sameUV(const Trace& a,const Trace& b) {
    return a.count==b.count && std::equal(a.samples,a.samples+a.count,b.samples);
}
static bool minusTen(const Trace& a,const Trace& b,const Trace& removed) {
    if(a.count!=b.count+10 || removed.count!=10)return false;
    for(int i=0;i<=b.count;++i) {
        if(!std::equal(removed.samples,removed.samples+10,a.samples+i)) continue;
        if(std::equal(a.samples,a.samples+i,b.samples) &&
            std::equal(a.samples+i+10,a.samples+a.count,b.samples+i))return true;
    }
    return false;
}
int main() {
    int cases=0,eligible=0,night=0,airport=0,ranges=0,nearErr=0,farErr=0,uvErr=0;
    int samples=0,mid=0,wrong=0,fineErr=0,splitErr=0,onErr=0,nErr=0,chainUV=0,removed=0,visErr=0;
    int albedoErr=0,diagNear=0,diagFar=0,rawUV=0,pairUV=0,splitUV=0;
    int splitAlbedo=0,splitNormal=0,splitVis=0;
    float2 sites[]={v2(-6800,4340),v2(8920,-7930),v2(2160,-2430),v2(1160,6200),
                    v2(-401,-1240),v2(24576,-24576),v2(8,8),v2(-2197,603)};
    const float heights[]={.2f,1.f,2.48f,738.f,1264.f,1340.f,1600.f,1860.f};
    const float distances[]={2170.f,2800.f,3290.f,3560.f,4692.308f,5180.f};
    const float foots[]={.5f,.7f,1.8f,6.f,6.1f};
    for(auto site:sites)for(float y:heights)for(float d0:distances)for(float f:foots)
    for(int j=0;j<3;++j)for(int gen:{1,2,3,2,1}) {
        ++cases;
        float dist=edge(d0,j);
        float3 p=v3(edge(site.x,j),edge(y,j),edge(site.y,(j+1)%3));
        Globals g={};g.origin={30,40,50,0};g.eye.xyz=(p-g.origin.xyz)-v3(dist,0,0);
        g.sun={.15f,.25f,.68f,gen==1?1.f:gen==2?.24f:0.f};g.climate.x=gen*.25f;
        g.pavement.inner[0]={1160,6200,47,1620};g.parallel_field={300,1538,780,32};
        Surface s={};s.local=p;s.p=p-g.origin.xyz;
        s.n=(gen==1?v3(0,1,0):normalize(v3(.8f,.36f,.48f)));
        s.paint={.2f,.7f,.3f,.16f*gen};width=v3(edge(f,j),0,0);
        type_15 table={p,gen==2};g.canopy_origin.x=float(table.base+16384);
        Tex tex={256,unsigned(gen)};sampler smp;_mslBufferSizes sizes;
        float nearFoot=max(.01f,length(width));
        float farFoot=length((p-g.origin.xyz)-g.eye.xyz)*.0013f;
        Details shortD={},longD={};
        trace={};auto shortRGB=observe(shortD,p,nearFoot,tex,smp);Trace originalTrace=trace;
        trace={};auto longRGB=observe(longD,p,farFoot,tex,smp);
        assert(originalTrace.count==10 && trace.count==10);
        uvErr+=!sameUV(originalTrace,trace);
        for(int k=0;k<10;k++) samples+=delta(shortD.v[k],longD.v[k]);
        reuse::F4RockData r={};trace={};
        auto near= reuse::f4PairNear(r,p,nearFoot,tex,smp);Trace pairTrace=trace;
        uvErr+=!sameUV(originalTrace,trace);
        auto far=reuse::f4PairFar(r,farFoot);
        assert(trace.count==10);
        mid+=errData(shortD.rock,longD.rock)+errData(shortD.rock,r);
        fineErr+=delta(shortD.fine,detail(nearFoot,r))+delta(longD.fine,detail(farFoot,r));
        trace={};auto a=base::crags(p,nearFoot,tex,smp);Trace uninstrumented=trace;
        uvErr+=!sameUV(originalTrace,trace);
        trace={};auto b=base::crags(p,farFoot,tex,smp);Trace expectedFar=trace;
        uvErr+=!sameUV(originalTrace,trace);
        rawUV+=!sameUV(uninstrumented,trace);
        pairUV+=!sameUV(uninstrumented,pairTrace);
        nearErr+=delta(a,near);farErr+=delta(b,far);
        diagNear+=delta(shortRGB,a);diagFar+=delta(longRGB,b);
        if(f==.5f && d0==4692.308f) {
            trace={};auto naive=base::crags(p,.5f,tex,smp);
            trace={};auto target=base::crags(p,6.1f,tex,smp);
            wrong+=!!delta(naive,target);
        }
        if(nightDispatch(g)) {++night;continue;}
        auto q=p.xz-g.pavement.inner[0].xy;
        if(abs(q.x+150.f)<710.f && abs(q.y)<2210.f) {++airport;continue;}
        if(!(dist>2170.f && dist<5180.f)) {++ranges;continue;}
        ++eligible;
        auto run=[&](auto fn) {
            Result v={};v.normal=s.n;v.vis=.83f;trace={};widths=0;
            v.rgb=fn(s,v.normal,v.albedo,dist,v.vis,g,tex,smp,table,sizes);
            assert(widths==2);v.calls=trace;return v;
        };
        auto ref=run(reference::path),ctrl=run(control::path),opt=run(reuse::path);
        splitErr+=delta(ref.rgb,ctrl.rgb);
        int diff=delta(ref.rgb,opt.rgb);
        if(diff && !onErr)std::printf("first pair i=%d p=%a,%a,%a fp=%a scale=%a rgb=%08x/%08x %08x/%08x %08x/%08x\n",
             cases,p.x,p.y,p.z,nearFoot,farFoot,bits(ref.rgb.x),bits(opt.rgb.x),bits(ref.rgb.y),bits(opt.rgb.y),bits(ref.rgb.z),bits(opt.rgb.z));
        onErr+=diff;nErr+=delta(ref.normal,opt.normal);splitNormal+=delta(ref.normal,ctrl.normal);
        albedoErr+=delta(ref.albedo,opt.albedo);splitAlbedo+=delta(ref.albedo,ctrl.albedo);
        visErr+=delta(ref.vis,opt.vis);splitVis+=delta(ref.vis,ctrl.vis);
        splitUV+=!sameUV(ref.calls,ctrl.calls);
        chainUV+=!minusTen(ref.calls,opt.calls,expectedFar);
        removed+=ref.calls.count-opt.calls.count;
    }
    std::printf("cases=%d eligible=%d night=%d airport=%d ranges=%d wrongRGB=%d removed=%d\n",
                cases,eligible,night,airport,ranges,wrong,removed);
    std::printf("crags uv=%d sample=%d payload=%d fine=%d near=%d far=%d\n",uvErr,samples,mid,fineErr,nearErr,farErr);
    std::printf("direct nearFarUV=%d nearPairUV=%d diagNear=%d diagFar=%d\n",rawUV,pairUV,diagNear,diagFar);
    std::printf("control normal=%d albedo=%d visibility=%d orderedUV=%d\n",splitNormal,splitAlbedo,splitVis,splitUV);
    std::printf("path split=%d on=%d normal=%d albedo=%d visibility=%d orderedUV=%d\n",
                splitErr,onErr,nErr,albedoErr,visErr,chainUV);
    assert(eligible+night+airport+ranges==cases && wrong>0 && removed==10*eligible);
#ifndef PROBE
    assert(!(splitNormal+splitAlbedo+splitVis+splitUV+diagNear+diagFar+rawUV+pairUV+splitErr+onErr+nErr+albedoErr+visErr+chainUV+uvErr+samples+mid+fineErr+nearErr+farErr));
#endif
}
