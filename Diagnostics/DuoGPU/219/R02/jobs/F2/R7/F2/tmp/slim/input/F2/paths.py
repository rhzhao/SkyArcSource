"""Record static paths separately from reachable fixed-part statements and GPU evidence."""
import csv
import sys
import patch
from verify import BUILDS, JOB, LIBS, fn


def main():
    from msl219 import Analysis
    if not __debug__:
        raise ValueError("assertions required")
    table=csv.writer(sys.stdout,lineterminator="\n")
    table.writerow(["variant","mode","lib","entry","part","clip_before_derivatives","normal_chain",
        "A_static_fwidth","build_static_fwidth","reachable_local_if_surviving",
        "hills_for_this_part","A_static_ray_ops","build_static_ray_ops","A_static_tex_ops",
        "build_static_tex_ops","gpu_quad","gpu_hits","gpu_samples"])
    base=patch.baseline()/"A1"
    routes={"facade_fs":("3.5","none"),"facade_clip_fs":("3.5","y<0"),
            "terrain_fs":("0.0","none"),"land_fs":("input","none"),
            "mirror_land_fs":("input","y<0 or (optics.x>0.5 and part>=91)")}
    def counts(analysis,name):
        ops=analysis.profile(name)
        return [sum(n for (cat,k,_),n in ops.items() if cat==kind and (kind!="deriv" or k=="fwidth"))
                for kind in ("deriv","ray","tex")]
    for lib in LIBS:
        file=lib+".metal"
        a=(base/file).read_text()
        original=Analysis(a)
        for v,(_,sub,_) in BUILDS.items():
            for mode in ("split","on"):
                z=(JOB/"generated"/sub/mode/file).read_text()
                assert patch.sha256(z.encode()).hexdigest()==patch.reference(v,mode)[file]
                result=Analysis(z)
                assert fn(a,"district_normal")==fn(z,"district_normal")
                for name,(part,clip) in routes.items():
                    caller=fn(z,name)
                    special=v=="entry" and part=="3.5" and lib!="night"
                    assert caller.replace("f2_facade_landscape(","landscape(")==fn(a,name)
                    call="f2_facade_landscape(" if special else "landscape("
                    assert call in caller
                    if clip!="none":
                        assert caller.index("discard_fragment(")<caller.index(call)
                    else:
                        assert "discard_fragment(" not in caller
                    if part!="input":
                        assert ".part = "+part+";" in caller
                    aw,ar,at=counts(original,name)
                    bw,br,bt=counts(result,name)
                    assert aw==3 and bw==(1 if special and mode=="on" else 3)
                    table.writerow([v,mode,lib,name,part,clip,"local dy/dx cross(dy,dx) -> fwidth(local)",
                        aw,bw,1,"unreachable" if part=="3.5" else "retain generic guards",
                        ar,br,at,bt,"待采","待采","待采"])
if __name__=="__main__":
    main()
