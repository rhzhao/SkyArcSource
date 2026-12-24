// Direct A1 landscape block vs the interface split and each isolated change.
static int total, blendCases, blendExits, blendErr, blendSplitErr, blendNightSkip;
static int terrainErr[8], hillsErr[8], nightErr[8], uvErr[8], less[8], more[8], worst[8];
static int sandErr,cityErr,ring,airportEdges,cityEdges,coastEdges,sandEdges,fieldEdges;
static const char *names[]={"Split","F4","Shore","Pave","Sand","City",
#ifdef NEGATIVE
"Life",
#else
"Runway",
#endif
"Fine"};
static int realAirport, masks, covered, misses, farHill, farNight, farUV, farHReduced, farNReduced;
static int missedReads, maskSteps, coverEdges, overlap, cityNorth, highFallback, steepFallback;

static bool uvSubset(Trace a,Trace b,bool reuse) {
    std::sort(a.samples,a.samples+a.count);
    std::sort(b.samples,b.samples+b.count);
    if(reuse) {
        a.count=int(std::unique(a.samples,a.samples+a.count)-a.samples);
        b.count=int(std::unique(b.samples,b.samples+b.count)-b.samples);
    }
    return std::includes(a.samples,a.samples+a.count,b.samples,b.samples+b.count);
}

static void run(float3 p,float3 n,float dist,float fp,int forced=-1,bool actual=false,int mask=0,
                int bit=-1,unsigned generation=0,bool moved=false) {
    int i=total++;
    Globals g={};
    g.eye={-5,13,8,0}; g.origin={30,40,50,0};
    g.sun={.15f,i%2?.01f:.7f,.68f,i%4==0?1.f:i%4==1?.24f:0.f};
    g.climate.x=randf();g.ridges=(i/13)%2;g.night=(i%4==3);
    g.canopy_origin.w=float((g.ridges?8:0)+(i%4==2?1:0));
    g.pavement.inner[0]={0,0,55,66};g.pavement.inner[1]={230,27,10,0};
    g.pavement.inner[2]={210,440,35,54};g.parallel_field={i%2?320.f:650.f,1100,1340,63};
    if(actual) {
        g.pavement.inner[0]={1160,6200,47,1620};
        g.pavement.inner[1]={116,17,174,1640};g.pavement.inner[2]={1190,370,0,0};
        g.parallel_field={300,1538,780,32};
    }
    if(moved) {g.pavement.inner[0].xy=p.xz; ++overlap;}
    Surface s={};s.local=p;s.p=p-g.origin.xyz;s.n=n;s.paint={.2f,.7f,.3f,randf()};
    width=v3(fp*.36f,fp*.48f,fp*.8f);
    type_15 table={p,i%3!=0};
    table.base+=generation*16384;
    g.canopy_origin.x=float(table.base+16384);
    if(mask) {
        table.tile=65+128*64;
        if(mask==4) {
            auto grid=(p.xz+v2(2048,7168))/64.f;
            table.tile=unsigned(grid.x)+128*unsigned(grid.y);
            table.lo=table.hi=262143u;
        } else {
            assert(bit>=0 && bit<36);
            unsigned b=1u<<(bit%18);
            if(mask==2) (bit<18?table.lo:table.hi)=b;
            if(mask==3) {
                table.lo=table.hi=262143u;
                (bit<18?table.lo:table.hi)^=b;
            }
        }
    }
    Tex tex={256,generation?generation:unsigned(i/2)};tex.forced=forced;
    sampler smp;_mslBufferSizes sizes;
    if(mask) {
        trace={};auto sentinel=v3(-1.f);
        auto a=city_floor(sentinel,p,fp,g,tex,smp,table,sizes);
        Trace look=trace;
        bool hit=a.x!=-1.f;
        if(mask<4) assert(hit==(mask==2));
        else assert(hit==(p.x>=512 && p.x<=4550 && p.z>=-5600 && p.z<=-510 && p.y>=1));
        for(auto f:{Pave::f4Paving, Far::f4Paving}) {
            trace={};auto b=sentinel;
            assert(f(b,p,fp,g,tex,smp,table,sizes)==hit);
            assert(!delta(a,b)); look.check(trace);
        }
        ++masks;covered+=hit;misses+=!hit;
    }
    float3 ca={},na=n;float va=.83f;
    trace={};table.maskReads=0;base::original(s,p,na,ca,fp,dist,va,g,tex,smp,table,sizes);
    Trace ref=trace;int maskRef=table.maskReads;
    int k=0;
    for(auto fn:{split::f4Slopes,F4::f4Slopes,Shore::f4Slopes,Pave::f4Slopes,
                 Sand::f4Slopes,City::f4Slopes,Runway::f4Slopes,Fine::f4Slopes}) {
        trace={};table.maskReads=0;float3 cb={},nb=n;float vb=.83f;
        fn(s,p,nb,cb,fp,dist,vb,g,tex,smp,table,sizes);
        int err=delta(ca,cb)+delta(na,nb)+delta(va,vb);
        if(err && !terrainErr[k]) std::printf("first %s #%d p=(%a,%a,%a) c=%08x/%08x %08x/%08x %08x/%08x\n",
            names[k],i,p.x,p.y,p.z,bits(ca.x),bits(cb.x),bits(ca.y),bits(cb.y),bits(ca.z),bits(cb.z));
        terrainErr[k]+=err;
        if(k==3) {
            if(table.maskReads>1) ++missedReads;
            assert(table.maskReads==maskRef && maskRef<=1);
            if(mask && mask!=2 && mask!=4) assert(trace.count==ref.count);
            if(mask && (p.y>SNOW_START || n.y<.5f)) {
                assert(trace.count==ref.count);
                highFallback+=p.y>SNOW_START;steepFallback+=n.y<.5f;
            }
        }
#ifdef NEGATIVE
        uvErr[k]+=!uvSubset(ref,trace,k==6);
#else
        uvErr[k]+=!uvSubset(ref,trace,false);
#endif
        less[k]+=trace.count<ref.count; more[k]+=trace.count>ref.count;
        worst[k]=std::max(worst[k],ref.count-trace.count);
        ++k;
    }
    float3 color=v3(.123f,.231f,.041f);
    trace={};auto a=base::resort_sand(color,p,n,tex,smp);
    trace={};auto b=Sand::resort_sand(color,p,n,tex,smp);
    sandErr+=delta(a,b);
    trace={};a=base::neighbourhood(color,p,fp,n,tex,smp);
    trace={};b=City::neighbourhood(color,p,fp,n,tex,smp);
    cityErr+=delta(a,b);
    trace={};table.maskReads=0;auto refNight=base::night_scene(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
    Trace refNightTrace=trace;int nightReads=table.maskReads;
    trace={};widths=0;table.maskReads=0;auto refHill=base::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
    assert(widths==1);
    Trace refHillTrace=trace;int hillReads=table.maskReads;table.maskReads=0;
    trace={};widths=0;
    auto far=Far::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
    assert(table.maskReads==hillReads && hillReads<=1);
    assert(widths==1);farHill+=delta(refHill,far);farUV+=!uvSubset(refHillTrace,trace,false);
    farHReduced+=trace.count<refHillTrace.count;
    trace={};table.maskReads=0;auto farN=Far::night_scene(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
    assert(table.maskReads==nightReads && nightReads<=1);
    farNight+=delta(refNight,farN);farUV+=!uvSubset(refNightTrace,trace,false);
    farNReduced+=trace.count<refNightTrace.count;
    if(moved && p.y>20) assert(trace.count==refNightTrace.count);
    if(p.y>SNOW_START) assert(trace.count==refNightTrace.count);
    if(mask==1 || mask==3) assert(trace.count==refNightTrace.count);
    int idx[]={0,1,4,7};k=0;
    for(auto fn:{split::hills,F4::hills,Sand::hills,Fine::hills}) {
        trace={};auto hill=fn(s,g,tex,smp,tex,tex,0,table,table,sizes);
        hillsErr[idx[k++]]+=delta(refHill,hill);
    }
    k=0;
    for(auto fn:{split::night_scene,F4::night_scene,Sand::night_scene,Fine::night_scene}) {
        trace={};auto night=fn(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
        nightErr[idx[k++]]+=delta(refNight,night);
    }
    if(isNight(g)) {++blendNightSkip;return;}
    auto q=p.xz-g.pavement.inner[0].xy;
    if((std::abs(q.x+150.f)<710.f && std::abs(q.y)<2210.f)||dist<=2170.f||dist>=5180.f)return;
    ++blendCases;
    trace={};widths=0;
    auto sp=blendSplit::f4BlendHills(dist,s,g,tex,smp,tex,tex,0,table,table,sizes);
    trace={};auto on=blendOn::f4BlendHills(dist,s,g,tex,smp,tex,tex,0,table,table,sizes);
    assert(widths==2);
    float w=smoothstep(3290.f,5180.f,dist);
    auto nearColor=v4(ca,1.f);
    blendSplitErr+=delta(mix(nearColor,refHill,w),mix(nearColor,sp,w));
    blendErr+=delta(mix(nearColor,refHill,w),mix(nearColor,on,w));
    if(trace.count==0) {assert(w==0.f);++blendExits;}
}

int main() {
    const float ys[]={-2.5f,-.42f,0,.2f,.36f,.55f,1,1.9f,2.48f,3,5.8f,5.9f,6.8f,15,20,90,540,690,738,760,1010,1190,1264,1292,1340,1460,1600,1860,2050};
    const float fps[]={.01f,.08f,.18f,.41f,.6f,.8f,2,2.2f,6,15};
    const float ds[]={0,380,430,740,2170,3290,5180,8200,12600};
    for(int i=0;i<6000;i++) {
        float3 p=v3((randf()-.5f)*52000.f,edge(ys[i%std::size(ys)],i/29),(randf()-.5f)*52000.f);
        switch((i/3)%9) {
            case 0:p.x=-6800;p.z=4340;break;
            case 1:p.x=8920;p.z=-7930;break;
            case 2:p.x=edge(-805,i);p.z=edge(-1210,i/9);break;
            case 3:p.x=edge(429,i);p.z=edge(-2410,i/9);break;
            case 4:p.x=2160;p.z=-2430;break;
            case 5:p.x=edge(24576,i);p.z=edge(-24576,i/9);break;
            case 6:p.x=edge((int(randf()*3050)-1525)*16.f,i);p.z=8.f;break;
            case 7:p.x=-100;p.z=100;break;
        }
        auto n=normalize(v3(randf()-.5f,randf()+.01f,randf()-.5f));
        run(p,i%5==0?v3(0,1,0):n,edge(ds[(i/11)%std::size(ds)],i),edge(fps[(i/7)%std::size(fps)],i));
    }
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++){
        for(int forced:{-1,0,1})for(float y:{-2.5f,2.48f,5.9f,1.9f,2.f}){
            run(v3(4500,edge(y,i),-2321),v3(0,1,0),edge(740,j),edge(.41f,k),forced);++coastEdges;
        }
        for(float level:{738.f,1264.f})for(float rim:{-1.f,6.8f}){
            float h=edge(rim,i);
            if(!(h>-1.f && h<6.8f)) {
                float w=smoothstep(-1.f,.3f,h)*(1.f-smoothstep(.75f,6.8f,h+float(j)));
                assert(w==0.f);
            }
            auto p=level==738.f?v3(-6800,0,4340):v3(8920,0,-7930);
            p.y=edge(level+rim,k);
            run(p,v3(0,1,0),439.f,.03f,j-1);++ring;
        }
        float ny=edge(.924f,j);
        run(v3(-401,edge(-.42f,i),-1240),v3(std::sqrt(1-ny*ny),ny,0),500,.5f,k-1);++sandEdges;
        for(float y:{7.f,17.f,42.f,78.f})for(float r:{0.f,1.08f}){
            run(v3(2170,edge(y,i),edge(-2410.f+2660.f*r,j)),v3(0,1,0),480,.65f,k-1);++cityEdges;
            run(v3(2390,edge(y,i),-3220),v3(0,1,0),480,.65f,k-1);++cityEdges;
        }
        for(float x:{-246.f,246.f})for(float z:{-174.f,174.f}) {
            run(v3(2390.f+edge(x,i),edge(7.f,k),-3220.f+edge(z,j)),v3(0,1,0),399,.7f);++cityEdges;
            run(v3(edge(2390.f+x,i),edge(78.f,k),edge(-3220.f+z,j)),v3(0,1,0),399,.7f);++cityEdges;
        }
        for(float x:{550.f,-870.f,-1200.f}) for(float z:{2180.f,-2180.f}){
            run(v3(edge(x,i),26.f,edge(z,j)),v3(0,1,0),140,.14f,k-1);++airportEdges;
        }
        for(float fp:{.8f,2.2f,6.f}) for(float y:{2.f,1010.f,63.f}){
            run(v3(2130,edge(y,i),-2930),v3(0,edge(.95f,j),0),345,edge(fp,k));++fieldEdges;
        }
    }
    for(int i=0;i<3;i++)for(int j=0;j<3;j++) {
        for(float x:{1160.f,860.f})for(float dx:{-550.f,550.f})for(float z:{4020.f,8380.f,6200.f}) {
            run(v3(edge(x+dx,i),26.f,edge(z,j)),v3(0,1,0),140,.14f,-1,true);++realAirport;
        }
        for(float x:{300.f,1720.f,1160.f})for(float z:{3990.f,8410.f}) {
            run(v3(edge(x,i),26.f,edge(z,j)),v3(0,1,0),3290,.15f,-1,true);++realAirport;
        }
        for(float z:{462.8f,463.f,6770.f}) {
            run(v3(2170,edge(22.f,i),edge(z,j)),v3(0,1,0),440,.65f);++cityNorth;
        }
        for(float x:{512.f,4550.f,2112.f})for(float z:{-5600.f,-510.f,-3072.f})
        for(int k=0;k<3;k++)for(float y:{1.f,1340.f}) {
            run(v3(edge(x,i),edge(y,k),edge(z,j)),v3(0,1,0),379,.12f,-1,true,4);++coverEdges;
        }
    }
    // One tile at (65,64), all 36 subcells. Rebind the table every generation.
    for(int bit=0;bit<36;bit++)for(float y:{20.f,21.f,1340.f,1341.f})
    for(bool steep:{false,true})for(int gen:{1,2,3,2,1}) {
        float3 p=v3(2112.f+(float(bit%6)+.5f)*(64.f/6.f),y,-3072.f+(float(bit/6)+.5f)*(64.f/6.f));
        run(p,steep?v3(.8f,.36f,.48f):v3(0,1,0),bit%2?383.f:3520.f,.42f,-1,true,gen,bit,gen,bit%5==0);
        ++maskSteps;
    }
    std::printf("paving masks=%d hit=%d miss=%d edge=%d steps=%d overlap=%d steep=%d high=%d doubleLookup=%d realAirport=%d cityNorth=%d\n",
        masks,covered,misses,coverEdges,maskSteps,overlap,steepFallback,highFallback,missedReads,realAirport,cityNorth);
    assert(maskSteps==1440 && coverEdges==486 && covered && misses && realAirport==162 && cityNorth==27);
    std::printf("cases=%d tide/beach=%d lake=%d resort=%d city/park=%d runway=%d flats=%d\n",total,coastEdges,ring,sandEdges,cityEdges,airportEdges,fieldEdges);
    for(int k=0;k<8;k++) {
        std::printf("%s slope=%d hills=%d night=%d UV=%d reduced=%d increased=%d maxOmit=%d\n",names[k],terrainErr[k],hillsErr[k],nightErr[k],uvErr[k],less[k],more[k],worst[k]);
        mismatches+=terrainErr[k]+hillsErr[k]+nightErr[k]+uvErr[k];
    }
    std::printf("Far hills=%d night=%d UV=%d hillReduced=%d nightReduced=%d\n",farHill,farNight,farUV,farHReduced,farNReduced);
    mismatches+=farHill+farNight+farUV;
    mismatches+=blendSplitErr+blendErr+cityErr+sandErr;
    std::printf("blend reachable=%d exits=%d bypassNight=%d splitErr=%d onErr=%d sandDirect=%d cityDirect=%d total=%d\n",blendCases,blendExits,blendNightSkip,blendSplitErr,blendErr,sandErr,cityErr,mismatches);
#ifndef PROBE
    assert(!mismatches);
    assert(farHReduced && farNReduced);
#ifndef NEGATIVE
    for(int k=1;k<8;k++)assert(less[k] && !more[k]);
#endif
#endif
}
