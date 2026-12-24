// A winning terrain hit is supplied. No intersections or renderer are simulated.
static int cases, counts[5], splitErr, onErr, normals, waterErr, addressErr, unshared;
static int centerErr, gradientErr, steep, shoreErr, cuts, mixed, threeD, diagonal, offscreen;
static int gate[4][2][3]={};

static bool addresses(Trace a,Trace b) {
    std::sort(a.addresses,a.addresses+a.reads);
    std::sort(b.addresses,b.addresses+b.reads);
    auto endA=std::unique(a.addresses,a.addresses+a.reads);
    auto endB=std::unique(b.addresses,b.addresses+b.reads);
    return endA-a.addresses==endB-b.addresses && std::equal(a.addresses,endA,b.addresses);
}
static void crossCheck(float2 p,Tex height,bool requireSlope=false) {
    float2 step={16,0};
    trace={};
    float h=bed(p,height);
    float dx=bed(p+step,height)-bed(p-step,height);
    float dz=bed(p+step.yx,height)-bed(p-step.yx,height);
    Trace baseline=trace;
    trace={};
    auto q=glass::f4GlassBed(p,height);
    centerErr+=delta(h,q.h);
    gradientErr+=delta(dx,q.dx)+delta(dz,q.dz);
    normals+=delta(normalize(v3(-dx,32,-dz)),normalize(v3(-q.dx,32,-q.dz)));
    addressErr+=!addresses(baseline,trace);
    shoreErr+=(h<.2f)!=(q.h<.2f);
    shoreErr+=(h>.2f && h<90.f)!=(q.h>.2f && q.h<90.f);
    if(requireSlope) {
        assert(dx!=0.f && dz!=0.f && delta(h,height.value)==0);
        ++steep;
    }
}
static void hit(float3 o,float3 r,float d,Tex height,int period,bool checkWater) {
    Globals g={};g.sun={.4f,.52f,.71f,period==0?1.f:period==1?.24f:0.f};
    g.climate.x=(height.epoch%9)*.125f;g.canopy_origin.w=period==2?9.f:8.f;
    g.night=period==3;g.ridges=true;
    Tex tex={256,height.epoch},ridge={1024,height.epoch+9};
    sampler smp;
    trace={};auto a=terrainReturn(o,r,d,false,g,tex,smp,height,ridge);Trace ref=trace;
    trace={};auto s=control::f4GlassReturn(o,r,d,false,g,tex,smp,height,ridge);
    splitErr+=delta(a,s);
    trace={};auto b=glass::f4GlassReturn(o,r,d,false,g,tex,smp,height,ridge);
    onErr+=delta(a,b);
    addressErr+=!addresses(ref,trace);
    assert(ref.reads==20 && trace.reads>=12 && trace.reads<=20 && trace.reads%2==0);
    ++counts[(trace.reads-12)/2];ref.check(trace);
    if(height.side!=height.get_height() || height.side<3) {
        assert(trace.reads==20);++unshared;
    }
    if(checkWater) {
        trace={};auto wa=terrainReturn(o,r,d,true,g,tex,smp,height,ridge);Trace w=trace;
        trace={};auto wb=glass::f4GlassReturn(o,r,d,true,g,tex,smp,height,ridge);
        waterErr+=delta(wa,wb);assert(trace.reads==20 && addresses(w,trace));w.check(trace);
        ++cuts;
    }
    if(r.x!=0 && r.y!=0 && r.z!=0) ++threeD;
    ++cases;
}
int main() {
    // Deliberately wrong reassociation. Must fail independently of compiler flags.
    volatile float x=-16368.0009765625f;
    volatile float xm=x-16.f;
    float expected=xm*.0625f+1536.f;
    float wrong=std::fma(float(x),.0625f,1535.f);
    assert(int(expected)==512 && int(wrong)==511);
    Tex h={3073,11};float2 p=v2(float(x),2.25f);
    trace={};auto tested=glass::f4GlassBed(p,h);
    Trace seen=trace;
    bool seen511=false;
    for(int i=0;i<seen.reads;i++) seen511|=(seen.addresses[i]>>32)==511;
    trace={};float2 step={16.f,0.f};
    bed(p,h);bed(p+step,h);bed(p-step,h);bed(p+step.yx,h);bed(p-step.yx,h);
    bool baseline511=false;
    for(int i=0;i<trace.reads;i++) baseline511|=(trace.addresses[i]>>32)==511;
    addressErr+=!addresses(trace,seen);
#if defined(BARRIER) || !defined(PROBE)
    assert(!seen511 && seen.reads==14);
#endif
    std::printf("negative reassociation %08x -> %08x cells %d/%d, base511=%d candidate511=%d reads=%d\n",
                bits(expected),bits(wrong),int(expected),int(wrong),baseline511,seen511,seen.reads);
    for(float x0:{-8192.0009765625f,-16368.0009765625f,-8176.0009765625f,8207.998046875f})
        for(int j=0;j<3;j++) for(int a=0;a<2;a++) {
            auto q=a?v2(2.25f,edge(x0,j)):v2(edge(x0,j),2.25f);
            crossCheck(q,h);
#if defined(BARRIER) || !defined(PROBE)
            if(j==0)assert(trace.reads==14);
#endif
            ++mixed;
        }
    for(int j=0;j<3;j++){
        float t=edge(1.f,j);float2 uv=v2(.25f,t-.25f);
        float a=91.125f,b=.15f,c=.25f,e=23.375f;
        float want=t>1.f?((e+((c-e)*(1-uv.x)))+((b-e)*(1-uv.y))):((a+((b-a)*uv.x))+((c-a)*uv.y));
        assert(!delta(glass::f4BedTriangle(uv,a,b,c,e),want));++diagonal;
    }
    float2 sites[]={v2(-24576,-24576),v2(24576,24576),v2(-24560,24560),v2(24560,-24560),
                    v2(-8192.0009765625f,8207.998046875f),v2(-16368.0009765625f,-8176.0009765625f),
                    v2(-6800,4340),v2(8920,-7930),v2(2160,-2430),v2(2160+1730*.71f,-2430),
                    v2(2160,-2430-3370*1.22f),v2(25000,-25000),v2(8,8)};
    // Independently vary both target coordinates, pitch, range and lighting.
    for(auto center:sites) for(float dist:{6.f,6.001f,500.f,1100.f,2350.f,3200.f,8200.f,12600.f})
    for(int di=0;di<3;di++) for(int ix=0;ix<3;ix++) for(int iz=0;iz<3;iz++)
    for(int pitch=0;pitch<3;pitch++) for(int period=0;period<4;period++) {
        float y=edge(.78f,pitch),d=edge(dist,di),v=std::sqrt(1-y*y);
        float3 r=v3(-.6f*v,y,.8f*v);
        float3 target=v3(edge(center.x,ix),-3.f,edge(center.y,iz));
        Tex height={3073,1+unsigned(cases%43)};
        hit(target-r*d,r,d,height,period,di==0 && ix==0 && iz==0);
        crossCheck(target.xz,height);
        if(std::abs(center.x)>24576) ++offscreen;
    }
    // Constant central cell, nonzero independent gradients on both axes.
    // At d=16 and xz well inside the cell, the center never reaches a neighboring cell.
    for(int period=0;period<4;period++) for(int iz=0;iz<3;iz++) for(int ix=0;ix<3;ix++)
    for(int ycase=0;ycase<3;ycase++) for(int pitch=0;pitch<3;pitch++)
    for(float level:{.2f,90.f,738.f,970.f,1264.f,1340.f,1860.f}) for(float signZ:{-1.f,1.f}) {
        float y=edge(-.17f,pitch),v=std::sqrt(1-y*y);
        float3 r=v3(.8f*v,y,signZ*.6f*v);
        float3 center=v3(edge(2168.f,ix),29,edge(-2424.f,iz));
        Tex height={3073,19,false,edge(level,ycase)};
        height.sloped=true; height.px=1671; height.pz=1384;
        crossCheck(center.xz,height,true);
        hit(center-r*16.f,r,16.f,height,period,true);
        if(level<=90.f) ++gate[period][level==90.f][ycase];
    }
    for(auto &sun:gate)for(auto &threshold:sun)for(int n:threshold)assert(n==54);
    // Safe rectangular test only. Width is the edge dimension used by A1 bed.
    for(unsigned size:{2u,3073u})for(int gen:{1,2,3,2,1})for(auto site:sites) {
        Tex height={size,unsigned(gen)};height.sideH=size==2?2:3100;
        crossCheck(site,height);
        hit(v3(site.x,3.f,site.y),v3(.48f,-.6f,.64f),6.001f,height,1,true);
    }
    std::printf("cases=%d threeD=%d outsideGrid=%d reads12/14/16/18/20=%d/%d/%d/%d/%d corners=%d diagonal=%d steep=%d rectangularOr2=%d waterBypass=%d\n",
                cases,threeD,offscreen,counts[0],counts[1],counts[2],counts[3],counts[4],mixed,diagonal,steep,unshared,cuts);
    mismatches=addressErr+splitErr+onErr+centerErr+gradientErr+normals+shoreErr+waterErr;
    std::printf("differences addresses=%d split=%d on=%d center=%d gradients=%d normals=%d shore=%d water=%d total=%d\n",
                addressErr,splitErr,onErr,centerErr,gradientErr,normals,shoreErr,waterErr,mismatches);
    assert(threeD==cases && mixed==24 && steep==4536 && unshared==130);
#ifndef PROBE
    assert(mismatches==0);
#endif
}
