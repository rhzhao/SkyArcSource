"""Coastal timber dwellings. Keep the original survey's street axis and plot."""
from math import hypot

# Linear paint, from tarred spruce and iron oxide to chalk and grey-green.
SIDING = [
    (.47,.26,.116),(.091,.192,.245),(.64,.61,.51),(.125,.223,.173),
    (.524,.315,.116),(.33,.39,.417),(.287,.064,.044),(.74,.69,.59),
    (.212,.073,.038),(.46,.51,.46),(.23,.293,.325),(.69,.52,.37)]
ZINC = [(.077,.095,.117),(.263,.093,.058),(.19,.226,.246),
        (.105,.139,.13),(.065,.071,.085),(.366,.395,.408)]
IVORY = (.823,.795,.703)
STEEL = (.141,.165,.185)

def flats(h, seed):
    return h > 8 and seed%12 in (0,1,5,8,9)

def axes(body):
    w=hypot(body[1],body[3])
    return w,body[5],hypot(body[7],body[9]),body[1]/w,body[3]/w

def shell(parts,seed):
    out=[m.copy() for m in parts]
    lawn,body,band,left,right,ridge,stack,back,front,post1,post2,door,hood,step=out[:14]
    w,h,d,c,s=axes(body)
    x,y,z=body[10:13]
    def box(u,v,t,a,b,l,col,mode=0):
        return ['native-3',c*a,0,s*a,0,b,0,-s*l,0,c*l,
                x+c*u-s*t,y-h*.5+v,z+s*u+c*t,*col,mode]
    def finish(m,col,mode=0):
        m[13:]=[*col,mode]
    tone=SIDING[(seed>>4)%len(SIDING)]
    roof=ZINC[(seed>>12)%len(ZINC)]
    apt=flats(h,seed)
    for m in (body,back,front):
        finish(m,tone,43+(seed>>10)%2)
    finish(lawn,(.135,.152,.153),38)
    finish(band,IVORY if not apt else STEEL)
    for m in (post1,post2,step):finish(m,IVORY)
    # Trim the posts flush to the underside of the sloping porch canopy.
    for m in (post1,post2):
        m[5]=3.065
        m[11]=y-h*.5+m[5]/2
    finish(door,(.11,.064,.037) if seed&1 else (.038,.086,.103))
    finish(hood,roof,45)
    if apt:
        out=[lawn,body,band,post1,post2,door,hood,step,
             box(0,h+.21,0,w+.36,.24,d+.62,STEEL),
             box(-w*.21,h+.86,-d*.2,w*.29,1.12,d*.26,tone,43),
             box(-w*.21,h+1.48,-d*.2,w*.31,.14,d*.28,roof)]
        for side in (-1,1):
            out.append(box(side*w*.5,h+.46,0,.17,.32,d+.22,IVORY))
            out.append(box(0,h+.46,side*d*.5,w,.32,.17,IVORY))
            # External flues stand clear of the side window bays.
            out.append(box(side*(w*.5+.20),h*.5+1,0,.36,h+1.4,.36,(.52,.55,.56)))
            out.append(box(side*(w*.5+.20),h+1.76,0,.52,.14,.52,STEEL))
    else:
        for m in (left,right):finish(m,roof,45)
        finish(ridge,roof)
        finish(stack,(.217,.102,.076),40)
        out.append(box((stack[10]-x)*c+(stack[12]-z)*s,stack[11]+stack[5]/2-y+h/2+.08,
                       -d*.194,1.48,.17,1.59,STEEL))
        for sign in (-1,1):
            out.append(box(sign*(w*.5+.33),h-.047,0,.21,.215,d+1.15,STEEL))
    # Projected drip edge and upper step. The rear drains sit beside the
    # corner boards, outside the painted shell and within the original lot.
    out.append(box(0,3.012,d*.5+2.22,4.25,.14,.128,STEEL))
    out.append(box(0,.065,d*.5+2.49,2.85,.154,.38,(.27,.272,.268),38))
    for sign in (-1,1):
        out.append(box(sign*(w*.5+.129),h*.5,-d*.5+.43,.142,h,.142,STEEL))
    # Raised fieldstone footing and light-painted corner boards.
    out.append(box(0,.264,0,w+.09,.53,d+.09,(.34,.329,.299),38))
    for side in (-1,1):
        for end in (-1,1):
            out.append(box(side*(w*.5-.042),h*.5,end*(d*.5-.042),.23,h,.23,IVORY))
    return out

def detail(parts,seed,verts,faces,slots):
    body=parts[1]
    w,h,d,c,s=axes(body)
    ox,oy,oz=body[10:13]
    oy-=h/2
    apt=flats(h,seed)
    floors=round(h/3.1)
    storey=(h-.45)/floors
    pane=(seed>>8)%4
    def face(points,slot):
        i=len(verts)
        verts.extend((ox+c*u-s*t,oy+v,oz+s*u+c*t) for u,v,t in points)
        faces.append((i,i+1,i+2,i+3))
        slots.append(slot)
    def panel(u,v,t,a,b,slot):
        face([(u+x*a*.5,v+y*b*.5,t) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],slot)
    def sash(u,v,t,a,b,side):
        def layer(A,B,delta,slot,Y=v):
            face([((u+xx*A*.5)*cx+(t+delta)*nx,Y+yy*B*.5,
                   (u+xx*A*.5)*cz+(t+delta)*nz) for xx,yy in ((-1,-1),(1,-1),(1,1),(-1,1))],slot)
        layer(a+.26,b+.23,.041,4)
        layer(a,b,.078,pane)
        if not side:
            layer(.084,b,.107,4)
            if not apt:layer(a,.083,.114,4,v+.17*b)
    # Separate street and garden elevations, narrower side windows.
    for nx,nz in ((0,1),(1,0),(0,-1),(-1,0)):
        cx,cz=nz,-nx
        span,t=(d,w*.5) if nx else (w,d*.5)
        for j in range(floors):
            for sign in (-1,1):
                balcony=apt and nz==1 and j>0
                a=min(span*.30,3.58) if balcony else min(span*.203,1.94+(seed>>13)%4*.175)
                b=2.22 if balcony else 1.38+(seed>>17)%3*.136
                sash(sign*.298*span,.45+storey*j+(1.16 if balcony else storey*.49),t,a,b,nz!=1)
            if j and nz==1:
                sash(0,.45+storey*(j+.51),t,1.06,1.34,True)
    t=d*.5
    panel(0,1.55,t+.523,1.39,2.46,4)
    panel(0,1.54,t+.55,1.16,2.32,9)
    panel(0,2.08,t+.568,.82,.86,pane)
    panel(.42,1.37,t+.578,.21,.066,5)
    if not apt:
        # Bargeboards on both gables, mirrored over the ridge.
        rise=parts[7][5]
        for end in (-1,1):
            z=end*(t+.59)
            for sign in (-1,1):
                face([(sign*u,h+rise*(1-u*2/w)+v,z) for u,v in
                      ((0,-.107),(w*.5+.38,-.107),(w*.5+.38,.174),(0,.174))],4)
            panel(0,h+rise*.4,end*(t+.192),1.38,rise*.39,4)
            panel(0,h+rise*.4,end*(t+.222),1.14,rise*.31,pane)
    else:
        for sign in (-1,1):
            u=sign*w*.298
            half=min(w*.174,2.43)
            for j in range(1,floors):
                y=.45+j*storey
                face([(u+dx*half,y,t+dz) for dx,dz in ((-1,0),(-1,1.47),(1,1.47),(1,0))],7)
                panel(u,y-.063,t+1.47,2*half,.17,4)
                panel(u,y+.433,t+1.46,2*half,.87,[11,10,6,5][(seed>>6)%4])
                panel(u,y+.676,t+1.50,2*half,.073,7)
                panel(u,y+.93,t+1.47,2*half,.10,4)
                for dx in (-half,half):
                    x=u+dx
                    face([(x,y+dy,t+dz) for dy,dz in ((0,0),(0,1.47),(.93,1.47),(.93,0))],5)
                    face([(x,y+dy,t+dz) for dy,dz in ((0,1.38),(0,1.51),(2.38,.05),(2.27,.05))],4)
