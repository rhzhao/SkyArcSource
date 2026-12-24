"""JF4-R6-01. Host-only extraction from untouched A1, never an MSL arm."""
import os
import subprocess
import sys
import check
import core as c
import cpu
import lighting

J=check.J
CALL="metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);"
OTHER="metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);"


def contact(original,mode):
    assert mode in ("A","split","on","tooShort","center")
    if mode=="A": return original
    fn=c._edit(original,"metal::float3 street_contact(","metal::float3 street_private(")
    if mode=="split": return fn
    edge="            float edge_3 = metal::max(gap.x, gap.y);\n"
    fn=c._edit(fn,edge,"")
    test={"on":"edge_3 >= 8.0","tooShort":"edge_3 >= 4.94","center":"metal::length(q_16) >= 8.0"}[mode]
    # Exact existing gap, after the negative-tag test, before height/key/length.
    # The loop increments at its head, as for the original negative-tag continue.
    line="            float above_1 ="
    gate=edge+"            if ("+test+") { ++visit.skipped; continue; }\n"
    fn=c._edit(fn,line,gate+line)
    assert fn.index("if (_e61 < 0.0)")<fn.index("float edge_3")<fn.index("++visit.skipped")<fn.index(line)
    assert fn.count("blocks[")==original.count("blocks[")==4
    return fn


def source(lib):
    src=(check.B/(lib+".metal")).read_text()
    assert check.sha(src.encode())==c.HASHES[lib]
    land=c._func(src,"landscape")
    assert land.count(CALL)==land.count(OTHER)==1 and land.count("street_contact(")==2
    assert c._func(src,"land_fs").count("landscape(")==1
    mirror=c._func(src,"mirror_land_fs")
    assert mirror.count("landscape(")==1
    clip=c._part(mirror,"    float _e6 = g.origin.y;","    metal::float4 _e21 = landscape(")
    clip=c._edit(clip,"metal::discard_fragment();","return true;")
    original=c._func(src,"street_contact")
    shared=lighting.shared(lib,src)
    assert not any(x in shared for x in ("f4Slopes","f4Paving","F4RockData","cloudTrial","namespace split"))
    lo=shared.index("struct type_15 {")
    hi=shared.index("struct type_20 {",lo)
    shared=shared[:lo]+(J/"street_table.cpp").read_text()+shared[hi:]
    shared+=cpu.translate("bool clipped(Surface s_7, constant Globals& g) {\n"+clip+"    return false;\n}\n")
    # Separate diagnostic copy, never used as the reference colour. Check
    # each term, including ones that an earlier record could have masked.
    diagnostic=contact(original,"split").replace("street_private(","diagnose(")
    site="            visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));"
    diagnostic=c._edit(diagnostic,site,site+"""
            if (edge_3 >= 8.0) {
                ++neutral;
                assert((bits(path_1) & 0x7fffffffu) == 0u);
                assert((bits(garden) & 0x7fffffffu) == 0u);
                assert(bits(_e174) == bits(1.0) && key >= 0.0 && key <= 1.0);
                assert(bits(visibility) == bits(_e169));
            }""")
    shared+="static unsigned neutral;\n"+cpu.translate(diagnostic)+"\n"
    base=lighting.subset(src,"A")
    assert base.count(CALL)==1 and OTHER not in base
    for mode in ("A","split","on","tooShort","center"):
        helper=contact(original,mode)
        call=CALL if mode=="A" else CALL.replace("street_contact(","street_private(")
        body=c._edit(base,CALL,"visit.active=true;\n            "+call+
                      "\n            visit.active=false; visit.reached=true; visit.result=_e1685;")
        tail="            if ((dist_16 > 2170.0)"
        body=c._edit(body,tail,"            visit.n=n_27; visit.color=c_23; visit.vis=vis_3;\n"+tail)
        if mode in ("tooShort","center"):
            body=""  # wrong paths only run on individual records
        shared+="\nnamespace "+mode+" {\nusing namespace base;\n"
        if mode!="A": shared+=cpu.translate(helper)+"\n"
        shared+=cpu.translate(body)+"\n}\n"
    shared+="constexpr int library="+str(list(c.HASHES).index(lib))+";\n"
    return (shared+(J/"street.cpp").read_text()).encode()


if __name__=="__main__":
    if not __debug__: raise RuntimeError("assertions required")
    check.T.mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(check.T),CLANG_MODULE_CACHE_PATH=str(check.T/"modules"))
    for lib in c.HASHES:
        raw=source(lib)
        for flags in cpu.FLAGS:
            key=check.sha(raw+" ".join(flags).encode())[:16]
            out=check.T/("street-"+key)
            print("street",lib,key,*flags,flush=True)
            subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(out)],
                           input=raw,env=env,cwd=J,check=True)
            subprocess.run([str(out)],env=env,cwd=J,check=True)
        if "--one" in sys.argv: break
