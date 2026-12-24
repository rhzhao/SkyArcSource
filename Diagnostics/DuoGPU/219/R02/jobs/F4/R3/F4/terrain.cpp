// Direct A1 landscape block vs the interface split and each isolated change.
static int total, blendCases, blendExits, blendErr, blendSplitErr, blendNightSkip;
static int terrainErr[8], hillsErr[8], nightErr[8], uvErr[8], less[8], more[8], worst[8];
static int sandErr,cityErr,ring,airportEdges,cityEdges,coastEdges,sandEdges,fieldEdges;
static const char *names[]={"Split","F4","Shore","Life","Sand","City","Runway","Fine"};

static bool uvSubset(Trace a,Trace b,bool reuse) {
    std::sort(a.samples,a.samples+a.count);
    std::sort(b.samples,b.samples+b.count);
    if(reuse) {
        a.count=int(std::unique(a.samples,a.samples+a.count)-a.samples);
        b.count=int(std::unique(b.samples,b.samples+b.count)-b.samples);
    }
    return std::includes(a.samples,a.samples+a.count,b.samples,b.samples+b.count);
}

static void run(float3 p,float3 n,float dist,float fp,int forced=-1) {
    int i=total++;
    Globals g={};
    g.eye={-5,13,8,0}; g.origin={30,40,50,0};
    g.sun={.15f,i%2?.01f:.7f,.68f,i%4==0?1.f:i%4==1?.24f:0.f};
    g.climate.x=randf();g.ridges=(i/13)%2;g.night=(i%4==3);
    g.canopy_origin.w=float((g.ridges?8:0)+(i%4==2?1:0));
    g.pavement.inner[0]={0,0,55,66};g.pavement.inner[1]={230,27,10,0};
    g.pavement.inner[2]={210,440,35,54};g.parallel_field={i%2?320.f:650.f,1100,1340,63};
    Surface s={};s.local=p;s.p=p-g.origin.xyz;s.n=n;s.paint={.2f,.7f,.3f,randf()};
    width=v3(fp*.36f,fp*.48f,fp*.8f);
    type_15 table={p,i%3!=0};
    Tex tex={256,unsigned(i/2)};tex.forced=forced;
    sampler smp;_mslBufferSizes sizes;
    float3 ca={},na=n;float va=.83f;
    trace={};base::original(s,p,na,ca,fp,dist,va,g,tex,smp,table,sizes);
    Trace ref=trace;
    int k=0;
    for(auto fn:{split::f4Slopes,F4::f4Slopes,Shore::f4Slopes,Life::f4Slopes,
                 Sand::f4Slopes,City::f4Slopes,Runway::f4Slopes,Fine::f4Slopes}) {
        trace={};float3 cb={},nb=n;float vb=.83f;
        fn(s,p,nb,cb,fp,dist,vb,g,tex,smp,table,sizes);
        int err=delta(ca,cb)+delta(na,nb)+delta(va,vb);
        if(err && !terrainErr[k]) std::printf("first %s #%d p=(%a,%a,%a) c=%08x/%08x %08x/%08x %08x/%08x\n",
            names[k],i,p.x,p.y,p.z,bits(ca.x),bits(cb.x),bits(ca.y),bits(cb.y),bits(ca.z),bits(cb.z));
        terrainErr[k]+=err;
        uvErr[k]+=!uvSubset(ref,trace,k==3);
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
    trace={};auto refNight=base::night_scene(s,p,n,fp,g,tex,smp,tex,0,table,table,sizes);
    trace={};widths=0;auto refHill=base::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
    assert(widths==1);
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
    if((std::abs(p.x+150.f)<710.f && std::abs(p.z)<2210.f)||dist<=2170.f||dist>=5180.f)return;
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
    std::printf("cases=%d tide/beach=%d lake=%d resort=%d city/park=%d runway=%d flats=%d\n",total,coastEdges,ring,sandEdges,cityEdges,airportEdges,fieldEdges);
    for(int k=0;k<8;k++) {
        std::printf("%s slope=%d hills=%d night=%d UV=%d reduced=%d increased=%d maxOmit=%d\n",names[k],terrainErr[k],hillsErr[k],nightErr[k],uvErr[k],less[k],more[k],worst[k]);
        mismatches+=terrainErr[k]+hillsErr[k]+nightErr[k]+uvErr[k];
    }
    mismatches+=blendSplitErr+blendErr+cityErr+sandErr;
    std::printf("blend reachable=%d exits=%d bypassNight=%d splitErr=%d onErr=%d sandDirect=%d cityDirect=%d total=%d\n",blendCases,blendExits,blendNightSkip,blendSplitErr,blendErr,sandErr,cityErr,mismatches);
#ifndef PROBE
    assert(!mismatches);
    for(int k=1;k<8;k++)if(k!=3)assert(less[k] && !more[k]);
#ifndef NEGATIVE
    assert(!less[3] && !more[3]);
#endif
#endif
}
