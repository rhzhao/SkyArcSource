"""Street elevations for the twelve downtown parcel types, in local metres.
Profiles run the length of a pier or a floor. Only the individual sashes
split by bay, keeping this much cheaper than a mesh box for each window.
"""
from math import pi,cos,sin

PEARL,STEEL,COPPER,SLATE,SHADOW,WOOD,LIME,CAST,BRICK,SHALE,GREEN,VENT=range(4,16)
# floor height, bay width, solid pier fraction, sill and head fractions,
# principal finish choices, trim. Indices follow Web urbanSkyline.styles.
STREETS=[
    (3.88,3.85,.24,.22,.15,(CAST,LIME,SHALE),STEEL),
    (3.87,3.58,.32,.20,.15,(LIME,CAST,LIME),PEARL),
    (3.58,3.16,.43,.26,.18,(BRICK,BRICK,BRICK),LIME),
    (3.91,3.12,.44,.23,.18,(LIME,LIME,CAST),COPPER),
    (3.52,3.62,.27,.24,.15,(LIME,CAST,LIME),PEARL),
    (4.12,3.62,.17,.17,.11,(SHALE,CAST,CAST),STEEL),
    (3.63,3.84,.29,.22,.16,(LIME,LIME,CAST),PEARL),
    (3.94,4.15,.31,.24,.14,(CAST,SHALE,BRICK),COPPER),
    (3.46,3.25,.47,.26,.17,(LIME,BRICK,LIME),WOOD),
    (3.84,3.63,.42,.21,.17,(BRICK,CAST,BRICK),LIME),
    (3.85,3.25,.40,.24,.18,(BRICK,LIME,CAST),COPPER),
    (4.05,4.18,.21,.22,.12,(SHALE,CAST,LIME),STEEL),
    (3.12,3.57,.48,.28,.21,(LIME,BRICK,CAST),WOOD)
]

def street(style,seed,index,wall,verts,faces,slots,era=None):
    a,b,c,d,n,w,h,mode=wall
    house=style==12
    if house and w<3.:
        # Chimneys are solid masonry, with a flared cap.
        start=len(verts)
        for v,distance in ((0.,.053),(.91,.053),(.91,.104),(1.,.104)):
            verts.extend([a.lerp(d,v)+n*distance,b.lerp(c,v)+n*distance])
        for j in range(3):
            i=start+2*j
            faces.append((i,i+1,i+3,i+2))
            slots.append(BRICK if j==0 else LIME)
        return 0,0
    step,pitch,pier,sill,head,materials,trim=STREETS[style]
    finish=materials[seed%3]
    lobby=mode==5 and a.y<24 and h<6
    if lobby:
        pier,sill,head=.23,.075,.235
    if era is not None and not lobby:
        # Punched masonry, stacked fluting, postwar ribbons, deep sun screens.
        pitch,pier,sill,head,finish,trim=[
          (3.38,.46,.27,.19,BRICK,LIME),(3.18,.48,.26,.20,LIME,SHALE),
          (3.16,.54,.18,.16,LIME,COPPER),(3.49,.53,.25,.16,BRICK,LIME),
          (4.33,.21,.39,.22,LIME,COPPER),(6.86,.13,.39,.23,CAST,PEARL),
          (4.54,.48,.34,.17,CAST,SHALE),(4.5,.30,.28,.21,LIME,PEARL),
          (3.14,.44,.24,.18,LIME,COPPER),(3.92,.38,.28,.16,LIME,COPPER),
          (3.37,.27,.21,.14,SHALE,COPPER),(4.1,.32,.34,.22,BRICK,SHALE)][era]
    # Slightly vary office bay rhythm and alternate paired windows.
    if style in (0,2,3,6,8,9):
        pitch*=.93+.06*((seed>>6)%4)
    floors=max(1,round(h/step))
    bays=max(1,round(w/pitch))
    dx=w/bays
    rise=h/floors
    # The original towers 0..3,5 have a full-height solid wrap on both
    # short ends. Step beyond the wrap on these faces only.
    side=index%4 in (0,1)
    offset=0.
    if era is None and not lobby and style in (0,1,2,3,5) and h>6:
        offset=.26 if side and (style in (0,3,5) or h>32.3) else 0.
    cache={}
    def v(x,y,z):
        k=x,y,z
        if k not in cache:
            cache[k]=len(verts)
            verts.append(a.lerp(b,x/w).lerp(d.lerp(c,x/w),y/h)+n*(offset+z))
        return cache[k]
    def quad(mat,*args):
        faces.append(tuple(v(*p) for p in args))
        slots.append(mat)
    def plate(x,X,y,Y,z,mat):
        quad(mat,(x,y,z),(X,y,z),(X,Y,z),(x,Y,z))
    def lip(x,X,y,H,z,mat):
        quad(SHADOW,(x,y,.12),(X,y,.12),(X,y,z),(x,y,z))
        plate(x,X,y,y+H,z,mat)
        quad(mat,(x,y+H,z),(X,y+H,z),(X,y+H,.12),(x,y+H,.12))
    # Deep window jambs and corner quoins. Some bays carry service risers
    # instead of windows, with ventilation grilles every few floors.
    for j in range(bays+1):
        r=dx*pier*.5
        x,X=max(0.,j*dx-r),min(w,j*dx+r)
        proud=style in (0,3,7,10) and j%3==0 and era not in (5,6)
        if era in (2,3,10) and 0<j<bays:
            mid=(x+X)*.5
            lip(x,X,h-.6,.41,.86,trim)
            plate(mid-.16,mid+.16,0.,h,.584,trim)
            for side in (-1,1):
                u=mid+side*.16
                quad(SLATE,(u,0,.18),(u,0,.584),(u,h,.584),(u,h,.18))
        depth=.35 if proud else .204
        plate(x,X,0,h,depth,finish)
        for u,z,Z in ((x,.047,depth),(X,depth,.047)):
            quad(SLATE,(u,0,z),(u,0,Z),(u,h,Z),(u,h,z))
        if proud:
            mid=(x+X)*.5
            plate(mid-.088,mid+.088,0,h,depth+.024,trim)
        if style in (2,3,8,9) and j<bays and dx>2.2:
            plate((j+.5)*dx-.056,(j+.5)*dx+.056,0,h,.085,WOOD if style==8 else SLATE)
    if style in (2,3,8,9) and h>8:
        # Rusticated corner blocks and a stepped cornice.
        for x in (0.,w-.71):
            for j in range(floors):
                y=rise*j
                plate(x,x+.71,y+.055,y+rise-.055,.392,LIME if style!=8 else WOOD)
        lip(0,w,h-.82,.24,.47,trim)
        lip(0,w,h-.59,.19,.35,SHALE)
    if style in (0,7,11) and h>26:
        # Louvered equipment bands separate stacked office neighbourhoods.
        for floor in range(6,floors,7):
            y=floor*rise
            plate(0,w,y-.43,y+.48,.237,VENT)
            lip(0,w,y+.48,.13,.51,STEEL)
    if style in (2,9) and h>10 and w>16 and index%4==2:
        # External stair on one courtyard-facing elevation. The projecting
        # landing, twin rail and folded stringer sit clear of the sill line.
        centre=w*(.32 if seed%2 else .68)
        a0,a1=centre-2.39,centre+2.39
        for j in range(floors-1):
            y,Y=j*rise+.38,(j+1)*rise+.38
            l,r=(a0,a1) if j%2==0 else (a1,a0)
            lip(a0-.62,a1+.62,y,.18,1.78,SHALE)
            plate(a0-.6,a1+.6,y+1.,y+1.1,1.75,SLATE)
            for x in [a0-.53,centre,a1+.53]:
                plate(x-.062,x+.062,y+.14,y+1.1,1.765,SLATE)
            for high,width in ((.14,.24),(1.,.105)):
                quad(SHALE,(l,y+high,1.69),(r,Y+high,1.69),
                     (r,Y+high+width,1.69),(l,y+high+width,1.69))
            for k in range(10):
                x=l+(r-l)*k/10
                y0=y+.28+(Y-y)*k/10
                quad(STEEL,(x,y0,.65),(x,y0,1.68),(x+(r-l)/10,y0,1.68),(x+(r-l)/10,y0,.65))
        lip(a0-.62,a1+.62,(floors-1)*rise+.38,.18,1.78,SHALE)
    # Keep storey transitions aligned around all four corners of a parcel.
    # Masonry cornices, planted galleries and recessed mechanical levels
    # use different profiles and intervals across the skyline.
    tall=not lobby and not house and floors>=4 and w>=3.4
    masonry=style in (2,3,8,9,10)
    garden=style in (1,4,6) or era==7
    plinth=min(2+seed%3,max(1,floors//4))
    crown=floors-max(1,min(4,floors//5))
    interval=6+(seed>>4)%5
    for row in range(floors):
        y,Y=row*rise,(row+1)*rise
        lo,hi=y+rise*sill,Y-rise*head
        band=finish
        if tall:
            if row<plinth:
                band=SHALE if masonry or garden else CAST
                lo-=rise*.054
            elif row>=crown:
                band=trim if masonry else PEARL if garden else SHALE
                hi+=rise*.044
            if row in (plinth,crown) or plinth<row<crown and (row-plinth)%interval==0:
                if masonry:
                    lip(0,w,y-.38,.31,.78,LIME)
                    lip(0,w,y-.061,.19,.94,trim)
                    for j in range(bays):
                        x=dx*(j+.5)
                        plate(x-.19,x+.19,y-.68,y-.065,.802,trim)
                        plate(x-.096,x+.096,y-.59,y-.18,.83,SHALE)
                elif garden:
                    lip(0,w,y-.27,.26,1.79,trim)
                    plate(0,w,y,y+.58,1.66,PEARL)
                    plate(0,w,y+.95,y+1.04,1.71,STEEL)
                    for j in range(bays):
                        x=dx*j+.12
                        plate(x-.082,x+.082,y+.48,y+1.02,1.69,SHALE)
                        if (seed+j+row)%4!=1:
                            plate(x+.11,x+.7*dx,y+.58,y+.87+.11*(j%3),1.54,GREEN)
                else:
                    plate(0,w,y-.39,y+.69,.646,VENT)
                    for height in (-.43,.04,.59):
                        lip(0,w,y+height,.126,.87,trim)
            if row==floors-1 and not masonry:
                lip(0,w,Y-.71,.19,.91,SHALE)
                for j in range(0,bays,2):
                    x=(j+.5)*dx
                    plate(x-.112,x+.112,y+.17,Y-.63,.706,trim)
            if row==0 and w>9 and index%4 in (0,2):
                lip(w*.22,w*.78,hi-.25,.19,1.96,trim)
                plate(w*.22,w*.78,hi-.49,hi-.25,1.9,SHALE)
        plate(0,w,y,lo,.156,band)
        plate(0,w,hi,Y,.156,band)
        if row==floors-1 or lobby:
            lip(0,w,Y-.3,.25,.57,trim)
        elif style in (0,3,4,7,10,11) and row%4==2:
            lip(0,w,Y-.235,.29,.42,trim)
        if house:
            plate(0,w,lo-.135,lo,.241,trim)
            if row==0 and index%4==2:
                plate(w*.5-.85,w*.5+.85,0.,2.31,.28,WOOD)
                lip(w*.5-1.24,w*.5+1.24,2.39,.22,1.14,SHALE)
        if style in (2,3,8,9) or lobby:
            plate(0,w,hi-.15,hi,.11,trim)
            plate(0,w,lo-.14,lo,.246,trim)
        if era in (4,5,6):
            lip(0,w,lo-.56,.48,.93 if era==6 else .63,trim if era==4 else finish)
            plate(0,w,lo-.087,lo+.023,.67,SHALE)
        # Identical adjacent panes share one recessed sheet, behind
        # the full-depth piers. Keep service bays opaque and isolated.
        run=0
        last=None
        for j in range(bays):
            service=bays>=7 and j==bays//2 and style in (0,1,6,7,11) and not lobby
            if service:
                material=VENT if row%3==1 else finish
            else:
                blind=(seed+row*17+(j//3)*7+index*19)%29
                glass=3 if blind<4 else 2 if style in (2,3,8,9,10) or blind<12 else seed%2
                if era in (0,1,2,3,4,5,6,8,11):glass=2+(blind<4)
                material=glass
            if material!=last:
                if last is not None:
                    plate(run*dx,j*dx,lo,hi,.054 if last<4 else .13,last)
                run=j
                last=material
        plate(run*dx,w,lo,hi,.054 if last<4 else .13,last)
        if lobby and w>10:
            # Portal and a cantilevered marquee over the central entrance.
            half=min(w*.27,5.1)
            lip(w*.5-half,w*.5+half,hi-.29,.26,1.83,trim)
            for s in (-1,1):
                x=w*.5+s*(half-.17)
                plate(x-.14,x+.14,0.,hi,1.64,trim)
        if style in (1,4,6) and h>8 and w>8 and row>0 and (style==4 or index%4>=2):
            for start,end in ((.09,.42),(.58,.91)):
                l,r=w*start,w*end
                if style==1 and row%2==0:continue
                if style==4:
                    if start>.5 or row%2==0:continue
                    l,r=.08*w,.92*w
                lip(l,r,y,.21,1.36,PEARL)
                plate(l,r,y+.21,y+.96,1.29,COPPER if (row+seed)%5==0 else finish)
                plate(l,r,y+1.13,y+1.22,1.34,SLATE)
                for x in (l,r):
                    plate(x-.07,x+.07,y+.92,y+1.19,1.32,STEEL)
                if (row+index+seed)%4==1:
                    plate(l+.3,r-.3,y+.94,y+1.37,1.19,GREEN)
        if style in (2,8,9) and row==floors-1 and dx>2.1 and index%4>=2:
            for j in range(bays):
                def arc(k,r):
                    angle=pi*k/6
                    return ((j+.5)*dx+cos(angle)*r,hi-.56+sin(angle)*.52*r,.256)
                r=dx*(1-pier)*.5
                for k in range(6):
                    quad(trim,arc(k,r),arc(k,r+.16),arc(k+1,r+.16),arc(k+1,r))
    return floors,bays

def rooftop(key, parts, shapes, seed):
    """Choose the highest upward-facing part of each local roof, including
    surveyed mast tips. A landing pad stays clear; use its peripheral plant."""
    import numpy as np
    candidates=[]
    for m in parts:
        if m[16] in (15,17):continue
        if m[11]+abs(m[5])<74:continue
        matrix=np.asarray(m[1:10]).reshape(3,3)
        pos=np.asarray(shapes[m[0]][0]).reshape(-1,3)@matrix+m[10:13]
        peak=pos[:,1].max()
        tip=pos[pos[:,1]>peak-.006].mean(axis=0)
        candidates.append((peak,tip,m))
    if not candidates:return []
    top,tip,m=max(candidates,key=lambda t:t[0])
    if top<78:return []
    phase=(seed%19)/19
    if key=='anchor-gateway':
        return [(x,247.485,z,phase) for x in (2264,2364) for z in (-2848,-2792)]
    if key=='anchor-spiral':
        return [(2703.244+17.5*s,266.255,-3544.193,phase) for s in (-1,1)]
    if key=='anchor-wheel':return [(*tip,phase)]
    if key=='tower-7':
        return [(*t,phase) for _,t,v in candidates if v[16]==0 and .59<v[5]<.66]
    if key=='tower-6':
        return [(*tip,phase)]
    if m[16]==13 or key.startswith('anchor'):
        return [(*tip,phase)]
    # Tall parapets on the larger Deco and office roofs were fitted
    # by civic_detail.rs, so put the lamps on their actual steel corner posts.
    for v in parts:
        w,d=(np.linalg.norm(v[i:i+3]) for i in (1,7))
        if v[0]=='native-3' and v[16] in (1,4) and v[5]>55 and w>21 and d>18 and abs(v[11]-v[5]*.5-28.54)<.01:
            x_axis,z_axis=np.asarray(v[1:4])/w,np.asarray(v[7:10])/d
            center=np.array((v[10],v[11]+v[5]*.5+1.24+(4.2 if v[16]==4 else 2.6),v[12]),dtype=np.float32)
            return [(*(np.asarray(center)+s*(x_axis*(w*.5-.46)+z_axis*(d*.5+.59))),phase) for s in (-1,1)]
    return [(*tip,phase)]
