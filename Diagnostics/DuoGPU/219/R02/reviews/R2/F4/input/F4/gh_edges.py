"""Replay the exact F4 winner block from the sealed package, without G3."""
from pathlib import Path
import os
import subprocess
import check
import core as c
import glass_patch

J=Path(__file__).resolve().parent
T=J/"tmp"


def source(lib):
    def read(folder):
        return (folder/(lib+".metal")).read_text()
    src=read(check.B)
    block=read(J/"gh/on")
    assert block==glass_patch.glass_block(src)
    variants=[read(J/"evidence"/arm) for arm in ("F4-split","F4-on","Pair-on","Serial-on","Glass-on","Extended-on")]
    body=check.host(src,*variants)
    # The common extraction emits both implementations from the sealed files.
    template=(J/"fixture.cpp").read_text().split("int main() {")[0]
    template=c._edit(template,"static Trace trace;","static Trace trace; static int addressCount; static uint64_t heightAddr[160];")
    template=c._edit(template,"        ++trace.reads;","""        ++trace.reads;
        assert(addressCount<160);
        heightAddr[addressCount++]=(uint64_t(uv.x)<<32)|uv.y;""")
    return c._edit(template,"// @MSL@",body)+(J/"gh_edges.cpp").read_text()


def main():
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    env=dict(os.environ,TMPDIR=str(T),CLANG_MODULE_CACHE_PATH=str(T/"modules"))
    for lib in c.HASHES:
        code=source(lib).encode()
        for flags in (["-O0","-fno-fast-math","-ffp-contract=off"],["-O1","-DPROBE","-ffast-math","-ffp-contract=fast"]):
            print(lib,*flags,flush=True)
            binary=T/("gh-edges-"+lib+"-"+flags[0][1:])
            subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(binary)],
                           input=code,env=env,cwd=J,check=True)
            subprocess.run([str(binary)],env=env,cwd=J,check=True)


if __name__=="__main__":
    main()
