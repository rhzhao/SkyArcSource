"""Host-only mutations. Each must fail at the named fixture, not just fail to build."""
from pathlib import Path
import os
import subprocess
import tempfile
import check
from patch import _one


def main():
    if not __debug__: raise SystemExit("assertions required")
    a = (check.A1/"hardware.metal").read_text()
    source = check.build(a)
    tmp = check.JOB/"tmp"
    folder = Path(tempfile.mkdtemp(dir=tmp,prefix="mutations-"))
    for i,(label,method,old,new,case) in enumerate((
        ("wrong same-paint ID", "dg_entry", "5u, cityInfo.x,",
         "5u, (cityInfo.x==4.f && surfaceColors[9].w==surfaceColors[4].w)?9.f:cityInfo.x,", "same-paint-lower-id"),
        ("reorder near relief", "g_entry", "if ((_e72.y >= 0.0f) && (!(water_1)",
         "if ((_e72.y >= 0.0f) && (_e72.x < hit_3.d) && (!(water_1)", "expanded-6-to-6.001"),
        ("city overrides air tie", "g_entry", "if (_e43.d < limit_6)", "if (_e43.d < limit_6 || (_e43.d == limit_6 && trace.cityReads && trace.airReads))", "air-part-and-city-ties"),
        ("drop background", "g_entry", "return metal::mix(background, _e41.rgb, _e41.weight",
         "return metal::mix(background, _e41.rgb, 1.0f", "miss/sky"),
        ("stale city after relief", "g_entry", "hit_3 = _e89;\n                g3City = false;",
         "hit_3 = _e89;", "expanded-6-to-6.001"),
        ("poison a losing aircraft", "dg_entry", "winner = G3Candidate {6u,",
         "if(winner.tag>=16777216.f) obs.kind=7u; winner = G3Candidate {6u,", "bad-air-then-terrain"),
        ("strict y boundary", "g_entry", "r_3.y <= 0.78f", "r_3.y < 0.78f", "ray-y-limit"),
        ("one ULP distance", "dg_entry", "5u, cityInfo.x, _e43.d,",
         "5u, cityInfo.x, nextafterf(_e43.d,0.f),", "coplanar-different-paint"),
    )):
        body=check.fn(source,method)
        text=_one(source,body,_one(body,old,new))
        target=folder/f"bad-{i}"
        subprocess.run(["clang++","-std=c++17","-fno-modules","-ffp-contract=off",
                        "-O0","-x","c++","-","-o",str(target)],input=text.encode(),
                       env=dict(os.environ,TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/"modules")),check=True)
        result=subprocess.run([str(target)],text=True,capture_output=True)
        if result.returncode!=1 or not result.stderr.startswith(case+" failed "):
            raise AssertionError((label,result.returncode,result.stderr))
        print("REJECT",label,"=>",result.stderr.strip())


if __name__=="__main__":
    main()
