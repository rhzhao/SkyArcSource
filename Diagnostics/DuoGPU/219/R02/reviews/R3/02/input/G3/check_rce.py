"""Local extraction checks. G2 owns the independent exact terrain observer."""
import patch
import check
import rce

TESTS = """
static void check_row(const Log& a) {
    G3ReliefRow rows[2];
    int which=-1;
    for (int i=0; i<a.queries; ++i) if(a.calls[i].kind==4) {
        REQUIRE(which<0);
        which=i;
    }
    for(int j=0;j<2;++j){
        trace=Log{};
        G3ReliefRow row={};
        row.issued=999;
        auto entry=j==0?raw_A:raw_GC3;
        auto rgb=entry(row,f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
        REQUIRE(same(a.color,rgb) && trace.queries==a.queries);
        REQUIRE(row.issued==uint(which>=0)&&row.reserved==0);
        if(which>=0) {
            Record actual=a.calls[which];
            REQUIRE(same(actual.origin,row.originBound.xyz) && same(actual.dir,row.directionBias.xyz));
            REQUIRE(actual.lo==row.directionBias.w && actual.lo==6.f);
            REQUIRE(actual.hi==metal::max(row.originBound.w,6.f+.001f));
            REQUIRE(row.result.y==float(actual.id));
            REQUIRE(row.result.x==(actual.id<0?row.originBound.w:actual.d));
            if(j==0) { ++issued; misses+=(actual.id<0); expanded+=(row.originBound.w<6.001f); }
        }
        rows[j]=row;
    }
    REQUIRE(__builtin_memcmp(&rows[0],&rows[1],sizeof(rows[0]))==0);
}
"""


def build(a):
    text=check.build(a)
    fragments=["static int issued=0,misses=0,expanded=0;"]
    for arm in ("A","GC3"):
        body=rce.snippet(a,arm)
        assert body.count("reliefHit(")==1 and body.count("terrainReturn(")==1
        assert "skip" not in body and "scene_ray(" not in body
        assert body== (check.JOB/"side"/arm/(next(n for n,h in patch._RT.items() if h==check.HASH(a))+".inc")).read_text()
        if arm=="GC3":
            body=body[len(rce._RECORD):]
        fragments.append(check.convert(body.replace("g3RceReflection(","raw_"+arm+"(")))
    text=patch._one(text,"static void test_probes(","\n".join(fragments)+TESTS+"\nstatic void test_probes(")
    text=patch._one(text,"    test_probes(a);","    check_row(a);")
    text=patch._one(text,"    int fixed=n;","""    f=Fixture{}; f.wall(nextafterf(6.f,7.f),3);
    check("expanded-empty-raw-bound",3,3);
    f=Fixture{}; f.pos={-24575.5f,-.5f,0}; f.g.eye=metal::v4(f.pos,0); f.wall(128,2);
    check("negative-edge",3,2);
    f.g.eye.x=f.pos.x=24576; check("positive-open-edge",3,2);
    int fixed=n;""")
    text=text[:text.index('    printf("PASS')]+r'''    REQUIRE(issued>misses && misses>0 && expanded>0 && sizeof(G3ReliefRow)==48);
    printf("PASS synthetic A/GC3 raw capture total=%d issued=%d misses=%d expanded=%d\n",n,issued,misses,expanded);
}
'''
    return text.replace("if(kind>=0) printf", "if(false) printf")


if __name__=="__main__":
    if not __debug__: raise SystemExit("assertions required")
    cases={}
    for name in patch._RT:
        cases.setdefault(build((check.A1/name).read_text()),[]).append(name)
    for text,names in cases.items():
        print(*names,flush=True)
        check.compile_run(text,["-O1","-ffp-contract=fast"])
