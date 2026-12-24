int main() {
    const float tags[]={0,1,2,3,4,5,6,7,8,9,10,11,12,0.5f,1.5f,2.5f,4.9f,5.1f,7.9f,8.1f,1.65f,2.35f,9.8f,11.2f};
    const float parts[]={0,1,2,9,14,20,21,3,15,0,0,1,9,9};
    const float deck[]={11,12,13,15,19,20,21,22,25,26,0,0,0,0,0,0};
    const float seats[]={-3.51f,-6.0f,-5.f,-5.000001f};
    const float gear[]={0,0.016f,0.2f,0.985f,1};
    const float distances[]={-8.f,-4.f,-5.73f,-1.43f,-3.51f,-6.0f,6.65f,7.f};
    const float sun[]={1.f,0.24f,0.f,0.f};
    const float width[]={0.00023f,0.001f,0.016f,0.042f,0.178f,0.31f};
    int switches=0;
    auto matches=[&](int i,const Surface& s,const Globals& g) {
        int m=i%4;
        return g.sun.w==sun[i/16] && g.sunset==(i/16==2) && g.optics.x==1.f &&
            g.origin.w==float((i/4)%2) && g.seat.w==float((i/8)%2) &&
            g.seat.z==(m==1?-6.0f:-3.51f) && g.flap.w==float(m==2) &&
            s.part==(m==2?20.f:m==1?1.f:0.f) && s.paint.w==(m==1?5.f:1.f) &&
            s.occlusion.x==float(m==1);
    };
    for (int i=0;i<4096;i++) {
        Globals g{};
        g.body=Matrix{{F4{0.8f,0.6f,0,0},F4{-0.6f,0.8f,0,0},F4{0,0,1,0},F4{0,0,0,1}}};
        g.eye=F4{0,0,0,r()*20.f};
        g.origin=F4{sym()*250.f,i%3==0?3.f:i%3==1?1800.f:501.f,53.f,float((i/4)%2)};
        g.seat=F4{0,0,seats[(i/11)%4],float((i/13)%2)};
        g.sun=F4{0.36f,0.48f,0.8f,sun[i%4]};
        g.sunset=i%4==2;
        g.atmosphere.z=r();g.climate.x=2.f*r();
        g.optics.x=float((i/19)%2);g.controls.w=gear[i%5];
        g.page.w=r();g.flap.z=r();g.system.x=r();g.system.z=r();
        g.power.z=i%2?r():0.f;
        g.aero.x=i%3==0?0.007f:0.f;g.aero.y=sym();g.pulse.y=i%7==1?0.00701f:0.f;
        g.direction=F4{sym(),sym(),sym(),0};g.panel=F4{111.f*r(),r()*360.f,0,2.f*r()};
        g.flight.y=3500.f*r();g.engine.w=5.f*sym();
        Surface s{};
        s.p=F3{0.17f*sym(),0.13f*sym(),-0.85f};s.clip=F4{r()*800.f,r()*600.f,0,1};
        s.n=i%8==0?F3{0.001f,0.f,0.002f}:F3{sym(),sym(),sym()};
        s.paint=F4{r(),r(),r(),tags[(i/7)%24]};
        s.local=F3{sym()*8.5f,sym()*3.3f,sym()*9.f};s.part=parts[i%14];
        s.occlusion.x=i%5==0?0.5f:float((i/3)%2);
        footprint=width[i%6];
        if (i%9==0) {s.local[0]=0.925f;s.local[2]=distances[(i/9)%8];s.local[1]=0.13f;}
        if (i%17==0) {s.part=9.f;s.paint.w=i%2?9.f:12.f;s.local=F3{1.184f,0.f,6.72f};}
        if (i%23==0) {s.part=1.f;s.paint.w=i%2?8.f:5.f;g.seat.z=-6.0f;s.occlusion.x=1.f;}
        if (i%29==0) {s.part=0.f;s.paint=F4{1.f,1.f,1.f,0.f};s.local=F3{7.449f,0.f,3.8f};}
        if (i%31==0) {s.part=0.f;s.local=F3{2.f,2.7f,5.6f};s.paint.w=2.f;}
        if (i%37==0) {s.part=14.f;s.local=F3{0.059f,-0.19f,6.553f};s.paint.w=2.f;}
        // Explicit 07 -> 49 -> quad -> 07, main + mirror, in each light.
        if (i<64) {
            const int model=i%4;
            g.sun.w=sun[i/16]; g.sunset=i/16==2;
            g.origin.w=float((i/4)%2); g.seat.w=float((i/8)%2);
            g.seat.z=model==1?-6.0f:-3.51f;
            g.flap.w=float(model==2);
            g.optics.x=1.f;
            s.local=F3{0.53f,0.17f,g.seat.z};s.part=model==2?20.f:model==1?1.f:0.f;
            s.paint=F4{0.8f,0.7f,0.6f,model==1?5.f:1.f};
            s.occlusion.x=float(model==1);
        }
        // Within each group of four, use the same position plane and
        // horizontal/vertical neighbour differences. Include reversed
        // winding and zero-area triangles. Other attributes remain synthetic.
        quad.lane=i%4;quad.branch=(i/4)%3;
        const float dx=width[(i/4)%6];
        const F3 u{dx,0,0}, v=quad.branch==2?u:F3{0,quad.branch==1?-dx:dx,0};
        for (int j=0;j<4;++j) quad.points[j]=F3{0.f,0.f,-0.85f}+(j&1?u:F3{})+(j&2?v:F3{});
        s.p=quad.points[quad.lane];
        if (i>=64 && i%32<4) {
            s.n=F3{};
            s.part=1.f;g.seat.z=-6.0f;s.occlusion.x=1.f;
            s.paint.w=quad.lane<2?5.f:4.899f;
        }
#if F6_ZERO
        if (i>=4092) {
            g.eye=F4{}; g.origin.w=0.f; g.seat.w=0.f;
            s.part=0.f; s.paint.w=1.f; s.p=F3{0,0,-1.f};
            s.n=F3{0.f,i==4092?0.f:i==4093?0.000001f:i==4094?-0.000001f:0.18f,1.f};
            if(i==4095) {g.sun=F4{0.f,0.98f,-0.2f,1.f}; g.sunset=false;}
        }
#endif
#if F6_ROUGH
        if(i>=128 && i<128+3456){
            int k=i-128;
            const float tags[]={4.9f,5.1f,7.9f,8.1f,6.65f,7.35f,6.f,1.f,
                               2.f,7.f,5.f,8.f,0.f,9.f,2.49f,11.f};
            auto edge=[](float x,int side){return side==0?x:std::nextafter(x,side==1?-100.f:100.f);};
            g.origin.w=float(k%2);g.seat.w=0.f;g.flap.w=0.f;
            g.sun.w=sun[(k/2)%4];g.sunset=(k/2)%4==2;
            g.seat.z=edge(-5.f,(k/8)%3);
            s.occlusion.x=edge(0.5f,(k/24)%3);
            s.paint.w=edge(tags[k/216],(k/72)%3);
            s.part=k/216==7 ? 0.f:1.f;
            if(k/216==12) s.part=2.f;
            if(k/216==7) footprint=0.31f;
            g.pulse.x=0.00701f;
        }
        classify(s,g);
#endif
        if(i<64){
            if(!matches(i,s,g)) return 7;
            ++switches;
            if(i==2){
                Surface bad=s;Globals wrong=g;
                bad.part=1.f;bad.paint.w=5.f;bad.occlusion.x=1.f;wrong.seat.z=-6.0f;
                if(matches(i,bad,wrong))return 8;
            }
        }
        compareAircraft(i,s,g);
        s.part=deck[i%16];s.paint.w=r();s.local=F3{0.6f*sym(),0.6f*sym(),-0.56f+0.1f*sym()};
        if (i%16>=10 && i%3==0) {s.n=F3{-0.44f,0.54f,0.75f};s.paint.w=0.29f;}
        compareCockpit(i,s,g);
    }
    if(switches!=64)return 9;
    printf("64 final switch inputs intact, mixed quad/49 control rejected\n");
    if(!(flipped && degenerate && brightSky && closeHit && backHit && farHit && missHit)) return 3;
    printf("per side reversed=%d degenerate=%d brightSky=%d hitNear=%d backFace=%d fade=%d miss=%d\n",
        flipped/2,degenerate/2,brightSky/2,closeHit/2,backHit/2,farHit/2,missHit/2);
#if F6_ZERO
    printf("cloud pairs skipped=%d retained=%d exact horizon=%d positive near horizon=%d\n", skippedPairs,keptPairs,exactHorizon,smallPositive);
    if(!skippedPairs || !keptPairs || !exactHorizon || !smallPositive) return 4;
#elif F6_ROUGH
    for(int a=0;a<2;a++)for(int v=0;v<2;v++)for(int c=0;c<4;c++)
        if(!roughSeen[a][v][c])return 10;
    printf("material pairs retained=%d skipped paint=%d glass=%d rubber=%d, both views air/skin\n",
           roughCounts[0],roughCounts[1],roughCounts[2],roughCounts[3]);
#elif F6_LIFETIME
    printf("deck material groups moved=%d including rays=%d\n",movedReads,rtHits);
    if(!movedReads || !rtHits) return 5;
#endif
#if F6_ZERO || F6_LIFETIME || F6_ROUGH
    printf("exact CPU RGBA, discard, pre-tonemap and predicted event sequence: %d pairs\n",checked);
#else
    printf("exact CPU output + pre-tonemap + ordered stub argument traces: %d pairs\n",checked);
#endif
    for(int i=1;i<=24;i++){
        if(!calls[i] || calls[i]%2) return 2;
#if F6_ZERO || F6_ROUGH
        printf("combined[%d]=%d%s",i,calls[i],i==24?"\n":" ");
#else
        printf("%d=%d%s",i,calls[i]/2,i==24?"\n":" ");
#endif
    }
}
