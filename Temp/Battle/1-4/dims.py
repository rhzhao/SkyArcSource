import struct,sys
for f in ["arc09-lod2","fleet-liner"]:
    d=open(f"graphics/assets/{f}.mesh","rb").read()
    n=struct.unpack_from("<I",d,8)[0];c=12
    for part in range(n):
        _,nv,ni=struct.unpack_from("<3I",d,c);c+=12
        P=[struct.unpack_from("<3f",d,c+44*i) for i in range(nv)];c+=nv*44+ni*4
        if part<3 or f!="arc09-lod2": print(f,part,[(round(min(p[k] for p in P),2),round(max(p[k] for p in P),2)) for k in range(3)])
        if part==0 and f=="arc09-lod2":
            for z in range(-12,12,2):
                Q=[p for p in P if z<=p[2]<z+2]
                if Q: print(z,"x",round(max(p[0] for p in Q),2),"y",round(min(p[1] for p in Q),2),round(max(p[1] for p in Q),2))
