"""Static provenance and reversible reductions. Emits diffs, never full variants."""
from difflib import unified_diff
from textwrap import indent
import json
import sys
from io_archive import LIBS,PROOF,archived,csv_text,need,put,registry,sha
from patch import _change,rejoin

ENTRY="metal::float3 city_reflection"
PROCS=("scene_ray","flying","city_ray","building_light","reliefHit","terrainReturn")
ARGS="g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes"
CALL="    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, "+ARGS+");"
ALIAS="""    Bounce _e41;
    {
        // duo219 R02 GC3 glass local
        const metal::float3 p_20 = o_3;
        const metal::float3 r_3 = ray_6;
        const float fp_1 = fp_2;
        const float dist_3 = dist_15;
        const bool water_1 = false;
"""
JOIN="        _e41 = scene_ray(p_20, r_3, fp_1, dist_3, water_1, "+ARGS+");"
OPTICS="""    float _e14 = g.optics.x;
    if (_e14 < 0.5) {
        Bounce _e17 = hit_3;
        return _e17;
    }
"""


def once(text,old,new):
    need(text.count(old)==1,old[:60])
    return text.replace(old,new)


def function(s,signature):
    start=s.index("\n"+signature+"(\n")+1
    return s[start:s.index("\n}",start)+2]


def delta(a,b,name,left="a",right="b"):
    return "".join(unified_diff(a.splitlines(True),b.splitlines(True),left+"/"+name,right+"/"+name))


def check_sources(a,gs,gis,gcs,gc):
    # Reconstruct both failed controls from A, including the original 219
    # shared body and the exact aliases used in the 221 local copy.
    scene=function(a,"Bounce scene_ray")
    entry=function(a,ENTRY)
    need(entry.index("float _e19 = g.optics.x;")<entry.index("(_e19 < 0.5)")<entry.index(CALL),"optics gate")
    clone=once(scene,"Bounce scene_ray(","Bounce g3_glass_ray(")
    prefix="// duo219 R02 G3 glass only split\n"+clone+"\n\n"
    with_unused=once(a,entry,prefix+entry)
    active_call=CALL.replace("scene_ray(","g3_glass_ray(")
    need(once(with_unused,CALL,active_call)==gs,"219 must be an exact clone and one redirected call")
    body=scene.split("\n) {\n")[1].split("    return _e114;")[0]
    raw=once(body,OPTICS,"").replace("_e25","g3Aircraft").replace("_e41","g3Limit")
    local=indent(raw,"    ")+"        _e41 = _e114;"
    need(once(a,CALL,ALIAS+local+"\n    }")==gcs,"221 local expansion changed")
    for name,text in (("GS",gs),("GCS3",gcs),("GC3",gc)):
        need(function(text,"Bounce scene_ray")==scene,"shared function drift "+name)
    # The extra 220 arm is historical context only. Its complete source delta
    # is a boolean alias used at three sites, retaining all three callers.
    in_place=once(scene,"    float _e21 = g.canopy_origin.z;",
                  "    const bool g3Glass = !water_1;\n    float _e21 = g.canopy_origin.z;")
    need(in_place.count("!(water_1)")==3,"220 gates")
    need(once(a,scene,"// duo219 R02 G3 in-place split\n"+in_place.replace("!(water_1)","g3Glass"))==gis,
         "unexpected 220 change")
    need(once(gc,function(gc,ENTRY),entry)==a,"GC3 outside entry")
    need(function(gc,ENTRY).index("reliefHit(")<function(gc,ENTRY).index("building_light("),"GC3 identification")
    need(gcs.index("building_light(",gcs.index(ALIAS))<gcs.index("reliefHit(",gcs.index(ALIAS)),"GCS3 order")
    old=once(gs,active_call,CALL)
    new=once(gcs,local,JOIN)
    need(old==with_unused and once(old,prefix,"")==a,"219 rejoin")
    need(once(new,ALIAS+JOIN+"\n    }",CALL)==a,"221 alias collapse")
    return old,new


def main(emit):
    index=[]
    graph=[]
    reg=registry()
    for i,lib in enumerate(LIBS,1):
        name=lib+".metal"
        ids={k:v[str(i)] for k,v in reg.items()}
        paths={"A":"baseline/A1","GS219":"jobs/02/R2/G3/full/GS","GIS220":"jobs/02/R2/G3/full/GIS",
               "GCS221":PROOF+"/GS","GC221":PROOF+"/G"}
        src={k:archived(v+"/"+name,ids[k]).decode() for k,v in paths.items()}
        a=src["A"]
        if lib=="hardware":
            need(delta(a,src["GS219"],name,"A","GS").encode()==archived("jobs/02/R1/G3/GS.hardware.diff"),
                 "219 R1 historical diff")
        src["rejoin219"],src["rejoin221"]=check_sources(*src.values())
        for tag,s in src.items():
            # Counts are source call sites only. The dormant 219 body remains
            # in the file, hence separate counts for its live call graph.
            total=[s.count(x+"(")-1 for x in PROCS]
            active=total.copy()
            if tag=="rejoin219":
                active[1:]=[n-1 for n in active[1:]]
            split=tag in ("GS219","GCS221","GC221")
            need(active==([2,2,5,2,2,2] if split else [3,1,4,1,1,1]),"unexpected graph "+tag)
            need(s.count("= scene_ray(")==active[0],"callee count")
            calls=[x for x in s.splitlines() if "= scene_ray(" in x]
            need([x for x in calls if ", true, g," in x]==
                 [x for x in a.splitlines() if "= scene_ray(" in x and ", true, g," in x],"water call sites")
            for head in ("Bounce flying","Bounce air_intersection","CityHit city_ray","CityHit city_query",
                         "__attribute__((noinline)) metal::float2 reflectedHit","metal::float2 reliefHit",
                         "Bounce terrainReturn","metal::float3 building_light","metal::float3 water_radiance",
                         "fragment sea_fsOutput sea_fs"):
                need(function(s,head)==function(a,head),head)
            primary="private" if tag=="GS219" else "local" if split else "shared"
            graph.append(dict(library=lib,source=tag,sha256=sha(s),glass=primary,
                              active_scene_false=active[0]-2,active_scene_true=2,
                              **{"active_"+x:v for x,v in zip(PROCS[1:],active[1:])},
                              declared_flying_calls=total[1],scene_line=s[:s.index("Bounce scene_ray(")].count("\n")+1,
                              glass_line=s[:s.index(ENTRY+"(")].count("\n")+1))
        for tag,out in (("GS219","rejoin219"),("GCS221","rejoin221")):
            before,after=src[tag],src[out]
            hunk=delta(before,after,name)
            need(_change(before,hunk)==after and _change(after,hunk,True)==before,"round-trip")
            file=f"diff/{tag}/{name}.diff"
            put(file,hunk,emit)
            index.append(dict(parent=tag,library=name,patch=file,input=sha(before),joined=sha(after),diff_sha256=sha(hunk)))
            if not emit:
                need(rejoin(before)==after and rejoin(after,reverse=True)==before,"source identity")
                for bad,rev in ((src["GC221"],False),(a,False),(after,False),(before,True),(before+" ",False)):
                    try:
                        rejoin(bad,reverse=rev)
                    except ValueError:
                        continue
                    raise ValueError("accepted foreign or repeated edit")
    put("calls.csv",csv_text(graph),emit)
    text=json.dumps(index,indent=2)+"\n"
    put("changes.json",text,emit)
    print("index",sha(text))
    print("5 libraries, 2 archived controls, all 10 exact forward/reverse hunks")
    if not emit: print("50 rejected wrong-input or direction combinations; no live installation")


if __name__=="__main__":
    main(sys.argv[1:]==["--archive"])
