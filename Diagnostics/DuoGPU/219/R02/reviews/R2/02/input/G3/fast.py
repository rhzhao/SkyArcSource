"""Localize FP reassociation failures. A mismatch is never a pass."""
from pathlib import Path
import patch
import check
import check_diag

COUNTERS = r"""
static const char* armNames[]={"GS","G","GI","GIS","GT","GIS_water","GI_water","G_A_EC","G_G_EC","GI_A_EC","GI_G_EC"};
static int countDiff[11][7]={};
static int iteration=-1;
static int armSlot=0;
static float peak[11]={};
static void recordColor(int arm,float3 a,float3 b,Pick winner,int col){
    if(!same(a,b)){
        if(!countDiff[arm][col]) printf("first %s col=%d fixture=%s index=%d k=%d id=%d d=%.9g RGB %08x,%08x,%08x vs %08x,%08x,%08x\n",
            armNames[arm],col,current,iteration,winner.kind,winner.id,winner.d,
            bits(a.x),bits(a.y),bits(a.z),bits(b.x),bits(b.y),bits(b.z));
        countDiff[arm][col]++;
        for(int k=0;k<3;k++)peak[arm]=fmaxf(peak[arm],fabsf(a[k]-b[k]));
    }
}
static void compare(const Log& a,const Log& b){
    int arm=armSlot++;
    REQUIRE(arm<7);
    countDiff[arm][0]+=a.queries!=b.queries;
    for(int i=0;i<a.queries && i<b.queries;i++){
        auto x=a.calls[i],y=b.calls[i];
        countDiff[arm][0]+=!(x.kind==y.kind&&same(x.origin,y.origin)&&same(x.dir,y.dir)&&
            x.lo==y.lo&&x.hi==y.hi&&x.id==y.id&&x.d==y.d);
    }
    countDiff[arm][1]+=!same(a.final,b.final);
    countDiff[arm][2]+=!(same(a.material.xyz,b.material.xyz)&&a.material.w==b.material.w&&same(a.normal,b.normal));
    countDiff[arm][3]+=a.bounce.d!=b.bounce.d;
    countDiff[arm][4]+=a.bounce.weight!=b.bounce.weight;
    recordColor(arm,a.bounce.rgb,b.bounce.rgb,a.final,5);
    recordColor(arm,a.color,b.color,a.final,6);
}
"""

REPORT=r"""
    puts("fast-math localization. Probe RGB only in last column. Counts are not timings.");
    puts("arm ray_delta winner_delta material_or_normal_delta d_delta weight_delta shaded_delta rgb_delta peak");
    int failed=0;
    for (int i=0;i<11;i++){
        printf("%s",armNames[i]);
        for(int col=0;col<7;col++){
            if(i>=7 && col!=6) printf(" -");
            else printf(" %d",countDiff[i][col]);
            failed+=countDiff[i][col];
        }
        printf(" %.9g\n",peak[i]);
    }
    printf("fast_math_status=%s\n",failed?"DIFFERENCE_KEEP_A":"NO_DIFFERENCE_IN_FIXTURE");
"""


def localize(s):
    s=s[:s.index("static void compare(")]+COUNTERS+s[s.index("static void test_probes"):]
    s=s.replace("REQUIRE(same(rgb,a.color));","recordColor(7+j,a.color,rgb,a.final,6);")
    s=s.replace("current=name;", "current=name;armSlot=0;")
    s=s.replace('check("seeded");','iteration=i;check("seeded");')
    s=s.replace("if(kind>=0) printf", "if(false) printf")
    return s[:s.index('    printf("PASS')]+REPORT+"}\n"


def main():
    cases={}
    for name in patch._RT:
        body=check_diag.build((check.A1/name).read_text())
        cases.setdefault(localize(body),[]).append(name)
    for body,names in cases.items():
        print(*names,"-O1 -ffast-math -ffp-contract=fast",flush=True)
        check.compile_run(body,["-O1","-ffast-math","-ffp-contract=fast"])


if __name__=="__main__":
    main()
