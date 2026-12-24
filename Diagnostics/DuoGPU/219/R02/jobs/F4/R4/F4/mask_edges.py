"""All A1 and Pave/Far mask extracts must agree before a single host probe."""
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
        for fn in (patch.transform_pave,patch.transform_far):
            unique.add(common+"\n"+core._func(fn(src),"f4Paving"))
    assert len(unique)==1
    body=(check.J/"fixture.cpp").read_text().replace("// @MSL@",cpu.translate(unique.pop()))
    return (body+(check.J/"mask_edges.cpp").read_text()).encode()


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
