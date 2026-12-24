"""GC3 command-local evidence, cross-checked against producer and consumer observations."""
from verify import check
from gi_protocol import numbers, SUN_BITS
import struct

# G1 R3 Inputs::new upload records, in Metal texture binding order.
TEXTURES=((0,"noise",256,256,30,2),(1,"height",3073,3073,55,4),
          (2,"Instrument atlas",512,288,10,1),(3,"grove",1024,1024,70,4),
          (4,"ridge mask",1537,1537,70,4),(11,"Map-fixed twilight clouds",3072,3072,30,2),
          (12,"Arc 49 paint",2048,2048,70,4))



def positive(n):
    return type(n) is int and n>0


def validate_sources(s):
    src=s["sources"]
    inst=src["installed"]
    obj=inst["objects"]
    trace=s["trace"]
    packed=src["packed"]
    check(inst["site"]=="Renderer.pending.try_recv" and positive(inst["serial"])
          and obj["world"]==s["world"],"unbound scene installation")
    # These are independent counters. The R3 capture format has no shared snapshot ID.
    check(positive(trace["generation"]),"invalid Trace generation")
    binding=src["bindings"]
    readers=[s, trace, binding["main"]["ray"],binding["probe"]["ray"]]
    if s["planar"]:
        readers.extend([binding["mirror"]["ray"],s["mirror"]])
    if s["period"]<2:
        readers.extend([binding["shadow_ray"],s["shadow"],s["foliage"]])
    initial=obj["trace"]
    rebuilt=initial!=trace
    if rebuilt:
        # The original installed object is immutable. A frame-local commit must
        # bind the new Trace to this particular scene and every current reader.
        commit=src["trace_commit"]
        check(positive(initial["generation"]) and trace["generation"]>initial["generation"]
              and positive(commit["install_serial"]) and commit["install_serial"]==inst["serial"]
              and commit["trace"]==trace and commit["world"]==s["world"]
              and commit["content"]==inst["content"] and commit["resources"]==inst["resources"],
              "unbound local Trace rebuild")
        if "trace_generation" in inst:
            check(positive(inst["trace_generation"]) and inst["trace_generation"]==initial["generation"],
                  "stale installation record")
    else:
        check("trace_commit" not in src,"unexpected alternate Trace")
        commit=inst
    readers.append(commit)
    if rebuilt or any("scene_snapshot_id" in r for r in readers):
        token=s.get("scene_snapshot_id")
        check(isinstance(token,str) and token.strip() and all(r.get("scene_snapshot_id")==token for r in readers)
              and positive(commit.get("trace_generation")) and commit["trace_generation"]==trace["generation"],
              "unbound or stale scene/Trace snapshot")
    elif "trace_generation" in inst:
        check(positive(inst["trace_generation"]) and inst["trace_generation"]==trace["generation"],
              "stale installed Trace")
    check(src["sun_channels"]==[list(SUN_BITS[i][:3]) for i in (2,0,1)] and
          s["globals"][180]==struct.unpack("<I",struct.pack("<f",src["block_count"]))[0],
          "wrong sun channels or block count")
    assets={k:src[k] for k in ("water","cars","block_count","lights","trees","sun_channels")}
    check(obj["assets"]==assets and positive(src["block_count"]) and numbers(src["water"],3) and min(src["water"][:2])>0
          and src["cars"] and all(numbers(v,4) and v[0] and v[0]%40==0 and v[2] for v in src["cars"]) and
          numbers([src["lights"],src["trees"]],2) and src["sun_channels"] and
          all(numbers(v,3) for v in src["sun_channels"]),"missing scene assets")
    check(trace["pages"]==[[False,v] for v in s["city"][1:]+s["city"][:1]]+[[True,s["land"]]]
          and trace["proxy"]==s["aircraft"][2] and type(trace["indexed"]) is bool,
          "wrong Trace producer order, terrain or proxy")
    for k in ("city","aircraft"):
        check(len(packed[k])==len(s[k]) and obj[k]==[list(v) for v in zip(s[k],packed[k])],
              "stale packed "+k)
    check(obj["land"]==[s["land"],packed["land"]] and
          [v[0] for v in packed["active"]]==[v[0] for v in s["active"]],"land or active page mismatch")
    for v in packed["city"]+packed["aircraft"]+[packed["land"]]+[m for _,m in packed["active"]]:
        check(numbers(v,6) and v[0]>0 and v[2]>0 and v[4] in (2,4) and v[2]%v[4]==0 and v[5] in (0,1),"invalid mesh upload")
    b=src["bindings"]
    main=b["main"]
    probe=s["globals"].copy()
    probe[119]=0x435b0000  # 219.0f
    check(main["globals"]==s["globals"] and b["probe"]["globals"]==probe and
          b["mirror_readers"]==2 and (b["mirror"] is not None)==s["planar"],"invalid reader bindings")
    if s["planar"]:
        check(b["mirror"]["globals"]==s["mirror"]["globals"],"mirror bind drift")
    for event in (b["probe"],b["mirror"]):
        if event is not None:
            check(all(event[k]==main[k] for k in ("static","attachments","ray")),"different pass bindings")
    ray=main["ray"]
    check(b["shadow_ray"]==(ray if s["period"] in (0,1) else None),"stale shadow rays")
    city=sum(c[0] for c in trace["city"])
    vehicle=trace["vehicle_triangles"]
    check(all(positive(n) and n<=2**24 for n in (city,vehicle,trace["terrain"][0])) and ray["generation"]==trace["generation"] and ray["scene2"]==city
          and ray["relief5"]==trace["terrain"][0] and ray["vehicle6"]==vehicle
          and ray["vehicle_input"]==trace["vehicle"] and ray["sizes20"]==
          [16*src["block_count"],16*city,16*(vehicle+18)] and ray["colors3"]==16*city
          and ray["paint7"]==16*(vehicle+18),"wrong Trace binding or resource size")
    tex=main["static"]
    grid=tex["grid"]
    check(tex["samplers"]==[[0,True],[1,False]] and all(type(v) is bool for _,v in tex["samplers"]) and
          grid==obj["images"]["blocks"] and numbers(grid,2) and grid[0]>=16*src["block_count"] and
          grid[0]%16==0 and grid[1]==s["world"][4],"sampler or grid mismatch")
    images=tex["images"]
    check(len(images) in (6,7) and [v for _,v in images]==obj["images"]["textures"]
          and [images[1][1][-1],images[4][1][-1]]==s["world"][2:4],"texture catalogue mismatch")
    for (slot,data),(i,name,w,h,fmt,stride) in zip(images,TEXTURES):
        check(slot==i and data[:-1]==[name,[w,h],fmt,stride,w*h*stride] and numbers([data[-1]],1),
              "bad texture slot or bytes "+name)
    check([r[0] for r in main["attachments"]]==[5,6,7,9,10],"dynamic slot drift")
    # src218 scene.rs:765-767 binds district at 7 and the shock layer at 10.
    # G1 R3 never records a same-command writer for the district texture.
    for slot,w,h,fmt,written in main["attachments"]:
        check(positive(w) and positive(h) and positive(fmt) and type(written) is bool
              and (slot!=5 or written==(s["period"]<2)) and (slot!=6 or written)
              and (slot!=7 or not written) and (slot!=9 or s["period"]<2 or not written),
              "wrong attachment producer")
    writers={slot for slot,w,h,fmt,changed in main["attachments"] if changed}
    check(b["producers"]==[dict(slot=k,globals=s["globals"],static=tex) for k in (10,6,9) if k in writers],
          "cloud, shock or foliage producer drift")
    draws=b["draws"]
    check(len(draws)==2 and draws[0]==draws[1] and draws[0]["grid_bytes"]==4*assets["water"][1],
          "grid or replay draw mismatch")
    active=dict(s["active"])
    stored=dict(packed["active"])
    seen=set()
    for key,mesh,upload,last in draws[0]["fine"]:
        check(key not in seen and key in active and active[key]==mesh and stored[key]==upload and
              numbers([last],1) and last*upload[4]<=upload[2],"foreign page or invalid draw count")
        seen.add(key)
    end=0
    for a,z in draws[0]["water"]:
        check(numbers([a,z],2) and end<=a<z<=assets["water"][1] and a%3==z%3==0,"water draw range")
        end=z
    return inst["serial"]
