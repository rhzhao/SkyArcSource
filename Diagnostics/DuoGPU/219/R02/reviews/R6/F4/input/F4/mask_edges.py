"""All A1 and Pave/Far/FarNight mask extracts must agree before a single host probe."""
import os
import subprocess
import check
import cpu
import core
import patch


def source():
    unique=set()
    for lib in core.HASHES:
        src=(check.B/(lib+".metal")).read_text()
        common=cpu.take(src,"noise","slab_finish","city_floor")
        for fn in (patch.transform_pave,patch.transform_far,patch.transform_far_night):
            unique.add(common+"\n"+core._func(fn(src),"f4Paving"))
    assert len(unique)==1
    pair=unique.pop()
    # Capture the actual tile, selected half and bit in each copy before lookup.
    helpers=[]
    for name in ("city_floor","f4Paving"):
        original=core._func(pair,name)
        site="    float _e44 = g.canopy_origin.x;"
        anchor="(p_58.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0)"
        for suffix,expr in (("Native",anchor),("Rounded","roundedGrid(p_58.xz)"),
                            ("Fused","fusedGrid(p_58.xz)"),("WrongSub",anchor),("WrongHalf",anchor)):
            probe=core._edit(original,name+"(",name+suffix+"(")
            probe=core._edit(probe,anchor,expr)
            if suffix=="WrongSub":
                probe=core._edit(probe,"metal::fract(grid) * 6.0","wrongSub(grid)")
            if suffix=="WrongHalf":
                probe=core._edit(probe,"? flags.y : flags.x","? flags.x : flags.y")
            helpers.append(core._edit(probe,site,"    recordCell(grid,cell_6,sub,bit_1);\n"+site))
    body=(check.J/"fixture.cpp").read_text().replace("// @MSL@",cpu.translate(pair)+"\n"+
            (check.J/"mask_grid.cpp").read_text()+"\n"+cpu.translate("\n".join(helpers)))
    return (body+(check.J/"mask_edges.cpp").read_text()).encode()


def require_clean(log):
    code=source()
    expected=[]
    for flags in cpu.FLAGS:
        key=check.sha(code+" ".join(flags).encode())[:16]
        expected.extend([" ".join(["mask",key,*flags]),
                         "native/rounded/fma x=6840 z=8622 errors=0 wrongBitDetected=15462",
                         "lookup wrongSub=8 wrongHalf=4 nativeErrors=0 bits=0,3,17,18,33",
                         "seams=441 cases=79380 hits=11322 errors=0"])
    if log.splitlines()!=expected:
        raise ValueError("Pave/Far/FarNight: incomplete or differing grid proof, retain A")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    raw=source()
    check.T.mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(check.T),CLANG_MODULE_CACHE_PATH=str(check.T/"modules"))
    for flags in cpu.FLAGS:
        key=check.sha(raw+" ".join(flags).encode())[:16]
        binary=check.T/("mask-"+key)
        print("mask",key,*flags,flush=True)
        subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(binary)],
                       input=raw,env=env,cwd=check.J,check=True)
        subprocess.run([str(binary)],env=env,cwd=check.J,check=True)
