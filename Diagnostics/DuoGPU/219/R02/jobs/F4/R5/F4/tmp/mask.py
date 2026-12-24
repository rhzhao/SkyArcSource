from pathlib import Path
p=Path("mask_edges.py")
s=p.read_text().replace('Pave/Far','Pave/Far/FarNight').replace('patch.transform_far):','patch.transform_far,patch.transform_far_night):')
s=s.replace('    body=(check.J/"fixture.cpp").read_text().replace("// @MSL@",cpu.translate(unique.pop()))','''    pair=unique.pop()
    # Capture the actual tile, selected half and bit in each copy before lookup.
    helpers=[]
    for name in ("city_floor","f4Paving"):
        original=core._func(pair,name)
        site="    float _e44 = g.canopy_origin.x;"
        anchor="(p_58.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0)"
        for suffix,expr in (("Native",anchor),("Rounded","roundedGrid(p_58.xz)"),
                            ("Fused","fusedGrid(p_58.xz)")):
            probe=core._edit(original,name+"(",name+suffix+"(")
            probe=core._edit(probe,anchor,expr)
            helpers.append(core._edit(probe,site,"    recordCell(grid,cell_6,sub,bit_1);\\n"+site))
    body=(check.J/"fixture.cpp").read_text().replace("// @MSL@",cpu.translate(pair)+"\\n"+
            (check.J/"mask_grid.cpp").read_text()+"\\n"+cpu.translate("\\n".join(helpers)))''')
p.write_text(s)
p=Path("mask_edges.cpp")
s=p.read_text().replace('int main() {','''struct Site {
    unsigned gx,gy,x,y,sx,sy,bit;
};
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
        if(!errors) std::printf("first mismatch p=%a/%a arm=%d cell=%u/%u vs %u/%u bit=%u/%u\\n",
                p.x,p.z,j,sites[0].x,sites[0].y,sites[j].x,sites[j].y,sites[0].bit,sites[j].bit);
        ++errors;
    }
    Site bad=sites[0];bad.bit=(bad.bit+1)%36;
    controls+=mismatch(sites[0],bad);++count;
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
    std::printf("native/rounded/fma x=%d z=%d errors=%d wrongBitDetected=%d\\n",countX,countZ,gridErrors,controls);
    assert(countX>6000 && countZ>8000 && controls==countX+countZ && gridErrors==0);''')
s=s[s.index('static void compareGrid'):]
p.write_text(s)
