import csv,struct,math
R="1-8/crates/sky-world/src/battle/registry/"
d=open(R+"roofs.bin","rb").read()
B=[]
for r in list(csv.reader(open(R+"registry.csv")))[1:]:
    if r[2]=="retired":continue
    f=lambda k:float(r[k]);nx,nz,off=int(r[15]),int(r[16]),int(r[17])
    roof=[x*.01 for x in struct.unpack_from(f"<{nx*nz}H",d,2*off)]
    B.append(dict(id=int(r[0]),key=r[1],dist=r[3],x=f(5),base=f(6),z=f(7),h=f(9),hx=f(8),hz=f(10),rx=f(13),rz=f(14),nx=nx,nz=nz,roof=roof,top=max(roof)))
print(len(B),"taller than box by >1m:",sum(b["top"]>b["h"]+1 for b in B),"max real top",max(b["base"]+b["top"] for b in B),"max box top",max(b["base"]+b["h"] for b in B), "worst",max((b["top"]-b["h"],b["id"],b["key"]) for b in B))
def ok(b):
    # solid flat centre, and nobody else's roof grid within reach of the drop
    c=[b["roof"][j*b["nx"]+i] for i in range(b["nx"]) for j in range(b["nz"]) if abs((i+.5)/b["nx"]-.5)*2*b["rx"]<4 and abs((j+.5)/b["nz"]-.5)*2*b["rz"]<4]
    if not c or min(c)<.8*b["h"]:return False
    return all(o is b or math.hypot(o["x"]-b["x"],o["z"]-b["z"])>math.hypot(o["rx"],o["rz"])+8 for o in B)
good=[b for b in B if ok(b)]
print(len(good))
seen=set()
for b in good:
    if b["dist"] not in seen or "fact" in b["key"] or "lake" in b["key"]:
        seen.add(b["dist"]);print(b["id"],b["key"],b["dist"],b["x"],b["base"],b["z"],"h",b["h"],"half",b["hx"],b["hz"])
