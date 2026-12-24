"""Rebuild the massing of selected surveyed lots before extracting Blender walls.

Use the untouched survey as input every time. Repack its *same* shape batches
so the renderer, roof lamps, reflections and detail layers see identical poses.
"""
from collections import Counter,defaultdict
from math import hypot, sin, cos, pi, sqrt
from struct import unpack_from,pack,iter_unpack
from zlib import crc32,compress,decompress
import json

# Materials here are linear, just like the source city's instance paints.
rock=(.58,.495,.364)
red=(.27,.108,.064)
cream=(.79,.727,.59)
iron=(.069,.085,.10)
verdigris=(.08,.235,.22)
brass=(.44,.225,.096)
slab=(.38,.36,.33)
garden=(.098,.226,.076)
# name, local window profile, core, trim and native distant-window mode
types=[
 ('Warehouse',2,red,rock,3), ('Mansard',8,rock,iron,3),
 ('Deco',3,rock,brass,4), ('Radio',10,red,cream,3),
 ('Streamline',4,cream,verdigris,2), ('Ribbon',0,slab,cream,2),
 ('Metropolitan',7,slab,iron,4), ('Terrace',6,rock,cream,2),
 ('Rotunda',4,rock,brass,4), ('Atrium',1,cream,verdigris,2),
 ('Solar',11,iron,brass,1), ('Foundry',9,red,iron,3)]
# Hand-placed skyline composition. Use survey coordinates so reordering
# parcel IDs cannot transfer the foreground treatment to an unrelated lot.
corners={(2157,-2712):2,(2487,-2787):5,(2458,-2694):4,(2273,-2709):8,
         (2482,-2848):7,(2001,-2951):3,(2176,-2959):6,(2059,-3015):2}
def design(x,z,style,i,parts,placed):
    if any(m[16]==15 for m in parts):return None
    if (round(x),round(z)) in corners:return corners[round(x),round(z)]
    if style==11 and i in (2,20):return None
    if style in (6,7,8,9,10):return None
    seed=crc32(f'{x}/{z}'.encode())
    if style in (1,2) and seed%5<2:return None
    if style in (0,3) and seed%6==0:return None
    if style==4 and i in (3,7,10):return None
    h=max(m[5] for m in parts if m[16] in (1,2,3,4,5))
    # Retain the waterfront's mix of old wharves, conversions and later infill.
    pool=([0,1,11,5,7,9] if h<38 else [1,2,3,5,6,7,9,10,11] if h<73
          else [2,3,5,6,7,9,10])
    if style==4:pool=[4,8,9,2]
    elif style==11:pool=[2,3,5,6,7,9,10,8]
    def cost(k):
        score=(crc32(f'{seed}:{k}'.encode())%1000)/1000
        for X,Z,K in placed:
            if k==K:score+=max(0,1-hypot(x-X,z-Z)/295)**2*5
        return score
    return min(pool,key=cost)

def mass(parts,t,seed):
    body=max((m for m in parts if 1<=m[16]<=5),key=lambda m:m[5])
    name,style,wall,trim,mode=types[t]
    W,D=hypot(body[1],body[3]),hypot(body[7],body[9])
    c,s=body[1]/W,body[3]/W
    x,z=body[10],body[12]
    base=parts[0][11]+parts[0][5]*.5
    H=body[11]+body[5]*.5-base
    sign=(-1,1)[seed%2]
    out=[parts[0]]
    assert parts[0][16]==7 and H>10
    def box(u,y,v,w,h,d,col=wall,mat=0,shape=3,slope=0.):
        assert min(w,h,d)>0
        a,b=cos(slope),sin(slope)
        out.append(['native-'+str(shape),c*w*a,b*w,s*w*a,-c*h*b,h*a,-s*h*b,-s*d,0.,c*d,
                    x+c*u-s*v,base+y+h*.5,z+s*u+c*v,*col,mat])
    # Each tier has an actual load-bearing volume, cornice and returned sides.
    def tier(u,v,y,h,w,d,shape=3):
        box(u,y,v,w,h,d,wall,mode,shape)
        box(u,y+h-.17,v,w+.85,.47,d+.85,trim,6,shape)
        if t in (0,1,2,3,11):
            box(u,y+h-1.04,v,w+.58,.33,d+.58,trim,0,shape)
    roundplan=t in (4,8)
    shape=4 if t==4 else 6 if t==8 else 3
    # Arcade, shopfront, entry canopy.
    box(0,0,0,W-.8,5.36,D-.8,iron,5,shape)
    box(0,5.1,0,W+.9,.63,D+.9,trim,0,shape)
    if not roundplan:
        for j in range(7):
            box((j-3)*W*.157,0,D*.5,.81,5.15,1.,rock)
        box(0,3.8,D*.5+.62,W*.43,.31,2.15,trim)
        box(0,0,D*.5-.25,W*.22,3.8,.39,iron)
        for j in (-1,1):box(j*.99,0,D*.5,1.91,3.31,.32,verdigris)
    u=v=0.
    w,d=W,D
    lo=5.7
    if t in (2,3,7,9):
        steps={2:3,3:2,7:4,9:3}[t] if H>52 else 2
        split={2:.54,3:.72,7:.32,9:.42}[t]
        for j in range(steps):
            hi=H if j==steps-1 else 5.7+(H-5.7)*(split+j*(1-split)/(steps-1))
            r=j/(steps-1)
            w=W*(1-r*(.49 if t in (2,3) else .22))
            d=D*(1-r*(.46 if t in (7,9) else .31))
            u=sign*(W-w)*(.43 if t==3 else .35 if t==9 else 0)
            v=(D-d)*(-.41 if t==7 else .26 if t==9 else 0)
            tier(u,v,lo,hi-lo,w,d)
            for a in (-1,1):
                if t in (2,3):
                    for k in (-1,1):
                        box(u+w*.395*k,lo,v+d*.5*a,1.54,hi-lo+1.45,1.48,rock if t==3 else cream)
                        box(u+w*.395*k,hi+.8,v+d*.5*a,1.67,.83,1.62,brass)
                elif j<steps-1:
                    for k in range(4):
                        px=u+w*(.085+k*.097)*a
                        edge=v+d*.5-1.4 if t==7 else v-d*.5+1.25
                        box(px,hi+.25,edge,w*.093,.69,1.7,slab)
                        box(px,hi+.91,edge,w*.087,1.4+.36*(k%3),1.51,garden,0,14)
            lo=hi
    elif roundplan:
        hi=H*.80
        tier(0,0,lo,hi-lo,w,d,shape)
        w,d=W*.78,D*.78
        tier(0,0,hi,H-hi,w,d,shape)
        if t==4:
            for i in range(1,max(2,round((hi-lo)/7.3))):
                y=lo+i*(hi-lo)/max(2,round((hi-lo)/7.3))
                box(0,y,0,W+2.6,.68,D+2.6,cream,0,shape)
                box(0,y+.69,0,W+2.1,.23,D+2.1,verdigris,0,shape)
        else:
            for j in range(8):
                a=j*pi/4
                box(.49*W*sin(a),lo,.49*D*cos(a),1.65,hi-lo+2,1.65,cream)
    else:
        tier(0,0,lo,H-lo,w,d)
        if t in (5,6,10):
            # Off-centre solid lift core breaks the horizontal bands.
            for a in (-1,1):
                box(a*(W*.5-.83),lo,sign*D*.19,3.4,H-lo+2,D*.26,slab if t==6 else wall)
                for j in (-1,0,1):
                    box(a*(W*.5+.88),lo,sign*D*.19+j*D*.065,.22,H-lo+1,.38,trim)
        if t==6:
            for j in range(1,4):
                box(0,lo+(H-lo)*j/4,0,W+2,.86,D+2,iron,14)
    # Different rooftop silhouettes, including tank legs, mansard dormers,
    # stepped lanterns, pergolas and sawtooth northlights.
    if t==1:
        r=min(7.,W*.18)
        for j in range(5):
            box(0,H+.26+j*r/5,0,w-j*.075*w,r/5+.01,d-j*.075*d,iron,12)
        for a in (-1,1):
            for j in range(-2,3):
                box(j*w*.164,H+.32,a*d*.464,2.3,2.41,d*.112,rock)
                box(j*w*.164,H+.66,a*(d*.52+.03),1.56,1.79,.11,iron)
                box(j*w*.164,H+2.72,a*d*.464,2.65,.26,d*.132,verdigris)
        box(0,H+r+.26,0,w*.6,.5,d*.6,verdigris)
    elif t in (2,3,8):
        cap=6 if t==8 else 3
        rise=min(16,H*.135)
        for j in range(3):
            r=.74-.17*j
            y=H+.29+j*rise/3
            box(u,y,v,w*r,rise/3,d*r,iron if j==1 else wall,14 if j==1 else 0,cap)
            box(u,y-.14+rise/3,v,w*r+.6,.38,d*r+.6,brass if t==2 else trim,0,cap)
            if t!=8:
                for side in (-1,1):
                    for n in range(-2,3):
                        box(u+w*r*.173*n,y,v+side*d*r*.502,.56,rise/3+.22,.61,cream if t==3 else trim)
        box(u,H+rise+.52,v,w*.36,1.4,d*.36,verdigris if seed%3 else iron,0,cap)
        if t==3:
            for j in range(6):box(u,H+rise+1.91+j*2,v,.71,2,.71,cream if j%2 else red)
    elif t==0:
        for a in (-1,1):
            for b in (-1,1):box(w*.23+a*1.64,H+.26,b*1.64,.28,3.6,.28,iron)
        box(w*.23,H+3.8,0,5.7,4.75,5.7,brass,0,4)
        box(w*.23,H+8.55,0,6.,1.5,6.,iron,0,5)
        box(-w*.24,H+.25,0,w*.29,3.6,d*.66,red)
        box(-w*.24,H+3.84,0,w*.31,.3,d*.69,iron)
    elif t==11:
        for j in range(4):
            box((j-1.5)*w*.232,H+1.42,0,w*.25,.27,d*.88,iron,12,3,.29)
            box((j-1.5)*w*.232+w*.104,H+.25,0,.34,1.37+w*.033,d*.87,verdigris)
            box((j-1.5)*w*.232,H+.25,0,w*.227,1.18,d*.86,slab)
    elif t==4:
        box(0,H+.24,0,w*.65,4.62,d*.65,verdigris,14,4)
        box(0,H+4.79,0,w*.93,.62,d*.93,cream,0,4)
        box(0,H+5.4,0,w*.48,6.6,d*.48,verdigris,0,14)
    else:
        box(u,H+.22,v,w*.54,4.14,d*.37,slab,14)
        box(u,H+4.34,v,w*.58,.47,d*.41,trim)
        if t in (7,9):
            for a in (-1,1):
                box(u,H+.24,v+a*d*.34,w*.8,.61,2.4,trim)
                for j in range(6):
                    box(u+w*(j-2.5)*.133,H+.84,v+a*d*.34,1.78,3.+j%3,1.95,garden,0,14)
        if t in (5,10):
            for j in range(8):
                box(u+(j-3.5)*w*.107,H+.27,v-d*.335,w*.096,.5,d*.19,iron,11)
        if t==6:
            box(u+w*.28,H+.22,v+d*.29,w*.19,7.3,d*.3,slab)
            box(u+w*.28,H+7.52,v+d*.29,w*.22,.6,d*.33,brass)
    return out

def encode(m):
    # Canonicalize negative zero in the survey, which has passed through JSON.
    rgb=[round(255*sqrt(v)) for v in m[13:16]]
    return int(m[0][7:]),pack('<12f4B',*m[1:13],*rgb,m[16])

def rebuild(city,assets):
    remove=Counter()
    add=defaultdict(list)
    placed=[]
    registry={}
    def replace(row,parts):
        remove.update(encode(m) for m in row[4])
        for m in parts:
            k,record=encode(m)
            add[k].append(record)
        row[4]=parts
    sites=city['groups']
    twin=sites['anchor-gateway'][0]
    tower=[m for m in twin[4] if abs(m[4])<1.]
    assert len(tower)==len(twin[4])-20
    replace(twin,tower)
    for st in (11,5,4,0,3,1,2):
        k='tower-'+str(st)
        for i,row in enumerate(sites[k]):
            x,z,_,_,parts=row
            t=design(x,z,st,i,parts,placed)
            if t is None:continue
            placed.append((x,z,t))
            registry[k,i]=t
            replace(row,mass(parts,t,crc32(f'{x}/{z}'.encode())))
    import runpy
    nordic=runpy.run_path(str(assets.parent/'tools/nordic.py'))
    for k,rows in sites.items():
        if k.startswith('house-'):
            for i,row in enumerate(rows):
                replace(row,nordic['shell'](row[4],crc32((k+str(i)).encode())))
    raw=decompress((assets/'district.bin').read_bytes())
    magic,nv,ni,batches,p,e=unpack_from('<6I',raw)
    cursor=24+p*28+e*4
    stream=bytearray(raw[:cursor])
    for b in range(batches):
        n,h,count=unpack_from('<3I',raw,cursor)
        cursor+=12
        begin=cursor
        cursor+=n*12+h*4
        end=cursor+count*52
        poses=bytearray()
        for values in iter_unpack('<12f4B',memoryview(raw)[cursor:end]):
            record=pack('<12f4B',*(v or 0 for v in values))
            if remove[b,record]:
                remove[b,record]-=1
            else:poses.extend(record)
        poses.extend(b''.join(add[b]))
        new=len(poses)//52
        stream.extend(pack('<3I',n,h,new))
        stream.extend(raw[begin:cursor])
        stream.extend(poses)
        cursor=end
        nv+=n*(new-count)
        ni+=h*(new-count)
    assert cursor==len(raw) and not sum(remove.values())
    stream[4:12]=pack('<II',nv,ni)
    (assets/'district-era.bin').write_bytes(compress(stream,6))
    (assets/'eras.json').write_text(json.dumps({
        'centres':[[round(x,2),round(z,2)] for x,z,_ in placed],
        'source':{k:len(r) for k,r in sites.items() if k.startswith('tower-')},
        'families':dict(Counter(types[t][0] for t in registry.values())),
        'parcels':{k+'.'+str(i):types[t][0] for (k,i),t in registry.items()},
        'fan_roofs':sum(any(m[16]==17 for m in r[4]) for k in sites if k.startswith('tower-') for r in sites[k])
    },indent=2))
    print('Changed masses',len(registry),Counter(registry.values()),flush=True)
    # The optional local catalogue is regenerated from the same native
    # transforms. Keep the web model alongside the updated native instance.
    overrides={k:[r[4] for r in rows] for k,rows in sites.items()
               if k.startswith(('tower-','house-')) or k=='anchor-gateway'}
    from pathlib import Path
    Path('.local/catalog/era-poses.json').write_text(json.dumps(overrides))
    return registry
