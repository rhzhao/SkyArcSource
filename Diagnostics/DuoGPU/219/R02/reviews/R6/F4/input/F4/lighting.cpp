// Each executable has A, an unchanged split, and only one candidate.
// Never select a probe for deployment. Count function invocations AND stand-in
// operations. A skipped function can already be an early return.
struct Result { Observation o; Trace noise; float4 rgba; int derivatives; };
struct Difference { int vis,light,jet,rgba,uv,shape; };
static Difference splitDiff,onDiff,pairDiff;
static int total,bypass[6],direct,landing,sunsets,cloudSkip,zeros,fullLand,smallPositive;
static int five,nine,single,partial,blocked,skips[3],work[3],byPeriod[7],byPart[7],routes[4];
static int misses,offAxis,untouched,zeroPeriod[7],normalDay[2],nearTests;
static int standard[2],standardZero[2],rtAny[2],rtClosest[2],forcedOne[2],forcedThreshold,wide;
static int signedControl,nanControl;
static const float parts[]={0,1,3,7,86,89,90};
static void compare(Result const& a,Result const& b,Difference& d,bool trial) {
    auto x=a.o,y=b.o;
    int omit=trial && cloudTrial && x.route>=3 && !x.direct?5:0;
    int v=delta(x.vis,y.vis),l=delta(x.light,y.light),j=delta(x.jet,y.jet),r=delta(a.rgba,b.rgba);
    int u=(a.noise.count!=b.noise.count+omit);
    if(!u) for(int k=0;k<b.noise.count;k++) u+=a.noise.samples[k+omit]!=b.noise.samples[k];
    int h=(x.route!=y.route || x.landing!=y.landing || x.airport!=y.airport ||
          x.direct!=y.direct || x.taps!=y.taps || x.leafTaps!=y.leafTaps ||
          x.eclipse!=y.eclipse || x.cloudReads!=y.cloudReads+omit ||
          a.derivatives!=b.derivatives || delta(x.initial,y.initial) || delta(x.flight,y.flight));
    if(!trial || cloudTrial || x.initial!=0.f)
        h+=x.detail!=y.detail || x.town!=y.town || x.district!=y.district ||
           x.depthTaps!=y.depthTaps || x.rays!=y.rays || x.closest!=y.closest;
    if((v+l+j+r+u+h)>0 && !(d.vis+d.light+d.jet+d.rgba+d.uv+d.shape))
        std::printf("first %s case=%d route=%d vis=%08x/%08x light=%08x/%08x rgba=%08x/%08x %08x/%08x %08x/%08x uv=%d shape=%d\n",
            &d==&splitDiff?"split":&d==&onDiff?"on":"split-on",total,x.route,bits(x.vis),bits(y.vis),
            bits(x.light),bits(y.light),bits(a.rgba.x),bits(b.rgba.x),bits(a.rgba.y),bits(b.rgba.y),
            bits(a.rgba.z),bits(b.rgba.z),u,h);
    d.vis+=v;d.light+=l;d.jet+=j;d.rgba+=r;d.uv+=u;d.shape+=h;
}
static void show(const char* name,Difference d) {
    std::printf("%s vis=%d light=%d jet=%d rgba=%d uv=%d shape=%d\n",name,d.vis,d.light,d.jet,d.rgba,d.uv,d.shape);
}
static void run(int period,int pi,int place,float dist,float depth,float optics,float origin,
                float level,int config,bool gear,bool routeTest=false) {
    Globals g={};Surface s={}; ++total;
    float3 sun=normalize(period==0?v3(.63f,.92f,.42f):period==2?v3(-.285f,-.038128457f,-1.f):v3(-.46f,.162f,-1.f));
    const float intensity[]={1,.24f,0,0,-.125f,-.125f,.24f};
    const float flags[]={0,0,23,0,0,1,1};
    g.sun=v4(sun,intensity[period]);g.canopy_origin.w=flags[period];
    g.climate.x=library==2?0.f:.37f;
    g.optics={optics,1,.25f,-.33f};
    g.flap.w=gear?0.f:1.f;g.power.w=gear?2.f:28.f;g.controls.w=gear?1.f:0.f;
    g.pavement.inner[0]={1160,6200,47,1620};
    g.pavement.inner[1]={116,17,174,1640};g.pavement.inner[2]={1190,370,0,0};
    g.parallel_field={300,1538,780,32};
    g.light.value=v4(config==1?1.f:0.f,0,.55f,1);g.district.value=v4(.1f,.4f,.5f,1);
    g.canopy_origin.z=config==3?1.f:0.f;
    const float3 places[]={v3(1300,26,6200),v3(1160,26,6200),v3(4150,3,-3175),v3(-6780,736,4335),v3(4100,3800,-2200)};
    s.local=places[place];s.part=parts[pi];
    s.p=-depth*sun+(config==2?v3(63,0,0):v3(0));
    g.origin=v4(s.local-s.p,origin);g.eye=v4(s.p-v3(dist,0,0),.875f);
    s.n=(pi==1 || place==1)?v3(0,1,0):normalize(v3(-.5f,.6f,.14f));
    s.paint={.25f,.38f,.21f,total%2?.78f:.35f};s.occlusion={total%2?1.f:.3f,.2f};
    type_15 table={s.local,total%2==0}; table.base+=16384*(total%3);
    g.canopy_origin.x=float(table.base+16384);sceneCase=total%3;
    Tex tex={256,unsigned(total%3+1)};width=v3(.05f,.12f,.06f);
    bool tall=g.sun.w>0 && g.sun.y>0 && g.sun.y<.25f && gear && config!=3 && optics>=0;
    float districtLevel=total%2?.5f:1.f;
    auto eval=[&](auto fn) {
        obs={};trace={};widths=0;table.maskReads=0;
        auto value=fn(s,g,tex,table,Depth{level,&obs.taps,512,tall?1536u:512u},Depth{total%3?.0f:1.f,&obs.leafTaps,1536,1536},
                      Depth{districtLevel,&obs.depthTaps,2048,2048});
        return Result{obs,trace,value,widths};
    };
    auto a=eval(reference::render),b=eval(control::render),c=eval(candidate::render);
    compare(a,b,splitDiff,false);compare(a,c,onDiff,true);compare(b,c,pairDiff,true);
    auto x=a.o,y=c.o;
    ++bypass[x.route];
    if(routeTest && x.route!=1) {
        assert(s.part==0 && depth==0);
        int expected=place==0?3:place==1?4:dist>=5180?2:dist>2170?5:3;
        assert(expected==x.route && (x.route==2 || x.dist==dist));
        ++nearTests;
        if(place==0 && dist>=5180) ++routes[0];
        if(place==0 && dist==1000) ++routes[1];
        if(place==2 && dist<=2170) ++routes[2];
        if(x.route==5) ++routes[3];
    }
    if(x.route<3) return;
    ++byPeriod[period];direct+=x.direct;landing+=x.landing;
    if(!x.direct) {
        assert(x.light==1 && x.vis==0 && x.jet==1 && x.cloudReads==5);
        assert(!x.taps && !x.detail && !x.town && !x.district);
        if(period==2) ++sunsets;
        if(cloudTrial) {assert(y.cloudReads==0);++cloudSkip;}
        return;
    }
    assert(x.cloudReads==(s.local.y>=HIGH?5:8));
    if(period<2) {
        ++normalDay[period];
        if(optics==1 && origin==0 && config==0) {
            ++standard[period];
            forcedOne[period]+=x.light!=1.f;
            if(x.initial==0.f) {
                ++standardZero[period];
                rtAny[period]+=x.rays-y.rays;
                rtClosest[period]+=x.closest-y.closest;
            }
        }
    }
    wide+=tall && x.taps>0;
    // Counterfactual bad gate: initial < .01 would swallow a positive value
    // in a case where A still changes it. No approximation allowed.
    if(x.initial>0 && x.initial<.01f && x.vis!=x.initial && pi==0) ++forcedThreshold;
#ifndef PROBE
    // Deliberately violate the finite nonnegative shadow comparison contract.
    // These two probes are strict-only and outside the regular case counts.
    if(!cloudTrial && !signedControl && optics==0 && pi==0 && x.initial==0 && x.depthTaps==1) {
        districtLevel=-1.f;
        auto bad=eval(reference::render),skipped=eval(candidate::render);
        signedControl=bits(bad.o.vis)==0x80000000u && bits(skipped.o.vis)==0;
        districtLevel=std::nanf("");
        bad=eval(reference::render);skipped=eval(candidate::render);
        nanControl=std::isnan(bad.o.vis) && bits(skipped.o.vis)==0;
        assert(signedControl && nanControl);
    }
#endif
    single+=x.taps==1;five+=x.taps==5;nine+=x.taps==9;
    partial+=x.flight>0 && x.flight<1;blocked+=x.flight==0;
    offAxis+=config==2;misses+=config==1;
    if(x.landing && x.flight==0) {
        ++fullLand;
        assert(x.jet==0 && x.initial>0);
    }
    if(x.initial>0 && x.initial<.01f) ++smallPositive;
    if(x.initial==0) {
        assert(!x.landing && x.flight==0 && bits(x.vis)==0 && x.eclipse==0);
        ++zeros;++zeroPeriod[period];++byPart[pi];
        if(!cloudTrial) {
            assert(!y.detail && !y.town && !y.district && !y.rays && !y.depthTaps && !y.closest);
            skips[0]+=x.detail;skips[1]+=x.district;skips[2]+=x.town;
            work[0]+=x.rays;work[1]+=x.depthTaps;work[2]+=x.closest;
        }
    } else ++untouched;

}
int main() {
    // Do not manufacture daylight reachability in night programs.
    for(int period=0;period<7;period++) {
        if((library==1 && period>1) || (library==2 && period!=1) || (library>=3 && period!=3)) continue;
        for(int p=0;p<3;p++) for(float distance:{1000.f,edge(2170,2),2170.f,edge(2170,1),3290.f,
              edge(5180,2),5180.f,edge(5180,1),5200.f})
            run(period,0,p,distance,0,1,0,0,0,false,true);
        for(int pi=0;pi<7;pi++) for(float optics:{-1.f,0.f,.5f,1.f}) for(float origin:{0.f,1.f})
        for(bool gear:{false,true}) for(float level:{0.f,.5f,1.f,2.f}) {
            int k=0;
            for(float depth:{-13.f,-12.f,12.f,65.f,66.f,300.f,301.f,310.f,620.f,edge(640,2),
                    640.f,edge(640,1),641.f,700.f,2200.f,2201.f}) {
                int i=k++;
                int p=(i==2 || i==6 || i==10)?0:i==3?1:i==12?4:i==7?3:2;
                float d=i==14?3251.f:i==8?1651.f:i==5?620.f:300.f;
                run(period,pi,p,d,depth,optics,origin,level,0,gear);
            }
            for(int i=1;i<=3;i++) run(period,pi,2,200,20,optics,origin,level,i,gear);
        }
    }
    std::printf("routes total=%d night=%d far=%d normal=%d runway=%d blend=%d exact=%d airportFar=%d airportNear=%d near=%d transition=%d\n",
        total,bypass[1],bypass[2],bypass[3],bypass[4],bypass[5],nearTests,routes[0],routes[1],routes[2],routes[3]);
    std::printf("sun direct=%d day=%d dusk=%d sunset=%d skipped=%d saved=%d dayZero=%d duskZero=%d\n",
        direct,normalDay[0],normalDay[1],sunsets,cloudSkip,5*cloudSkip,zeroPeriod[0],zeroPeriod[1]);
    std::printf("shadow single=%d five=%d nine=%d full=%d partial=%d zero=%d landing=%d landingFull=%d tiny=%d outside=%d edge=%d\n",
        single,five,nine,blocked,partial,zeros,landing,fullLand,smallPositive,offAxis,misses);
    std::printf("work detail=%d district=%d town=%d any=%d compare=%d closest=%d water=%d rock=%d other=%d\n",
        skips[0],skips[1],skips[2],work[0],work[1],work[2],byPart[3],byPart[4],byPart[5]);
    std::printf("rt day=%d dayZero=%d dayAny=%d dayClosest=%d dusk=%d duskZero=%d duskAny=%d duskClosest=%d tall=%d\n",
          standard[0],standardZero[0],rtAny[0],rtClosest[0],standard[1],standardZero[1],rtAny[1],rtClosest[1],wide);
    std::printf("controls forceDay=%d forceDusk=%d tinyChanged=%d invalidSign=%d invalidNaN=%d\n",
          forcedOne[0],forcedOne[1],forcedThreshold,signedControl,nanControl);
    show("split",splitDiff);show("on",onDiff);show("split-on",pairDiff);
    if(library>=3){assert(bypass[1]==total && !direct && !cloudSkip && !zeros);return 0;}
    assert(nearTests>0 && routes[0] && routes[1] && routes[2] && routes[3]);
    assert(normalDay[1] && zeroPeriod[1] && blocked==zeros+fullLand && fullLand && smallPositive);
    assert(standard[1] && standardZero[1] && forcedOne[1] && wide && forcedThreshold);
    assert(cloudTrial?(!rtAny[1] && !rtClosest[1]):(rtAny[1] && rtClosest[1]));
#ifndef PROBE
    if(!cloudTrial) assert(signedControl && nanControl);
#endif
    assert(single && five && nine && partial && offAxis && misses && untouched);
    for(auto n:byPart) assert(n>0);
    if(library==0){assert(sunsets>0 && bypass[1] && (!cloudTrial || cloudSkip>sunsets));}
    else assert(!cloudSkip && !sunsets);
    for(int i=0;i<3;i++) assert(cloudTrial?(!skips[i] && !work[i]):(skips[i] && work[i]));
}
