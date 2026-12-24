// Test the exact new predicate against A1 city_floor at each 6x6 seam.
// The centered tile alone carries flags. Adjacent tiles are cleared.
int main() {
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
