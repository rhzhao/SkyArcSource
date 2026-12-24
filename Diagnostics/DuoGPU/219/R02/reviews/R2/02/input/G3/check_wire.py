"""In-memory GP wire negative controls. No device graphics or image files."""
import io
import struct
import zlib
import wire


def packed(k,i,d,m):
    return [(magic | (k<<24) | i,struct.unpack("<I",struct.pack("<f",x))[0])
            for magic,x in ((0xe0000000,d),(0xe0000000,d),(0xc0000000,m),(0xc0000000,m))]


def sample(variant):
    table=wire.registry(variant)
    files=[];sides=[]
    raw=[0.]*192;raw[112:114]=[1536.,1081.];raw[172]=1.
    for i,key in enumerate(wire.LABELS):
        sha=table[key]["3"];run="fixture-"+key
        header=f"GP219v1 1536 1081 565 4 1 16.80000 3 {sha} 1234567890abcdef 1 0 {run}\n"
        data=struct.pack("<II",*packed(5,4,20.,0x28080)[i])+struct.pack("<II",*packed(0,0,0,0)[i])*(1536*1081-1)
        crc=zlib.crc32(data)
        files.append(io.BytesIO(header.encode()+data+struct.pack("<I",crc)))
        sides.append(dict(schema="GP219-R2",variant=variant,run=run,plane=key,serial=565,shot=4,
            cold=False,same_command=True,resources="1234567890abcdef",seal="a0b1c2d3e4f56789",
            payload_crc32=crc,library_sha256=sha,town_sha256=sha,
            inputs=dict(quality=1,period=1,camera=1,selection=[True,True,False,False],library=3,town=3,
                        globals=list(struct.unpack("<192I",struct.pack("<192f",*raw))),
                        trace=dict(generation=1,city=[[5,11,12]]*5,terrain=[99,22,55],vehicle=[55,77]),
                        world=[1,2,3,4,5],land=[1,2,3],planar=False,traffic=[1,23],
                        aircraft=[[2,3,4]]*5,city=[[2,3,4]],active=[],uploads=[0,0])))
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
        assert wire.pixel(a,(5,5))==k
    for label,idx,field in (("same paint different primitive",1,0),("1-bit distance",1,1),
                            ("C/E mismatch",2,0),("1-bit material",3,1)):
        a=packed(5,4,20,0x28080);slot=list(a[idx]);slot[field]^=1;a[idx]=tuple(slot)
        reject(label,lambda:wire.pixel(a,(6,5)))
    for label,params in (("city out of range",(5,5,20,0x28080)),("bad terrain branch",(6,4,6,4)),
                         ("overflow",(7,0,0,0)),("water",(13,3,15,0x28080)),("stale miss",(1,1,0,0)),
                         ("negative zero",(0,0,-0.,0)),("nonfinite",(5,4,float("nan"),0x28080)),
                         ("fractional material",(5,4,15,65536.5)),("bad paint",(2,4,20,0x38080))):
        reject(label,lambda:wire.pixel(packed(*params),(5,5)))
    files,sides=sample("GI")
    def test(v="GI"):
        for f in files: f.seek(0)
        return wire.compare(files,sides,v)
    print("PASS",test())
    for label,mapping,key,value in (("self-pair",sides[1],"plane","A-E"),("origin",sides[2],"same_command",False),
                                    ("cold",sides[0],"cold",True),("stale generation",sides[3]["inputs"]["trace"],"generation",3),
                                    ("camera",sides[3]["inputs"],"camera",0),("library",sides[0]["inputs"],"library",5),
                                    ("wrong SHA",sides[0],"library_sha256","0"*64),("CRC",sides[1],"payload_crc32",0)):
        before=mapping[key];mapping[key]=value
        reject(label,test)
        mapping[key]=before
    reject("mixed diagnostic families",lambda:test("G"))


if __name__=="__main__": main()
