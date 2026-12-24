from pathlib import Path as P
p=P('interleave.py');s=p.read_text().replace('        unit=(HERE/', '''        harness='#include <string>\\nstd::string order;\\n'+harness
        harness=patch._replace(harness,'++logbook.materials;', "order+='M'; ++logbook.materials;")
        harness=patch._replace(harness,'logbook.reliefBound=bound;', "order+='T';logbook.reliefBound=bound;")
        harness=patch._replace(harness,'logbook.query(1,', "order+='V';logbook.query(1,")
        unit=(HERE/''')
s=s.replace("            compile_cpu(unit,'caller',fast)",'''            rc,log=compile_cpu(unit,'caller',fast,capture=True)
            check(rc==0,'CPU caller failure '+str(rc)+' '+log[-500:])
            rows=[]
            for line in log.splitlines():
                if line.startswith('CASE,'):rows.append(line[5:])
                else:print(line)
            check(len(rows)==2304,'directed count')
            table=('opaquePolicy,queryPolicy,terrainPolicy,source,candidateDistance,material1,terrainDistance,cityBound,admissionID,resolvedDistance,reliefBound,original,trial,kind,id,bounceD,R,G,B,W\\n'
                   +'\\n'.join(rows)+'\\n')
            dest=HERE/'preempt.csv'
            if not dest.exists():dest.write_text(table)
            check(dest.read_text()==table,'directed trace drift')
            print('directed trace',patch._hash(table),flush=True)''')
# Extinction varies only with atmosphere and this test uses a non-zero value.
s=s.replace("dest=HERE/'preempt.csv'","dest=HERE/('preempt-'+name+('-O2' if fast else '-O0')+'.csv')")
p.write_text(s)
p=P('interleave_cpu.cpp');s=p.read_text().replace('int cityPolicy,terrainPolicy;', '''int opaquePolicy,cityPolicy,terrainPolicy;
bool focus=false;
int changedDistance=0,rejectedMaterial=0,replacedAndRejected=0,smallId=0,cut=0,replayed=0;''')
s=s.replace('    if(!inside(opaque,bias,upper,cityPolicy))return {bound,-1};',"""    order+='C';
    if(!inside(opaque,bias,upper,opaquePolicy))return {bound,-1};
    order+='R';""")
s=s.replace('    if(!inside(opaque,.11f,std::max(limit,.111f),cityPolicy)',"""    order+='P';
    if(!inside(opaque,.11f,std::max(limit,.11f+.001f),opaquePolicy)""").replace('    proposed=true;',"""    proposed=true;order+='t';""")
s=s.replace('        logbook=Trace{};', '        order.clear();logbook=Trace{};')
s=s.replace('    Trace ref=logbook;', '    Trace ref=logbook; const auto originalOrder=order;')
s=s.replace('else if(route==Glass)assert(std::abs(p.y)==.11f);','else if(route==Glass)assert(p.x==0 && p.y==(r.y>0?.11f:-.11f));')
s=s.replace('    if(geometry){',r'''    if(focus){
        float lo=12.f-.002f;
        bool allow=cityD!=lo || !(cityPolicy&1);
        int id=allow?1:2;
        float d=allow?cityD:12.f;
        bool reject=surface[id].w<.5f;
        bool strict=terrainD<step4(lo,0);
        assert(originalOrder=="CRMT" && order==(strict?"Pt":"PtCRMT"));
        assert(ref.cityBound==1100 && ref.lastMat==id && ref.materials==1);
        assert(ref.reliefBound==(reject?12600.f:d));
        assert(ref.kind==3 && ref.id==11 && ref.d==terrainD && proposed && skipped==strict);
        auto val=[&](size_t i){float x;memcpy(&x,&ref.queries.at(i),4);return x;};
        assert(ref.queries.size()==27 && val(9)==d && val(10)==id && val(19)==6.f);
        if(strict){
            ++cut; changedDistance+=d<12; rejectedMaterial+=reject;
            replacedAndRejected+=d<12 && reject;smallId+=id==1 && d==12;
        }else ++replayed;
        std::printf("CASE,%d,%d,%d,%s,%.9g,%.0f,%.9g,%.9g,%d,%.9g,%.9g,%s,%s,%d,%d,%08x,%08x,%08x,%08x,%08x\n",
             opaquePolicy,cityPolicy,terrainPolicy,route==Lake?"lake":"paving",cityD,surface[1].w,
             terrainD,ref.cityBound,id,d,ref.reliefBound,originalOrder.c_str(),order.c_str(),ref.kind,ref.id,
             ref.queries[22],ref.queries[23],ref.queries[24],ref.queries[25],ref.queries[26]);
    }
    if(geometry){''')
s=s.replace('    for(cityPolicy=0;', '    for(opaquePolicy=0;opaquePolicy<4;opaquePolicy++)for(cityPolicy=0;')
s=s.replace('        surface[1].w=131073;\n        opaque=cityD=12;', '''        focus=true;
        opaque=12;
        float lo=opaque-.002f,step=step4(lo,0);
        for(float d:{lo,nextafterf(lo,INFINITY),opaque})for(float w:{0.f,131073.f})
        for(float t:{step,nextafterf(step,0),8.f})for(Route k:{Lake,Paving}){
            cityD=d;surface[1].w=w;terrainD=t;
            caller(k,g,p,ray,300);
        }
        focus=false;
        surface[1].w=131073;
        opaque=cityD=12;''')
s=s.replace('assert(wrongClosed==8 && wrongOpen==8 && raw6==16);',r'''assert(wrongClosed==32 && wrongOpen==32 && raw6==64);
    assert(cut==1536 && replayed==768 && changedDistance && rejectedMaterial && replacedAndRejected && smallId);
    std::printf("directed cut=%d replay=%d cutWithDistanceChange=%d cutWithRejection=%d both=%d lowIdTie=%d\n",
        cut,replayed,changedDistance,rejectedMaterial,replacedAndRejected,smallId);''').replace('city/terrain endpoint models=16','opaque/query/terrain endpoint models=64')
p.write_text(s)
