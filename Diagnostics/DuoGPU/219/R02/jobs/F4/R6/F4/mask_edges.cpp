static void compareGrid(float3 p,int& count,int& errors,int& controls) {
    sampler smp;_mslBufferSizes sizes;Globals g={};
    type_15 table={p,false};g.canopy_origin.x=float(table.base+16384);
    Tex tex={256,1};float3 color=v3(-1);
    Site sites[6]={};int i=0;
    for(auto f:{city_floorNative,city_floorRounded,city_floorFused}) {
        trace={};recorded=false; f(color,p,.19f,g,tex,smp,table,sizes);
        assert(recorded);sites[i++]=address;
    }
    for(auto f:{f4PavingNative,f4PavingRounded,f4PavingFused}) {
        trace={};recorded=false; f(color,p,.19f,g,tex,smp,table,sizes);
        assert(recorded);sites[i++]=address;
    }
    auto mismatch=[](Site a,Site b) {
        return a.gx!=b.gx || a.gy!=b.gy || a.x!=b.x || a.y!=b.y ||
               a.sx!=b.sx || a.sy!=b.sy || a.bit!=b.bit;
    };
    for(int j=1;j<6;j++) if(mismatch(sites[0],sites[j])) {
        if(!errors) std::printf("first mismatch p=%a/%a arm=%d cell=%u/%u vs %u/%u bit=%u/%u\n",
                p.x,p.z,j,sites[0].x,sites[0].y,sites[j].x,sites[j].y,sites[0].bit,sites[j].bit);
        ++errors;
    }
    Site bad=sites[0];bad.bit=(bad.bit+1)%36;
    controls+=mismatch(sites[0],bad);++count;
}

static void lookupControls() {
    struct Case {float x,z; unsigned bit,bad;};
    sampler smp; _mslBufferSizes sizes;
    int drift=0,half=0;
    for(Case c: { Case{2122.66650390625f,-3072,0,1},Case{2154.66650390625f,-3072,3,4},
                  Case{2170,-3046,17,17},Case{2122.66650390625f,-3035,18,19},
                  Case{2154.66650390625f,-3016,33,34} }) {
        auto p=v3(c.x,1,c.z); Tex tex={256,7};
        type_15 table={p,false};table.tile=65+128*64;
        Globals g={};g.canopy_origin.x=float(table.base+16384);
        (c.bit<18 ? table.lo : table.hi)=1u<<(c.bit%18);
        float3 baseColor=v3(-1),expected=baseColor;uint64_t key=0;
        auto verify=[&](int arm,float3 value,bool found){
            bool wrong=arm==3 && c.bit!=c.bad;
            bool swapped=arm==4;
            assert(recorded && address.x==65 && address.y==64);
            assert(address.bit==(arm==3?c.bad:c.bit));
            assert(found==(!wrong && !swapped) && trace.count==int(found));
            assert(table.maskReads==1);
            if(found) {
                if(expected.x==-1.f){ expected=value;key=trace.samples[0]; }
                assert(expected.x!=-1.f && !delta(expected,value) && trace.samples[0]==key);
            } else {
                assert(!delta(baseColor,value) && delta(value,expected)==3);
                drift+=wrong;
                half+=swapped && (c.bit==17 || c.bit==18);
            }
        };
        int i=0;
        for(auto f:{city_floorNative,city_floorRounded,city_floorFused,city_floorWrongSub,city_floorWrongHalf}){
            table.maskReads=0; recorded=false;trace={};
            auto value=f(baseColor,p,.19f,g,tex,smp,table,sizes);
            verify(i++,value,value.x!=-1.f);
        }
        i=0;
        for(auto f:{f4PavingNative,f4PavingRounded,f4PavingFused,f4PavingWrongSub,f4PavingWrongHalf}){
            table.maskReads=0; recorded=false;trace={}; auto value=baseColor;
            bool found=f(value,p,.19f,g,tex,smp,table,sizes);
            verify(i++,value,found);
        }
    }
    assert(drift==8 && half==4);
    std::printf("lookup wrongSub=%d wrongHalf=%d nativeErrors=0 bits=0,3,17,18,33\n",drift,half);
}

int main() {
    int countX=0,countZ=0,gridErrors=0,controls=0;
    // Independent components. Test the nearest FP32 seam and both adjacent
    // values, plus the exact inclusive bounds. Fixed component cycles all six lanes.
    for(int axis=0;axis<2;++axis) {
        float lo=axis?-5600.f:512.f,hi=axis?-510.f:4550.f;
        for(int k=-2;k<=768;++k) {
            float seam=k==-2?lo:k==-1?hi:float(k*64./6.-(axis?7168.:2048.));
            for(int d=0;d<3;++d) {
                float q=edge(seam,d); if(q<lo || q>hi) continue;
                for(int lane=0;lane<6;++lane) {
                    float3 p=axis?v3(2112.f+(lane+.5f)*64.f/6.f,1,q):v3(q,1,-3072.f+(lane+.5f)*64.f/6.f);
                    compareGrid(p,axis?countZ:countX,gridErrors,controls);
                }
            }
        }
    }
    std::printf("native/rounded/fma x=%d z=%d errors=%d wrongBitDetected=%d\n",countX,countZ,gridErrors,controls);
    assert(countX>6000 && countZ>8000 && controls==countX+countZ && gridErrors==0);
    lookupControls();
    int count=0, hits=0, errors=0;
    sampler smp; _mslBufferSizes sizes;
    for(int ix=0;ix<=6;++ix) for(int iz=0;iz<=6;++iz)
    for(int dx=0;dx<3;++dx) for(int dz=0;dz<3;++dz) {
        float x=float(2112.+ix*64./6.), z=float(-3072.+iz*64./6.);
        auto p=v3(edge(x,dx),1.f,edge(z,dz));
        for(unsigned bit=0;bit<36;++bit) {
            float3 previous[4]={}; bool known[4]={};
            for(unsigned epoch:{1u,2u,3u,2u,1u}) {
                type_15 table={p,false};
                table.tile=65+128*64; table.base+=epoch*16384;
                if(epoch==2) (bit<18?table.lo:table.hi)=1u<<(bit%18);
                if(epoch==3) {
                    table.lo=table.hi=262143u;
                    (bit<18?table.lo:table.hi)^=1u<<(bit%18);
                }
                Globals g={};g.canopy_origin.x=float(table.base+16384);
                Tex tex={256,epoch};
                auto sentinel=v3(-1.f);
                trace={};auto a=city_floor(sentinel,p,.19f,g,tex,smp,table,sizes);
                Trace base=trace;
                bool hit=a.x!=-1.f;
                auto b=sentinel;
                trace={};bool found=f4Paving(b,p,.19f,g,tex,smp,table,sizes);
                errors+=delta(a,b)+(hit!=found)+(table.maskReads!=2);
                errors+=(base.count!=int(hit))+(trace.count!=int(hit));
                if(hit) errors+=base.samples[0]!=trace.samples[0];
                if(known[epoch]) errors+=delta(previous[epoch],b);
                previous[epoch]=b;known[epoch]=true;
                ++count;hits+=hit;
            }
        }
    }
    std::printf("seams=%d cases=%d hits=%d errors=%d\n",49*9,count,hits,errors);
    assert(count==79380 && hits>0 && hits<count && errors==0);
}
