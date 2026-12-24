"""Metre-scale facade sections in the local frame of each district wall.

Horizontal profiles run across a whole elevation and fins span a whole tier.
The glass is individual per opening. Keep quads for the catalogue's subset
indexing and preserve the original footprints, setbacks and bridge openings.
"""
from math import pi, sin, cos

ICE, TEAL, SMOKE, BRONZE, PEARL, ALLOY, COPPER, SLATE, RECESS, TIMBER, STONE, CONCRETE, BRICK, ROOF, LEAF, LOUVER = range(16)

# Module pitch, glazing, exposed metal, spandrel and pier face width.
STYLES = {
    'gateway': (3.76, SMOKE, COPPER, STONE, .13),
    'beacon': (3.08, SMOKE, COPPER, RECESS, .76),
    'sail': (2.54, ICE, PEARL, ALLOY, .13),
    'observation': (2.05, ICE, COPPER, SLATE, .11),
    'spiral': (2.34, TEAL, ALLOY, SLATE, .12),
    'wheel': (1.52, ICE, PEARL, SLATE, .11),
    'stadium': (2.22, TEAL, PEARL, ALLOY, .19),
    'University cloister': (3.55, SMOKE, STONE, BRICK, .69),
    'Old port clock': (3.0, BRONZE, STONE, BRICK, .55),
    'Botanical glasshouse': (1.58, TEAL, PEARL, ALLOY, .085),
    'Old exchange': (3.42, SMOKE, COPPER, STONE, .65),
    'Lagoon hotel': (3.64, ICE, PEARL, STONE, .32),
    'Fish market': (3.16, TEAL, TIMBER, ROOF, .25),
    'Ferry exchange': (2.75, ICE, ALLOY, SLATE, .14),
    'Tide hall': (1.68, TEAL, COPPER, SLATE, .12),
}
HISTORIC = {'University cloister', 'Old port clock', 'Old exchange'}

def section(site, h):
    # Reference heights come from the shell in city.json, not the bounding
    # box of the compound. Stacked podiums and crowns have independent grids.
    if h < 2.5:
        return [0., h]
    if site == 'gateway' and h > 190:
        return [5.2] + [12.+4*j for j in range(47)] + [h]
    if site == 'stadium':
        # The uppermost screen follows the undulating canopy.
        return [0., 4.8, 9.6, 14.4, h]
    if site in ('Botanical glasshouse','Fish market','Ferry exchange','Old exchange') and h < 13:
        return [0., 5.6, 8.8, h]
    if site == 'beacon':
        count = {18:4,63:16,118:30,47:12,32:8,22:5}[round(h)]
    elif site == 'sail':
        count = 3 if h < 15 else 7
    elif site == 'observation':
        count = 2
    elif site == 'Tide hall':
        count = max(1,round(h/4.6))
    else:
        pitch = {'spiral':3.5,'Lagoon hotel':3.65,'gateway':4.5}.get(site,4.2)
        count = max(1,round(h/pitch))
    return [h*i/count for i in range(count+1)]


def detail_wall(key, index, wall, vertices, faces, slots):
    a,b,c,d,n,w,h,kind = wall
    site = key.split('-',1)[1]
    pitch,glass,trim,apron,post = STYLES[site]
    levels = section(site,h)
    short = h < 2.5
    if site=='gateway' and h>190:
        # Restore the original curtain wall on the shafts only. The
        # recessed crown, twin skybridges and podium retain their own bays.
        pitch,glass,trim,apron,post=2.52,ICE,ALLOY,SLATE,.13
    if short:
        pitch,post = 1.6,.072
    bays = max(1,round(w/pitch))
    dx = w/bays
    post = min(post,dx*.32)
    classic = site in HISTORIC
    tower = site == 'beacon'
    cabin = site == 'wheel'
    # The piers and apron replace glass. Bridges, viewing galleries and
    # the hothouse keep open sightlines, with their own thinner sections.
    hotel = site=='Lagoon hotel'
    pierced = not short and site not in ('observation','wheel','Botanical glasshouse') and h>3
    curtain=site=='gateway' and h>190
    pierced=not curtain and pierced
    if pierced:
        solid = {'gateway':.17,'beacon':.44,'sail':.29,
                 'spiral':.28,'stadium':.32,'Lagoon hotel':.37,
                 'University cloister':.48,'Old port clock':.48,
                 'Old exchange':.42,'Tide hall':.18}.get(site,.31)
        post=dx*solid
        apron={'gateway':STONE,'beacon':STONE,'sail':STONE,
               'spiral':CONCRETE,'Lagoon hotel':STONE,'stadium':CONCRETE,
               'Old port clock':BRICK,'University cloister':BRICK,
               'Fish market':BRICK,'Old exchange':STONE}.get(site,apron)
    cache = {}
    def point(x,y,t):
        k = (x,y,t)
        if k not in cache:
            cache[k] = len(vertices)
            vertices.append(a.lerp(b,x/w).lerp(d.lerp(c,x/w),y/h)+n*t)
        return cache[k]
    def quad(slot,*points):
        faces.append(tuple(point(*p) for p in points))
        assert isinstance(slot,int) and 0<=slot<16,(key,index,slot)
        slots.append(slot)
    def strip(y,z,t,u,mat,left=0.,right=w):
        quad(mat,(left,y,t),(right,y,t),(right,z,u),(left,z,u))
    def plate(y,z,t,mat,left=0.,right=w):
        strip(y,z,t,t,mat,left,right)
    def ledge(y,z,back,front,mat,left=0.,right=w):
        strip(y,y,back,front,RECESS,left,right)
        plate(y,z,front,mat,left,right)
        strip(z,z,front,back,mat,left,right)
    def blade(l,r,y,z,back,front,mat):
        for x,t,u in ((l,back,front),(r,front,back)):
            quad(SLATE,(x,y,t),(x,y,u),(x,z,u),(x,z,t))
        plate(y,z,front,mat,l,r)
    def diagonal(x1,y1,x2,y2,width,t,mat):
        quad(mat,(x1,y1,t),(x1+width,y1,t),(x2+width,y2,t),(x2,y2,t))
    def arch(x,r,y):
        def arc(j,radius):
            angle = j*pi/8
            return (x+radius*cos(angle),y+radius*sin(angle)*.72,.39)
        for j in range(8):
            outer = r + (.24 if j in (3,4) else .15)
            quad(STONE,arc(j,r),arc(j,outer),arc(j+1,outer),arc(j+1,r))

    # Raised fins with return faces cast a dark reveal against the recessed
    # windows. Continuous monumental piers bridge the horizontal joints.
    for j in range(bays+1):
        strong = j%4 == 0 or j in (0,bays)
        width = post*(1.46 if strong and not short else 1.)
        left,right = max(0.,dx*j-width*.5),min(w,dx*j+width*.5)
        mat = STONE if tower or classic else trim
        depth = .12 if short else .29 if strong else .17
        if tower or classic:
            depth = .47 if strong else .31
        elif site=='spiral' and strong:
            mat,depth = COPPER,.36
        elif site=='Lagoon hotel' and not short and j%2==0:
            depth = 1.15
        if pierced:
            mat=STONE if tower else apron
            if classic and strong:mat=STONE
            if site=='spiral' and strong:mat=COPPER
            depth=max(.25,depth)
        blade(left,right,levels[0],h,.052,depth,mat)
        if pierced and strong and right-left>.42:
            for x in (left+.085,right-.085):
                plate(levels[0],h,depth+.028,SLATE if classic else trim,x-.047,x+.047)
            for k in (0.,.24):
                ledge(h-.39-k,h-.24-k,depth,depth+.18,STONE if classic else trim,left,right)
        if pierced and (classic or tower):
            plate(levels[0],h,.334 if not strong else .5,STONE,left,left+.102)
            plate(levels[0],h,.334 if not strong else .5,STONE,right-.102,right)
        if tower and strong:
            plate(levels[0],h,depth+.022,COPPER,(left+right)*.5-.075,(left+right)*.5+.075)
        if tower and j<bays and h>30:
            plate(levels[0],h,.104,ALLOY,dx*(j+.5)-.053,dx*(j+.5)+.053)

    for row,(y,z) in enumerate(zip(levels,levels[1:])):
        rise = z-y
        mechanical = site=='gateway' and h>190 and round(z)%40==0
        roof = row==len(levels)-2
        base = .08 if short else .72 if tower or classic else .42
        head = .07 if short else .43 if tower or classic else .27
        if pierced:
            base,head = rise*(.245 if classic or tower else .207),rise*(.185 if classic or tower else .15)
            if site=='gateway' and h<10:base,head=.45,.38
            if hotel:base=rise*.15
        if mechanical:
            head = 1.32
        if site=='Botanical glasshouse':
            base,head = min(base,.18),min(head,.13)
        lo,hi = y+base,z-head
        assert lo < hi and rise>0, (key,index,y,z)
        plate(y,lo,.093,apron)
        plate(hi,z,.098,LOUVER if mechanical else apron if pierced else RECESS)
        if pierced:
            plate(hi,hi+.115,.153,RECESS)
            plate(lo-.21,lo-.11,.16,SLATE)
            if classic or tower:
                ledge(hi+.12,hi+.29,.094,.324,STONE)
            if site=='sail' and row%2==0:
                ledge(y+.12,y+.25,.1,.46,ALLOY)
        # Tier transitions, parapets and shaded viewing decks follow the
        # actual section heights, never a global texture or repeating UV.
        if site!='gateway' and not short and w>3.5:
            top=len(levels)-2
            if tower or classic:
                if roof or row==top//2 and top>=6:
                    ledge(z-.61,z-.34,.12,.68,STONE)
                    ledge(z-.31,z-.09,.16,.83,COPPER if tower else SLATE)
                    for j in range(bays):
                        x=dx*(j+.5)
                        if tower:
                            for side in (-1,1):
                                diagonal(x-.077,hi-.22,x+side*dx*.32-.077,z-.36,.154,.716,COPPER)
                        else:
                            blade(x-.14,x+.14,z-.85,z-.32,.23,.77,STONE)
            elif site in ('sail','spiral','observation','Lagoon hotel','stadium'):
                if roof or row==0 and top>1:
                    ledge(z-.48,z-.2,.11,.97,PEARL)
                    ledge(z-.19,z-.04,.18,1.08,SLATE)
                    if site!='stadium' and w>7:
                        for j in range(0,bays,2):
                            x=dx*(j+.5)
                            blade(x-.087,x+.087,y+.27,z-.45,.18,.84,COPPER if site=='spiral' else ALLOY)
            elif row==0 and w>6:
                ledge(hi-.28,hi-.075,.15,1.14,trim)
                for j in range(bays):
                    x=dx*(j+.5)
                    diagonal(x-.064,hi-.68,x+dx*.28-.064,hi-.12,.128,.89,SLATE)
        if not short:
            ledge(lo-.115,lo,.09,.224,trim)
            if mechanical or roof or site in ('sail','spiral','Lagoon hotel'):
                deep = .75 if mechanical or roof else .44 if site in ('gateway','sail') else .26
                ledge(z-.18,z,.09,deep,trim)
            if mechanical:
                for k in range(4):
                    ledge(hi+.16+.23*k,hi+.224+.23*k,.1,.39,ALLOY)
            if site=='observation' and kind==5:
                strip(lo,lo+1.12,.54,.94,TEAL)
                ledge(lo+1.12,lo+1.21,.86,1.02,COPPER)
            if tower:
                for off in (.16,.365):
                    plate(y+off,y+off+.09,.128,ALLOY)
            if classic:
                plate(hi-.21,hi-.12,.144,TIMBER)
            if site=='Lagoon hotel' and h>=14 and w>=18 and kind==2:
                ledge(y,y+.21,.13,1.38,PEARL)
                plate(y+.21,y+1.04,1.28,STONE)
                for j in range(bays+1):
                    x=j*dx
                    plate(y+1.,y+1.36,1.32,SLATE,x-.06,x+.06)
                plate(y+1.27,y+1.37,1.33,ALLOY)
            if site=='spiral' and row==0 and index//4%3==1:
                # Planted recess at the exposed end of a rotating segment.
                l,r = .12*w,.44*w
                ledge(lo-.24,lo+.18,.135,1.08,STONE,l,r)
                for j in range(8):
                    x = l+j*(r-l)/8
                    top = lo+.57+.12*((j+index)%4)
                    strip(lo+.18,top,1.,.73,LEAF,x,x+(r-l)/8)
                    strip(top,top-.12,.73,.36,LEAF,x,x+(r-l)/8)
        for j in range(bays):
            l,r = dx*j,dx*(j+1)
            # Subtle individual coating/occupancy variation, held fixed as
            # the viewer moves. No procedural window grid over the glass.
            coat = SMOKE if (row*37+j*23+index*11)%19<2 else glass
            # Precisely trim panes to the pier edges rather than hiding
            # opaque glass behind a second skin. Opaque stair cores break
            # up broad elevations, with vents on alternate service levels.
            left=l+.5*post*(1.46 if not short and j%4==0 else 1.)
            right=r-.5*post*(1.46 if not short and ((j+1)%4==0 or j+1==bays) else 1.)
            service=pierced and ((site=='spiral' and .66<(j+.5)/bays<.78)
                    or (hotel and w>30 and abs(j+.5-bays*.5)<1.15))
            if hotel and short and w>10 and j%5!=1:
                plate(lo,hi,.058,STONE if j%5!=3 else CONCRETE,left,right)
            elif service:
                plate(lo,hi,.096,LOUVER if row%3==1 else STONE,left,right)
            else:
                plate(lo,hi,.058,coat,left,right)
            if pierced and (classic or tower):
                ledge(lo-.175,lo+.012,.128,.365,STONE,left-.09,right+.09)
                if classic:
                    x=(left+right)/2
                    plate(lo,hi,.125,TIMBER,x-.058,x+.058)
                    plate(hi-.46,hi-.38,.126,TIMBER,left,right)
                if tower and (j%3==1 or roof):
                    x=(l+r)/2
                    for s in (-1,1):
                        diagonal(x-.06,y+.11,x+.32*s-.06,lo-.2,.12,.201,COPPER)
            if hotel and short and w>10 and j%5==3:
                plate(lo,hi,.129,SLATE,left+.1,left+.23)
            if hotel and not short and kind==2 and w>=18 and (row+j)%4==1:
                ledge(y+.23,y+.81,1.24,1.58,COPPER,left,right)
                strip(y+.81,y+1.19,1.56,1.45,LEAF,left,right)
            if site=='spiral' and pierced and j%5==2:
                for s in (.23,.49,.75):
                    x=left+s*(right-left)
                    plate(lo,hi,.28,COPPER,x-.061,x+.061)
            if classic and row==0 and not short and dx>2.1:
                arch((l+r)*.5,dx*.5-post*.48,hi-dx*.24)
                plate(hi-dx*.39,hi-dx*.39+.105,.146,trim,l,r)
            if site=='stadium' and w>6 and row==0:
                ledge(hi-.4,hi,.13,1.1,(COPPER,PEARL,SLATE)[index//4%3],l,r)
        if site=='stadium' and w>6 and row==2:
            for left in (0.,w-.28):
                diagonal(left,z,w*.5-.14,y,.28,.41,PEARL)
        if site in ('Ferry exchange','Fish market','Botanical glasshouse') and not short and row==0:
            ledge(hi-.31,hi,.1,1.61,trim)
            if site=='Fish market':
                for j in range(bays):
                    plate(hi-.34,hi-.025,1.64,BRICK if j%2 else PEARL,dx*j,dx*(j+1))
        if site=='Tide hall' and w>2 and row==1:
            diagonal(.05,y,w-.21,z,.16,.36,COPPER)
        if cabin:
            plate(lo+.13,lo+.19,.15,COPPER)

    return len(levels)-1,bays
