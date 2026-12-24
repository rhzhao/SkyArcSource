"""Arc 07 tail artwork. Coordinates in the game's local mesh space."""
import math


def remove_legacy_trim():
    """Migrate the two original Blender objects once. Preserve the paint, split
    normals and leave both fins and the original tailplane shells intact."""
    import bpy, bmesh, numpy as np
    for name in ('Airframe', 'Trim'):
        obj = bpy.data.objects[name]
        if obj.get('arc_swept_deck'):
            continue
        me = obj.data
        pos = np.empty((len(me.vertices), 3), 'f')
        me.vertices.foreach_get('co', pos.ravel())
        x, y, z = abs(pos[:,0]), pos[:,2], -pos[:,1]
        if name == 'Airframe':
            # Trace the original two islands across paint seams, without
            # actually welding any vertices on the editable model.
            tri = np.empty((len(me.polygons), 3), 'i')
            me.loops.foreach_get('vertex_index', tri.ravel())
            labels = np.unique(pos.round(5), axis=0, return_inverse=True)[1].ravel()
            while True:
                e = labels[tri]
                roots = np.arange(len(pos))
                np.minimum.at(roots, e, e.min(1)[:,None])
                for _ in range(12):
                    roots = roots[roots]
                update = roots[labels]
                if np.array_equal(update, labels):
                    break
                labels = update
            finish = np.empty(len(pos),'f')
            me.attributes['finish'].data.foreach_get('value',finish)
            old = np.unique(labels[(z>6.49) & (finish==5) & (x>.5)])
            assert len(old)==2, old
            tabs = (np.bincount(labels)[labels]==4) & (x<1.89) & (z>5.57) & (z<6.82)
            assert tabs.sum()==128, tabs.sum()
            spine = np.unique(labels[(z>6.5) & (x<.04)])
            assert len(spine)==1
            remove = (np.isin(labels, old) & (z>4.98)) | tabs | ((labels==spine[0]) & (z>6.14))
        else:
            remove = (x<1.97) & (abs(y)<.84) & (z>5.30)
        # Nothing from the retired rings should remain as loose faces.
        assert remove.sum()>1000
        normals = np.empty((len(me.loops),3),'f')
        me.corner_normals.foreach_get('vector',normals.ravel())
        me.attributes.new('original_loop','INT','CORNER').data.foreach_set(
            'value',np.arange(len(me.loops),dtype='i'))
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm,geom=[v for v in bm.verts if remove[v.index]],context='VERTS')
        bm.to_mesh(me)
        bm.free()
        me.update()
        loops = np.empty(len(me.loops),'i')
        me.attributes['original_loop'].data.foreach_get('value',loops)
        me.attributes.remove(me.attributes['original_loop'])
        me.normals_split_custom_set(normals[loops])
        me.update()
        obj['arc_swept_deck'] = True
        print(name,'retired',remove.sum(),'vertices, retained',len(me.polygons),'faces')



def fit_tail_roots():
    """Keep the moving shells outboard of the cheek pieces, including at
    the two lower mesh resolutions. Preserve faces and their paint seams."""
    import bpy, numpy as np, runpy
    from pathlib import Path
    ob = bpy.data.objects['Airframe']
    if ob.get('arc_root_cut'):
        return
    me=ob.data
    co=np.empty((len(me.vertices),3),'f')
    me.vertices.foreach_get('co',co.ravel())
    v=np.zeros((len(co),11),'f')
    v[:,:3]=co[:,[0,2,1]]
    v[:,2]*=-1
    tri=np.empty((len(me.polygons),3),'i')
    me.loops.foreach_get('vertex_index',tri.ravel())
    tag=runpy.run_path(str(Path(__file__).with_name('stabilators.py')))['tag']
    tag(v,tri)
    moving=v[:,10]==15
    x=np.abs(co[moving,0])
    # Start underneath the shoulder, leave the outer sweep untouched.
    t=np.clip((-co[moving,1]-3.8)/1.82,0.,1.)
    limit=1.12+.638*t*t*(3-2*t)
    w=np.clip((2.93-x)/(2.93-1.12),0,1)
    co[moving,0]=np.sign(co[moving,0])*np.maximum(x+(limit-1.12)*w,limit+.06*(x-1.10))
    me.vertices.foreach_set('co',co.ravel())
    me.update()
    ob['arc_root_cut']=True


def build_side(side, mat, add):
    """A loft from the painted shoulder to two folded sheets. Keep the
    outline, recessed throat and panel breaks in the actual game mesh."""
    def finish(name, rgb, channel=2):
        return mat('Afterdeck · '+name, rgb, channel)
    paint = finish('Pearl', (.72,.767,.81), 1)
    edge = finish('Pewter', (.434,.455,.478))
    sand = finish('Champagne', (.37,.337,.302))
    light = finish('Satin', (.458,.474,.482))
    steel = finish('Alloy', (.37,.395,.405))
    smoke = finish('Gunmetal', (.286,.3,.32))
    lip = finish('Wear', (.71,.692,.662))
    shadow = finish('Joint', (.05,.051,.059))
    lining = finish('Interior', (.192,.182,.179), 12)
    ceramic = finish('Ash', (.326,.31,.289), 12)
    inset = finish('Deep shade', (.043,.039,.04), 9)

    # Span keys include both corners of the offset lightning-bolt cut.
    keys = [-1,-.96,-.9,-.8,-.72,-.63,-.51,-.37,-.22,0,
            .22,.37,.51,.63,.72,.8,.9,.96,1]
    def band(label, part, material, a, b, flip=False, soft=False):
        assert len(a)==len(b)
        k=len(a)
        faces=[(i,i+1,k+i+1,k+i) for i in range(k-1)]
        if flip:
            faces=[f[::-1] for f in faces]
        add('Afterdeck · '+label,part,material,a+b,faces,soft)

    def sidewall(row1,row2,m,part,outer):
        # Caps use the actual ends of the top and belly contours.
        idx = -1 if outer else 0
        band('Cheek',part,m,[row1[-1][idx],row1[1][idx]],
             [row2[-1][idx],row2[1][idx]],outer!=(side>0))

    def join(u):
        a=abs(u)
        return 6.238-.565*a+.278*min(1,max(0,(a-.51)/.12))
    def crown(u):
        a=abs(u)
        return .703-.16*a-.156*a*a-.076*max(0,(a-.80)/.20)

    def point(x,y,z,h):
        # Lower sheet sits back under the upper one. The soft step ensures
        # the corner returns stay flush at the painted shoulder.
        t=min(1.,max(0.,(z-6.46)/.72)) if h<0 else 0.
        return (side*x,h*y*(1-.093*t),z-.163*t)

    def row(fn):
        return {h:[point(*fn(u),h) for u in keys] for h in (-1,1)}

    def contour(a,b,m,label,part=14,smooth=False,sides=True):
        for h in (-1,1):
            band(label,part,m,a[h],b[h],h==side,smooth)
        if sides:
            for outer in (True,False):
                sidewall(a,b,m,part,outer)

    def fairing(u,t):
        # The first station tucks into the old paint. The sides flatten
        # gradually while the crowns meet the swept cut at different depths.
        w=t*t*(2-t)
        x0=1.021+.918*u
        y0=.806*math.sqrt(1-u*u)+.016*(u**12)
        x1=.925+.782*u
        return (x0+(x1-x0)*w,
                y0*(1-w)+crown(u)*w-.031*t*(1-t)*(1-u*u),
                4.90+(join(u)-4.90)*t)
    last=row(lambda u:fairing(u,0))
    for t in (.22,.45,.72,.93,1):
        nxt=row(lambda u:fairing(u,t))
        contour(last,nxt,paint,'Shoulder',smooth=True)
        last=nxt

    # Use narrow, physically recessed seams rather than painting parallel
    # stripes onto the metal. Each inlay has its own swept silhouette.
    def seam(u,dz,fall):
        return (.925+(.782-.069*dz)*u,crown(u)-fall,
                join(u)+dz*(1+.46*abs(u)))
    for dz,fall,m,title in [
            (.014,.013,edge,'Rolled edge'),(.037,.021,shadow,'Scribe'),
            (.048,.011,sand,'Inlay'),(.16,.037,sand,'Inlay'),
            (.181,.052,shadow,'Scribe'),(.206,.054,steel,'Overlap')]:
        nxt=row(lambda u:seam(u,dz,fall))
        contour(last,nxt,m,title,smooth=True)
        last=nxt

    # Continuous low crowns break into broad diagonal planes. The trailing
    # edge peaks aft at the centre of each opening, not at its corners.
    start = last
    def fold(u, t):
        a=abs(u)
        x0,y0,z0=seam(u,.206,.054)
        x1=.925+.71*u
        y1=.342-.089*a+.006*a*a
        z1=7.246-.441*a-.045*min(1,a/.22)
        return (x0+(x1-x0)*t,
                y0+(y1-y0)*t+.067*math.sin(t*math.pi)*(1.-a),
                z0+(z1-z0)*t)
    # The second seam dives into the centre crease. The wider central
    # facet picks up the sky, while the side returns reflect the ground.
    for t,m in [(.08,smoke),(.25,steel),(.278,shadow),(.44,light),
                (.67,light),(.865,steel),(.890,edge),(1.,steel)]:
        def panel(u):
            shift=.23*abs(u) if .20<t<.38 else (.105*abs(u) if .38<t<.74 else 0.)
            return fold(u,t+shift)
        nxt=row(panel)
        contour(last,nxt,m,'Folded skin',9,False,False)
        last=nxt
    def rim(u,dy,dz):
        x,y,z=fold(u,1)
        return x,y-dy,z+dz
    for dy,dz,m in [(.012,.018,lip),(.046,.014,smoke),(.059,-.018,shadow)]:
        nxt=row(lambda u:rim(u,dy,dz))
        contour(last,nxt,m,'Fold return',9,False,False)
        last=nxt
    for t,m in [(.105,ceramic),(.31,lining),(.38,ceramic),(.75,lining),(1.,lining)]:
        def inside(u):
            x,y,z=rim(u,.059,-.018)
            return x,y*(1-t)+.245*t,z*(1-t)+6.37*t
        nxt=row(inside)
        contour(last,nxt,m,'Lining',9,False,False)
        last=nxt
    band('Recess',9,inset,last[-1],last[1],side<0)
    # Small reflected highlights remain visible deep in the dark interior.
    for h in (-1,1):
        a=[(side*(.925+u*.71),h*(.137+.037*u*u),6.49) for u in keys]
        b=[(x,y+h*.027,z+.038) for x,y,z in a]
        band('Inner ledge',9,ceramic,a,b,side!=h,True)

    # The two recessed rails are separated by a dark step. A few short
    # returns catch light at the centre when seen straight from behind.
    for h in (-1,1):
        for t in (0.,.039):
            a=[(side*(.925+u*.435),h*(.115+t+.01*u*u),6.585-.107*u*u) for u in keys]
            b=[(x,y+h*.016,z+.033) for x,y,z in a]
            band('Cavity shelf',9,ceramic,a,b,side==h,True)
    # Slender side pieces end ahead of the upper and lower folds. Their
    # bevels turn inward and leave the ends of the two sheets exposed.
    for outer in (False,True):
        k=1 if outer else -1
        def flank(x,y,z):
            return [point(.925+k*x,y,z,h) for h in (-1,1)]
        prev=[start[h][-1 if outer else 0] for h in (-1,1)]
        for x,y,z,m in [(.764,.304,6.51,smoke),(.75,.23,6.771,steel),
                            (.713,.215,6.819,edge),(.696,.21,6.78,smoke),
                            (.69,.262,6.37,lining)]:
            nxt=flank(x,y,z)
            band('End plate',9,m,prev,nxt,outer!=(side>0))
            for h in (-1,1):
                p=prev[(h+1)//2]
                q=nxt[(h+1)//2]
                band('End flange',9,smoke,[p,q],
                     [(side*(.925+k*.659),h*(abs(y)+.055),z) for _,y,z in (p,q)],
                     h==side*k)
            prev=nxt

    # Short diagonal returns expose the darker side plates. A second thin
    # chamfer catches highlights on the outside silhouette of each jaw.
    for k in (-1,1):
        for h in (-1,1):
            prev=None
            for zz,x,w,y in [(6.237,.767,.058,.328),(6.57,.742,.078,.292),
                             (6.855,.717,.098,.212),(7.021,.70,.093,.176),
                             (7.046,.714,.079,.161)]:
                pts=[point(.925+k*(x+u*w),y-d,zz,h)
                     for u,d in [(0.,.09),(.06,.024),(.3,0.),(1.,.035),(1.,y)]]
                if prev:
                    for i,m in enumerate((smoke,lip,steel,edge)):
                        band('Cheek rails',9,m,prev[i:i+2],pts[i:i+2],h==side*k)
                prev=pts
            band('Rail cap',9,smoke,prev[:2],prev[4:2:-1],h==side*k)
            add('Afterdeck · Rail cap',9,edge,prev[1:4],[(0,1,2)])

    # Taper the painted shoulders into the plane of the flying surfaces.
    # The sloping return fills the gap around the moving root.
    for h in (-1,1):
        prev=None
        for z,x,y,d in [(5.04,1.92,.21,.028),(5.45,1.942,.348,.104),
                        (5.94,1.975,.363,.143),(6.24,1.974,.343,.137),
                        (6.66,1.957,.28,.112),(6.89,1.938,.176,.071),
                        (6.99,1.804,.08,.047)]:
            pts=[(side*1.661,h*y,z),(side*(x-.065),h*d,z),
                 (side*x,0.,z)]
            if prev:
                band('Root fairing',14,paint if z<6.66 else edge,prev,pts,h==side)
            prev=pts
        add('Afterdeck · Root bevel',14,smoke,prev+[(side*1.652,0.,z)],[(0,1,2,3)])

    # The centres of both returns lie just in front of the exposed folds.
    # A shallow recess and a lip give the separator a highlight from above.
    for sign in (-1,1):
        stations=[(6.46,.135,.337),(6.61,.12,.287),(6.92,.111,.227),(7.133,.078,.149)]
        prev=None
        for z,w,y in stations:
            pts=[(side*w*.47,sign*y,z),(side*w,sign*(y-.022),z),
                 (side*(w+.015),sign*(y-.048),z)]
            if prev:
                band('Spine highlight',14,lip,prev[:2],pts[:2],sign==side)
                band('Spine reveal',14,smoke,prev[1:],pts[1:],sign==side)
            prev=pts

    # Fill the notch under the old centre stripe, then finish with one
    # slim shared spine. There is no separate bezel around either opening.
    sections=[
        (5.29,.254,.46,.416),(5.86,.224,.431,.406),
        (6.21,.183,.39,.348),(6.39,.169,.372,.307),
        (6.94,.129,.212,.178),(7.115,.096,.144,.12),
        (7.156,.069,.132,.107)]
    for h in (-1,1):
        old=None
        for i,(z,w,y,e) in enumerate(sections):
            pts=[(0,h*y,z),(side*w*.63,h*(y-.012),z),(side*w,h*e,z),
                 (side*w,0,z)]
            if old:
                band('Keel',14,[paint,paint,paint,edge,light,edge,smoke][i],old,pts,h==side)
            old=pts
        pts=[(x,0,z) for x,y,z in old[:3]]
        band('Keel cap',14,smoke,pts,old[:3],h!=side)
