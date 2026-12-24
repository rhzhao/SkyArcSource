// Offline only. Bounds describe the controlled sample domain, not every scene.
// Inspect the FP32 bits before arithmetic so fast-math cannot fold away a
// non-finite test. Unproved domains reject the trial, never a live A record.
static bool bounded(float a,float limit) {
    return (bits(a)&0x7fffffffu)<=bits(limit);
}
static unsigned cell(float3 p) {
    auto t=as_uint2((p.xz+v2(24576.f))/64.f);
    return t.x<768 && t.y<768 ? t.x+768*t.y : cells;
}
static bool inside(float3 p,float d) {
    return d<=2400.f && p.y<=126.f && std::abs(p.x)<24576.f && std::abs(p.z)<24576.f;
}
static bool supported(const type_15& t,float3 p,float d,unsigned epoch) {
    if(!bounded(p.x,24576) || !bounded(p.z,24576) || !bounded(p.y,65536) ||
       !bounded(d,65536) || d<0 || epoch!=t.version || t.lamps>=256 ||
       t.count>cap || t.first<cells || t.first>=(1u<<24)-3*cap-256-16384) return false;
    if(inside(p,d) && (cell(p)>=cells || t.tile!=cell(p))) return false;
    for(unsigned i=0;i<t.count;i++){
        auto b=t.row[i*3],h=t.row[i*3+1];
        if(!bounded(b.w,1) || !bounded(h.w,1) || !bounded(t.row[i*3+2].w,65536)) return false;
        for(int k=0;k<3;k++)
            if(!bounded(b[k],65536) || !bounded(h[k],300) || h[k]<=0) return false;
    }
    return true;
}
static type_15 table(float3 p,unsigned epoch=1) {
    type_15 t;
    if(std::abs(p.x)<24576 && std::abs(p.z)<24576) t.tile=cell(p);
    t.first+=epoch*97;t.version=epoch;
    return t;
}
static bool order(Visit a,Visit b) {
    return a.nreads==b.nreads && std::equal(a.addresses,a.addresses+a.nreads,b.addresses);
}
static void expected(const Visit& v,const type_15& t,bool active) {
    if(!active) {assert(!v.nreads && !v.skipped);return;}
    unsigned n=0;
    assert(v.addresses[n++]==t.tile);
    for(unsigned i=0;i<t.count;i++) {
        auto index=t.first+3*i;
        assert(v.addresses[n++]==index);
        assert(v.addresses[n++]==index+2);
        if(t.row[i*3+2].w>=0) assert(v.addresses[n++]==index+1);
    }
    assert(n==v.nreads);
}
struct Diff {int contact,order,normals,albedo,vis,rgba,uv,route;};
struct Result {Visit v;Trace uv;float4 rgba;int route,widths;};
static Diff direct[3],screen[2][3];
static unsigned directCount,records,tagged,omitted,emptyCells,rotated,overlap,epochs,oldDetected;
static unsigned wrongShort,wrongCenter,invalid,below,at,above,viewCount[2],night[2],live[2],skips[2],clipCount,airport[2],runways[2],blends[2],actualReads;
static void compare(const Result& a,const Result& b,Diff& d) {
    d.contact+=delta(a.v.result,b.v.result);d.order+=!order(a.v,b.v);
    d.normals+=delta(a.v.n,b.v.n);d.albedo+=delta(a.v.color,b.v.color);d.vis+=delta(a.v.vis,b.v.vis);
    d.rgba+=delta(a.rgba,b.rgba);
    d.uv+=a.uv.count!=b.uv.count || !std::equal(a.uv.samples,a.uv.samples+a.uv.count,b.uv.samples);
    d.route+=a.route!=b.route || a.widths!=b.widths || a.v.reached!=b.v.reached;
}
static void report(const char* view,Diff* d) {
    const char* pairs[]={"A-split","A-on","split-on"};
    for(int i=0;i<3;i++) {
        auto x=d[i];
        std::printf("%s %s contact=%d order=%d normal=%d albedo=%d vis=%d rgba=%d uv=%d route=%d\n",
           view,pairs[i],x.contact,x.order,x.normals,x.albedo,x.vis,x.rgba,x.uv,x.route);
    }
}
static Visit probe(const type_15& t,float3 p,float dist,int control=0) {
    assert(supported(t,p,dist,t.version));
    auto call=[&](auto fn) {
        visit={};visit.active=true;
        auto color=fn(p,dist,t,_mslBufferSizes{});
        visit.active=false;visit.result=color;
        expected(visit,t,inside(p,dist));
        return Result{visit,{},v4(0),0,0};
    };
    auto a=call(street_contact),b=call(split::street_private),c=call(on::street_private);
    compare(a,b,direct[0]);compare(a,c,direct[1]);compare(b,c,direct[2]);
    call(diagnose);
    assert(!a.v.skipped && !b.v.skipped);
    ++directCount;actualReads+=a.v.nreads;omitted+=c.v.skipped;
    if(inside(p,dist)){
        records+=t.count;emptyCells+=!t.count;overlap+=t.count>1;
        for(unsigned i=0;i<t.count;i++) {
            tagged+=t.row[3*i+2].w<0;
            rotated+=t.row[3*i+1].w!=0;
        }
    }
    if(control) {
        auto bad=control==1?call(tooShort::street_private):call(center::street_private);
        assert(order(a.v,bad.v) && !c.v.skipped && bad.v.skipped==1);
        assert(a.v.result.x<1 && bad.v.result.x==1 && delta(a.v.result.x,bad.v.result.x));
        if(control==1) {++wrongShort;assert(a.v.result.y==0 && a.v.result.z==0);}
        else {++wrongCenter;assert(a.v.result.y>0 && a.v.result.z>0);}
        std::printf("wrong %s visibility=%08x/%08x\n",control==1?"4.94":"center",bits(a.v.result.x),bits(bad.v.result.x));
    }
    return c.v;
}
static void render(const type_15& t,float3 p,float dist,int phase,bool mirror,bool steep) {
    assert(supported(t,p,dist,t.version));
    Globals g={};Surface s={};
    g.pavement.inner[0]={1160,6200,47,1620};g.pavement.inner[1]={116,17,174,1640};
    g.pavement.inner[2]={1190,370,0,0};g.parallel_field={300,1538,780,32};
    g.origin={0,0,0,0};g.eye=v4(p-v3(dist,0,0),.75f);g.optics={1,1,.1f,.2f};
    float3 sun=normalize(phase==0?v3(.63f,.92f,.42f):phase==2?v3(-.285f,-.038128457f,-1.f):v3(-.46f,.162f,-1.f));
    g.sun=v4(sun,phase==0?1.f:phase==1?.24f:0.f);g.canopy_origin.w=phase==2?23.f:0.f;
    g.canopy_origin.x=float(t.base()+16384);g.flap.w=1;
    g.light.value=g.district.value=v4(0,0,.5f,1);g.climate.x=library==2?0.f:.5f;
    s.local=s.p=p;s.n=steep?normalize(v3(.75f,.45f,.2f)):v3(0,1,0);
    s.paint=v4(.18f,.21f,.14f,.3f);s.part=0;
    if(mirror && clipped(s,g)) {++clipCount;assert(p.y<0);return;}
    assert(!mirror || p.y>=0);
    ++viewCount[mirror];
    sceneCase=1;width=mirror?v3(.05f,.2f,.22f):v3(.11f,.06f,.18f);
    auto call=[&](auto fn) {
        visit={};trace={};obs={};widths=0;
        Tex tex={256,21};
        auto rgba=fn(s,g,tex,t,Depth{.5f,&obs.taps},Depth{.25f,&obs.leafTaps,1536,1536},Depth{.5f,&obs.depthTaps,2048,2048});
        expected(visit,t,visit.reached && inside(p,obs.dist));
        return Result{visit,trace,rgba,obs.route,widths};
    };
    auto a=call(A::render),b=call(split::render),c=call(on::render);
    auto d=screen[mirror];
    compare(a,b,d[0]);compare(a,c,d[1]);compare(b,c,d[2]);
    if(a.route==1){++night[mirror];assert(!a.v.reached);return;}
    if(a.route==4){++runways[mirror];assert(!a.v.reached);return;}
    if(a.route==2){assert(!a.v.reached);return;}
    assert(a.v.reached);
    airport[mirror]+=p.x==1300 && p.z==6200;
    blends[mirror]+=a.route==5;
    live[mirror]+=a.v.nreads>0;
    skips[mirror]+=c.v.skipped;
}
static void controls() {
    float3 p=v3(32,6,32);
    auto t=table(p);t.add(p-v3(8.96f,0,0),v3(4,12,4),v2(1,0));
    probe(t,p,800,1);
    t=table(p);t.add(p-v3(36,0,48),v3(61,12,3),v2(.6f,.8f));
    probe(t,p,800,2);
    // Exactly the preceding FP32 number, 8, and the next FP32 number.
    for(float h:{2.f+0x1p-21f,2.f,2.f-0x1p-20f}) {
        t=table(p);t.add(p-v3(10,0,0),v3(h,12,2),v2(1,0));
        float e=10.f-h;
        auto v=probe(t,p,80);
        assert(v.skipped==unsigned(e>=8) && !delta(v.result,v3(1,0,0)));
        below+=bits(e)==bits(8.f)-1;at+=bits(e)==bits(8.f);above+=bits(e)==bits(8.f)+1;
    }
    // Empty versus changed snapshots, with a new generation on every undo.
    Visit before={};
    for(unsigned gen=1;gen<=5;gen++) {
        auto u=table(p,gen);u.lamps=255;
        if(gen!=3) u.add(p-v3(gen%2?0.f:24.f,0,0),v3(4,12,2),v2(1,0));
        auto v=probe(u,p,200);
        if(gen==1) before=v;
        if(gen==2 || gen==3 || gen==4) oldDetected+=delta(v.result.x,before.result.x);
        if(gen==5) assert(!delta(v.result,before.result));
        assert(!supported(u,p,200,gen-1));++epochs;
    }
    int firstInvalid=0;
#ifdef PROBE
    // Invalid floating point probes require strict FP semantics.
    firstInvalid=2;
#endif
    for(int bad=firstInvalid;bad<7;bad++) {
        auto u=t;
#ifndef PROBE
        if(bad==0)u.row[0].x=std::nanf("");
        if(bad==1)u.row[1].z=INFINITY;
#endif
        if(bad==2)u.row[0].z=0x1p100f;
        if(bad==3)u.row[1].x=-1;
        if(bad==4)u.lamps=256;
        if(bad==5)u.first=1u<<24;
        if(bad==6)u.tile++;
        invalid+=!supported(u,p,200,1);
    }
    assert(below==1 && at==1 && above==1 && invalid==unsigned(7-firstInvalid) && oldDetected==3);
    // An interior FP32 input can round to the next row at the positive bound.
    // Never silently clamp or execute the out-of-domain table read.
    float last=edge(24576.f,2);
    for(auto q:{v3(last,6,32),v3(32,6,last)}) {
        auto u=table(q);
        assert(inside(q,200) && u.tile==cells && !supported(u,q,200,1));
    }
    // Fixed world geometry across a four-cell junction. The same two shells
    // overlap all four cells, including the conservative 7 m border.
    unsigned headers[4]={};int idx=0;
    for(float x:{63.99f,64.01f}) for(float z:{63.99f,64.01f}) {
        auto q=v3(x,6,z);
        auto u=table(q);u.first+=idx*8;u.lamps=2;
        u.add(v3(64,6,64),v3(3,12,3),v2(.6f,.8f));
        u.add(v3(59,6,59),v3(4,12,4),v2(1,0));
        Visit v=probe(u,q,200);
        assert(v.result.x<1 && v.result.y==1 && v.nreads==7);
        headers[idx++]=v.addresses[0];
    }
    assert(headers[1]==headers[0]+768 && headers[2]==headers[0]+1 && headers[3]==headers[0]+769);
    std::printf("bounds interiorRejected=2 seamHeaders=4\n");
}
int main() {
    controls();
    for(float3 p:{v3(32,6,32),v3(1300,26,6200),v3(1160,26,6200),v3(2100,6,-3072),v3(-64,1,64),
                  v3(63.999f,6,64.001f),v3(64,6,64),v3(64.001f,6,63.999f),v3(60,-.01f,28),
                  v3(60,0,28),v3(60,.01f,28),v3(32,126,32),v3(32,edge(126,1),32),v3(32,edge(126,2),32),
                  v3(24576,6,-10),v3(-24576,6,14),v3(24560,6,24560),v3(-24564,6,-24564)}) {
        for(int pattern=0;pattern<8;pattern++) {
            auto t=table(p,pattern+1);
            t.lamps=pattern%2?255:0;t.mask=pattern==6?262143:0;
            if(pattern==1)t.add(p,v3(3,4,5),v2(1,0),-14);
            if(pattern==2)t.add(p-v3(8.96f,0,0),v3(4,12,4),v2(1,0));
            if(pattern==3)t.add(p-v3(36,0,48),v3(61,12,3),v2(.6f,.8f));
            if(pattern==4)t.add(p-v3(12,0,0),v3(4,12,4),v2(1,0));
            if(pattern>=5){
                for(int j=0;j<(pattern==7?32:6);j++){
                    int k=pattern==6?5-j:j;
                    t.add(p-v3(k%3?float(k%8)*4:1,float(k%5)*1.25f,float(k%6)*3),
                          v3(2+k%3,3+k%12,5),k%2?v2(.6f,.8f):v2(1,0),k%7==3?-1.f:1.f);
                }
            }
            for(float d:{300.f,edge(1480,2),1480.f,edge(1480,1),2170.f,edge(2170,1),edge(2400,2),2400.f,edge(2400,1),5200.f}) {
                probe(t,p,d);
                for(int phase=0;phase<4;phase++) {
                    if((library==1 && phase>1) || (library==2 && phase!=1) || (library>=3 && phase!=3)) continue;
                    for(bool mirror:{false,true}) render(t,p,d,phase,mirror,pattern==7);
                }
            }
        }
    }
    for(int i=0;i<4096;i++) {
        auto p=v3(32,6,32);
        auto t=table(p,1+i%3);
        float e[]={1.65f,3.43f,4.94f,4.96f,4.99f,8.f,8.2f,12.f};
        float gap=edge(e[i%8],(i/8)%3),angle=randf()*6.28f;
        float2 axis=v2(std::cos(angle),std::sin(angle));
        float h=i%2?12.f:4.f;
        t.add(p-v3(axis.x*(gap+4),randf()*6,axis.y*(gap+4)),v3(4,h,2),axis);
        probe(t,p,i%2?100.f:1770.f);
    }
    std::printf("isolated neutral=%u\n",neutral);
    assert(omitted && tagged && rotated && overlap && emptyCells && clipCount);
    std::printf("direct samples=%u reads=%u records=%u tagged=%u skipped=%u empty=%u rotated=%u overlap=%u\n",
        directCount,actualReads,records,tagged,omitted,emptyCells,rotated,overlap);
    std::printf("controls low=%u equal=%u high=%u wrongShort=%u wrongCenter=%u invalid=%u epochs=%u stale=%u\n",
        below,at,above,wrongShort,wrongCenter,invalid,epochs,oldDetected);
    for(int i=0;i<2;i++) {
        std::printf("%s samples=%u clipped=%u night=%u runway=%u airport=%u blends=%u active=%u skipped=%u\n",
          i?"mirror":"main",viewCount[i],i?clipCount:0,night[i],runways[i],airport[i],blends[i],live[i],skips[i]);
        if(library>=3) assert(night[i]==viewCount[i] && !skips[i] && !live[i]);
        else assert(skips[i] && live[i] && airport[i] && blends[i] && runways[i]);
    }
    report("direct",direct);report("main",screen[0]);report("mirror",screen[1]);
}
