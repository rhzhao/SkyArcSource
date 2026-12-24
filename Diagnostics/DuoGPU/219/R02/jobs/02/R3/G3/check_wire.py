"""Synthetic host checks. No captured images or Apple APIs."""
import io
import struct
import zlib
from collections import Counter
from copy import deepcopy
import wire


def packed(k,i,d,m):
    return [(magic | (k<<24) | i,struct.unpack("<I",struct.pack("<f",x))[0])
            for magic,x in ((0xe0000000,d),(0xe0000000,d),(0xc0000000,m),(0xc0000000,m))]


def sample(lib=3,quality=1,night_shot=0):
    # Header shape and routing are checked with actual Q1/Q2 sizes in main.
    # Only row/CRC tests below use a reduced synthetic 2x2 payload.
    w,h=wire.SIZES[quality]
    table=wire.registry("GC3")
    files=[];sides=[]
    nora,serial,shot,period,t=(0,123,night_shot,3,"5.25000") if night_shot else (1,565,4,int(lib!=2),"16.80000")
    mixed=lib==5
    selected=1 if mixed else lib
    raw=[0.]*192;raw[112:114]=[float(w),float(h)];raw[172:174]=[1.,1.]
    globals_=list(struct.unpack("<192I",struct.pack("<192f",*raw)))
    trace=dict(generation=1,city=[[5,11,12]]*5,terrain=[99,22,55],vehicle=[55,77],
               vehicle_triangles=15,pages=[[False,[2,3,4]],[True,[1,2,3]]],proxy=[2,3,4])
    ray=dict(generation=1,scene2=25,vehicle6=15,relief5=99,vehicle_input=[55,77],
             colors3=400,paint7=528,sizes20=[48,400,528])
    main=dict(globals=globals_,ray=ray,attachments=[1,2],static=[3,4])
    probe=deepcopy(main)
    probe["globals"][119]=struct.unpack("<I",struct.pack("<f",219.))[0]
    assets=dict(water=[1,2,3],cars=[[2,3,4,5]],block_count=3,lights=4,trees=5,sun_channels=[[3,4,5,6]])
    objects=dict(trace=trace,world=[1,2,3,4,5],aircraft=[[[2,3,4],[5,6]]]*5,
                 city=[[[2,3,4],[5,6]]],land=[[1,2,3],[5,6]],assets=assets)
    sources=dict(**assets,installed=dict(site="Renderer.pending.try_recv",serial=2,objects=deepcopy(objects)),
                 bindings=dict(main=main,probe=probe,mirror=None,shadow_ray=ray if period<2 else None,mirror_readers=2),
                 packed=dict(aircraft=[[5,6]]*5,city=[[5,6]],land=[5,6],active=[]))
    state=dict(quality=quality,period=period,camera=0,selection=[lib in (2,3),lib==3,lib==4,mixed],
               library=selected,town=lib,globals=globals_,trace=trace,sources=sources,shadow=dict(generation=1,globals=globals_) if period<2 else None,mirror=None,
               world=[1,2,3,4,5],land=[1,2,3],planar=False,traffic=[1,23],
               aircraft=[[2,3,4]]*5,city=[[2,3,4]],active=[],uploads=[0,0])
    for i,key in enumerate(wire.LABELS):
        sha=table[key][str(selected)];run="fixture-"+key
        header=f"GP219v1 {w} {h} {serial} {shot} {period} {t} {selected} {sha} 1234567890abcdef {nora} 0 {run}\n"
        data=b""
        if (w,h)==(2,2):
            value=packed(0,0,0,0) if night_shot else packed(5,4,20.,0x28080)
            data=struct.pack("<II",*value[i])+struct.pack("<II",*packed(0,0,0,0)[i])*3
        crc=zlib.crc32(data)
        files.append(io.BytesIO(header.encode()+data+struct.pack("<I",crc)))
        sides.append(dict(schema="GP219-R2",variant="GC3",run=run,plane=key,serial=serial,shot=shot,
            cold=False,same_command=True,resources="1234567890abcdef",seal="a0b1c2d3e4f56789",
            payload_crc32=crc,library_sha256=sha,town_sha256=table[key][str(lib)],
            inputs=deepcopy(state)))
    return files,sides


def reject(label,fn):
    try: fn()
    except ValueError as exc:
        print("REJECT",label,str(exc)[:90]);return
    raise AssertionError(label)


def main():
    if not __debug__: raise SystemExit("assertions required")
    for k in range(7):
        a=packed(k,4 if k>1 else 0,20 if k>1 else 0,0 if k<2 else 3 if k==6 else 0x28080)
        assert wire.pixel(a,(5,5,5))==k
    for label,idx,field in (("same paint different primitive",1,0),("1-bit distance",1,1),
                            ("C/E mismatch",2,0),("1-bit material",3,1)):
        a=packed(5,4,20,0x28080);slot=list(a[idx]);slot[field]^=1;a[idx]=tuple(slot)
        reject(label,lambda:wire.pixel(a,(6,5,7)))
    for label,params in (("city out of range",(5,5,20,0x28080)),("bad terrain branch",(6,4,6,4)),
                         ("overflow",(7,0,0,0)),("water",(13,3,15,0x28080)),("stale miss",(1,1,0,0)),
                         ("negative zero",(0,0,-0.,0)),("nonfinite",(5,4,float("nan"),0x28080)),
                         ("fractional material",(5,4,15,65536.5)),("air AS bounds",(2,5,20,0x28080)),("bad paint",(2,4,20,0x38080))):
        reject(label,lambda:wire.pixel(packed(*params),(5,5,5)))
    table=wire.registry("GC3")
    for q in (1,2):
        for lib in range(1,6):
            files,sides=sample(lib,q,46 if lib>3 else 0)
            rows=[wire.header(f.readline(512),s,"GC3",key,table)
                  for f,s,key in zip(files,sides,wire.LABELS)]
            assert len(set(rows))==1
    print("PASS 5 real-size header selections x 2 quality tiers, 4 planes each (synthetic)")
    wire.SIZES={1:(2,2)}
    files,sides=sample()
    def test(v="GC3",allow=False):
        for f in files: f.seek(0)
        return wire.compare(files,sides,v,allow)
    print("PASS 2x2",test())
    src=sides[2]["inputs"]["sources"]
    for label,mapping,key,value in (("self-pair",sides[1],"plane","A-E"),("origin",sides[2],"same_command",False),
         ("cold",sides[0],"cold",True),("stale generation",sides[3]["inputs"]["trace"],"generation",3),
         ("camera",sides[3]["inputs"],"camera",1),("library",sides[0]["inputs"],"library",5),
         ("wrong SHA",sides[0],"library_sha256","0"*64),("CRC",sides[1],"payload_crc32",0),
         ("wrong plane globals",src["bindings"]["probe"]["globals"],119,0),
         ("air AS",src["bindings"]["probe"]["ray"],"vehicle6",0),
         ("stale install",src["installed"],"serial",0),
         ("packed page changed",src["packed"],"city",[[1,2]]),
         ("asset changed",src,"block_count",7)):
        before=mapping[key];mapping[key]=value
        reject(label,test)
        mapping[key]=before
    reject("retired family",lambda:test("GI"))
    for shot in (46,49):
        files,sides=sample(5,1,shot)
        reject("empty by default",test)
        status=test("GC3",True)
        assert status["status"]=="EMPTY_NIGHT_CONTROL_ONLY" and not status["release"]
        print("PASS fixed",shot,status["status"])
    for counts,shot,p,nora in ((Counter(no_ray=3,miss=1),46,3,"0"),(Counter(no_ray=4),47,3,"0"),
                               (Counter(no_ray=4),46,1,"0"),(Counter(no_ray=4),46,3,"1")):
        reject("invalid empty control",lambda:wire.classify(counts,shot,p,nora,True))


if __name__=="__main__": main()
