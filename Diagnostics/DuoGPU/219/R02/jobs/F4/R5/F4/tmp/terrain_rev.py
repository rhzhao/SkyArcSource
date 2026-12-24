from pathlib import Path
p=Path("terrain.cpp")
s=p.read_text()
s=s.replace('static int total, blendCases, blendExits, blendErr, blendSplitErr, blendNightSkip;','static int total, nightHillErr, nightHillReduced, nightHillUV, nightDispatch;')
s=s.replace('[8]','[6]')
s=s[:s.index('static const char *names')] + '''static const char *names[]={"Split","F4","Pave","Sand","City","Runway"};
''' + s[s.index('static int realAirport'):]
s=s.replace('Pave::f4Paving, Far::f4Paving','Pave::f4Paving, Far::f4Paving, FarNight::f4Paving').replace('Shore::f4Slopes,','').replace(',Fine::f4Slopes','').replace('if(k==3)','if(k==2)')
a=s.index('#ifdef NEGATIVE');b=s.index('        less[k]',a)
s=s[:a]+'        uvErr[k]+=!uvSubset(ref,trace,false);\n'+s[b:]
s=s.replace('    trace={};table.maskReads=0;auto farN=Far::night_scene','''    if(isNight(g)) { ++nightDispatch;assert(trace.count==refHillTrace.count); }
    trace={};table.maskReads=0;widths=0;
    auto routed=FarNight::hills(s,g,tex,smp,tex,tex,0,table,table,sizes);
    assert(table.maskReads==hillReads && widths==1);
    nightHillErr+=delta(refHill,routed);nightHillUV+=!uvSubset(refHillTrace,trace,false);
    nightHillReduced+=trace.count<refHillTrace.count;
    if(!isNight(g)) assert(trace.count==refHillTrace.count);
    trace={};table.maskReads=0;auto farN=FarNight::night_scene''')
s=s.replace('int idx[]={0,1,4,7};','int idx[]={0,1,3};').replace(',Fine::hills','').replace(',Fine::night_scene','')
s=s[:s.index('    if(isNight(g)) {++blendNightSkip')] + s[s.index('\n}\n\nint main()'):]
s=s.replace('for(int k=0;k<8;k++)','for(int k=0;k<6;k++)')
s=s[:s.index('    std::printf("Far hills')] + '''    std::printf("Far hills=%d reduced=%d nightDispatch=%d\\n",farHill,farHReduced,nightDispatch);
    std::printf("FarNight direct=%d directReduced=%d routed=%d routedReduced=%d routedUV=%d\\n",
        farNight,farNReduced,nightHillErr,nightHillReduced,nightHillUV);
    mismatches+=farHill+farNight+farUV+nightHillErr+nightHillUV+cityErr+sandErr;
    std::printf("total errors=%d sandDirect=%d cityDirect=%d farCombinedUV=%d\\n",mismatches,sandErr,cityErr,farUV);
    assert(farNReduced && (nightDispatch==total || farHReduced) && (!nightDispatch || nightHillReduced));
    for(int k=1;k<6;k++)assert(less[k] && !more[k]);
#ifndef PROBE
    assert(!mismatches);
#endif
}
'''
p.write_text(s)
