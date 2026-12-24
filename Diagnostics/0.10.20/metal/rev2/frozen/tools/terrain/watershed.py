"""Survey 121. Metric splines, longitudinal water profiles and glacial relief."""
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.ndimage import gaussian_filter as blur, map_coordinates, distance_transform_edt
from scipy.spatial import cKDTree

def ease(a,b,t):
    k=np.clip((t-a)/(b-a),0.,1.)
    return k*k*(3.-2.*k)

def curve(nodes,step):
    p=np.asarray(nodes,dtype=float)
    u=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
    spline=CubicSpline(u,p,bc_type='natural')
    s=np.linspace(0,u[-1],int(u[-1]/step)+1)
    q=spline(s)
    arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(q,axis=0),axis=1))]
    vec=spline(s,1)
    vec/=np.linalg.norm(vec,axis=1)[:,None]
    return q,vec,arc,np.interp(u,s,arc)

# Strike follows each massif, not the boundary of the drawn selection.
# Secondary, shorter thrusts on the foreland side form saddles and spurs.
strikes=[
 [(-11500,6200),(-12900,2750),(-12400,-2400),(-13000,-6600),(-12100,-11200),(-8450,-14900),(-3200,-16100)],
 [(-16100,2400),(-15300,-3200),(-15800,-6800),(-13500,-12600),(-9200,-16900)],
 [(-11450,-12600),(-5200,-13900),(-2350,-11900),(-880,-9550),(1530,-8270)],
 [(-9700,7630),(-8760,8860),(-4760,9370),(-2170,8680),(-1350,7960)],
 [(2120,-9100),(4860,-11000),(7650,-12240),(12300,-11650),(15100,-9820)],
 [(3440,-12640),(7600,-14880),(10900,-14600),(13500,-12840)],
 [(11400,-5300),(11900,-3640),(10230,-2050),(8260,-850),(7180,-310)],
 [(13800,-4450),(14600,-2880),(12250,-380),(9420,1020)],
 [(2780,7990),(5600,5410),(9640,4330),(13780,3200),(17170,1600)],
 [(7700,2830),(11400,1620),(15500,1070)],
 [(19100,4070),(18000,7800),(19880,12570),(19200,16800),(16260,21080),(13400,22280)],
 [(21200,8360),(22300,13240),(21420,16850),(18700,20260)],
 [(1750,10960),(3370,13460),(2540,16430),(4500,18080),(7350,18440)]
]
def fold(h,src,x,z,d,hills,spurs,grain,dist,groups):
    # Elliptical regional support prevents a contour tracing the Studio strokes.
    ref=blur(hills,22)
    foreland=np.zeros_like(h)
    for k,nodes in enumerate(strikes):
        q,vec,arc,_=curve(nodes,24.)
        sx,sz=q.min(0)-3000
        ex,ez=q.max(0)+3000
        b=np.s_[int((sz+24576)//16):int((ez+24576)//16),int((sx+24576)//16):int((ex+24576)//16)]
        b=tuple(slice(max(0,s.start),min(3073,s.stop)) for s in b)
        u,v=np.broadcast_arrays(x[:,b[1]],z[b[0],:])
        gx,gy=grain[b],spurs[b]
        uv=np.stack([u+143*gy+28*gx,v+91*gy-23*gx],axis=-1)
        r,idx=cKDTree(q).query(uv)
        length=arc[idx]
        side=((uv-q[idx])*vec[idx][:, :, ::-1]*[-1,1]).sum(2)
        w=960+410*np.cos(.0009*length+k*3)+220*gy
        flank=r/(np.clip(w,740,1690)*(.99+.27*np.tanh(side/270)))
        ridge=(1-ease(0,1.6,flank))*.57+.43*np.exp(-flank*3.4)
        # Longitudinal saddles, secondary strike, alternating fractured beds.
        ribs=abs(np.sin(.006*side+.0027*length+gx*.4))
        relief=0.79+.093*np.sin(length*.0022+k)+.056*gy+.033*gx-.078*ribs
        fade=ease(0,1280,np.minimum(length,arc[-1]-length))
        i=0 if k<4 else 1 if k<8 else 2
        upper=src[groups[i]].max()*.70
        low=1.20*np.maximum(ref[b],hills[b])
        # Use the softened 70% envelope, leaving room for the rock texture.
        cap=min(upper,0.70*min(src[m].max() for m in groups))
        crest=np.clip(cap*relief*(.86 if k in (1,5,7,9,11) else 1.03),low,cap)
        assert (crest>=low-.001).all() and (crest<=upper+.001).all()
        form=(crest-hills[b])*ridge*fade
        foreland[b]=np.maximum(foreland[b],form)
    # Fracture underlying peaks along oblique glacial aretes. At summits the
    # crest stays within the surveyed skyline; faces on either side erode.
    a=x*.0066-z*.0025+.67*spurs+.23*grain
    b=z*.0088+x*.0031+.55*grain
    strata=np.abs(np.sin(a+.33*np.sin(b)))**.6
    joint=np.abs(np.sin(b+.37*np.sin(1.5*a)))**.72
    teeth=1.16-strata-.57*joint
    damp=ease(130,550,dist)*ease(80,450,src)
    upland=ease(-3950,330,blur(d,23))
    floor=ref+upland*(480+66*spurs+24*grain)
    slope=np.maximum(floor,hills+foreland)
    skirt=blur(np.maximum(0,src)*ease(-320,910,d),36)
    apron=np.maximum(slope,skirt*.84)
    # Inner summits keep their volume. Only the saddle band is graded.
    original=src+teeth*(49+94*ease(1050,2100,src))
    for group in groups:
        summit=src[group].max()
        original[group]=np.minimum(original[group],summit-.4*(summit-src[group]))
        original[group & (src==summit)]=summit
    new=apron+(original-apron)*ease(-850,720,blur(d,10))
    new+=ease(280,540,d)*(original-new)
    # Roll towards the ceiling instead of clipping a flat table through a ridge.
    cap=.70*min(src[m].max() for m in groups)
    roll=cap-230+230*np.tanh(np.maximum(0,new-cap+230)/230)
    new=np.minimum(new,roll+ease(0,385,d)*1800)
    new=np.maximum(new,ref*.8)
    # Extend long ridges beyond the edge of the protected zone where
    # there is room on dry ground, preserving the tidal and riparian margins.
    influence=np.maximum(ease(-5450,-2950,d),ease(15,235,foreland))
    h[:]=h+(new-h)*damp*influence
    print("Folded relief",len(strikes),"crests")

# World anchors back-projected from the 1440x810 valley overlook. The two
# headwaters terminate in the same broad depression. Coordinates run downhill.
EAST=[(9712,-6112),(9664,-5808),(9410,-5540),(9310,-5160),(9136,-4850),
      (8980,-4580),(8900,-4180),(8650,-3870),(8500,-3530),(8200,-3260),
      (7990,-2990),(7740,-2870),(7520,-2810),(7300,-2640),(7040,-2480),
      (6740,-2350),(6490,-2300),(6260,-2030),(6010,-1860),(5730,-1740),
      (5510,-1760),(5280,-1860)]
WEST=[(5312,-8032),(5230,-7760),(5104,-7490),(5050,-7200),(5000,-6816),
      (5104,-6440),(5310,-6120),(5450,-5810),(5540,-5390),(5632,-5024),
      (5660,-4620),(5670,-4380),(5615,-4032),(5660,-3690),(5510,-3350),
      (5530,-3030),(5380,-2660),(5380,-2320),(5280,-1860)]
OUT=[(5280,-1860),(5050,-1810),(4840,-1890),(4600,-1820),(4390,-1825),
     (4220,-1940),(4120,-2110),(4060,-2320),(4000,-2512)]
# Altitude plateaus define lakes. Drops are clustered around three distinct
# knickpoints, keeping broken rapids on either side of the hanging valley.
ROUTES=[(EAST,[(0,1264),(3,1264),(4,1246),(5,891),(6,858),(8,810),(11,760),(12,713),(15,713),(16,664),(17,592),(19,439),(20,350),(21,350)],5,49),
        (WEST,[(0,1550),(1,1472),(2,1415),(3,841),(4,808),(6,753),(8,681),(10,681),(11,664),(12,490),(13,467),(16,399),(17,350),(18,350)],3,34),
        (OUT,[(0,350),(2,350),(3,272),(4,203),(6,74),(7,0),(8,0)],0,82)]

def carve(h,water,x,z,grain,spurs,wet,src,root):
    win=np.s_[970:1520,1728:2200]
    u,v=np.broadcast_arrays(x[:,win[1]],z[win[0],:])
    points=np.stack([u,v],axis=-1)
    bed=h[win]
    basin=water[win]
    grains=grain[win]
    soil=spurs[win]
    # Start from a smooth, unincised piedmont. No old stage or lips survive.
    area=ease(3650,4750,u)*(1-ease(9400,11100,u))*ease(-8800,-7200,v)*(1-ease(-750,0,v))
    bed[:]+=area*(blur(bed,10)-bed)*ease(30,130,bed)*(1-ease(1150,1860,bed))
    stage=np.zeros_like(bed)
    terrain=np.full_like(bed,np.inf)
    current=np.zeros((*bed.shape,4),'f')
    support=np.zeros_like(bed)
    flow=np.zeros_like(bed)
    paths=[]
    for branch,(nodes,profile,drop,width) in enumerate(ROUTES):
        q,vec,s,t=curve(nodes,3)
        r,k=cKDTree(q).query(points)
        off=points-q[k]
        along=(off*vec[k]).sum(2)+s[k]
        lateral=(off[...,1]*vec[k][...,0]-off[...,0]*vec[k][...,1])
        # Extend each spill level beyond the last widened bank. A dry
        # two-triangle apron keeps interpolation from tilting the shoreline.
        knots=t[[i for i,y in profile]].copy()
        shelf=([12,15,20],[8,10,17],[2])[branch]
        for i,(idx,y) in enumerate(profile):
            if idx in shelf:
                knots[i]+=64. if y==profile[i-1][1] else -64.
        f=PchipInterpolator(knots,[y for i,y in profile])
        # Vertical faces centred on each fall, with short terraces between.
        level=f(along.clip(0,s[-1]))
        mist=0.*level
        for lip in ([drop] if branch==0 else [3,12] if branch==1 else []):
            lo,hi=t[lip-1],t[lip]
            mid=(lo+hi)*.5
            dist=along-mid
            a,b=f(lo),f(hi)
            shift=8*np.sin(.082*lateral)+3*np.cos(lateral*.13)
            pos=dist+shift
            ledge=.17*ease(-103,-41,pos)+.62*ease(-35,25,pos)+.21*ease(25,95,pos)
            level=np.where((along>=lo)&(along<=hi),a+(b-a)*ledge,level)
            mist=np.maximum(mist,np.exp(-((pos-61)/82)**2))
            print('drop',branch,lip,q[np.argmin(abs(s-mid))].round(),int(a),int(b))
        broaden=np.zeros_like(level)
        for start,end,gain in ([(12,15,127),(20,21,105)] if branch==0 else
                               [(8,10,124),(17,18,102)] if branch==1 else [(0,2,120)]):
            center=(t[start]+t[end])/2
            broaden+=gain*(1-ease(.1,1.0,abs(along-center)/((t[end]-t[start])*.53)))
        # A two-cell minimum half-width keeps the channel open at bends.
        # Retain the original flooded bays and narrow only the running water.
        lake_width=(72.,48.,82.)[branch]
        span=width+(lake_width-width)*ease(0,68,broaden)
        radius=np.maximum(30.,span*(.68+.42*k/len(s)+.13*np.sin(along*.012)+.07*grains))+broaden*(1+.12*grains)
        if branch==1:
            radius+=113*(1-ease(10,255,abs(along)))
        # Merge the three terminal bowls into a single irregular lake.
        junc=np.hypot((u-5250+.20*(v+1870))/1.66,v+1870)
        if branch!=1:
            radius+=np.maximum(0,63-abs(lateral)*.13)*(1-ease(65,212,broaden))*ease(50,125,broaden)
        radius+=ease(22,75,broaden)*np.clip(15*grains+17*soil+10*np.sin(along*.029+soil),-38,44)
        margin=np.minimum(r-radius,junc-151-12*grains+10*soil)
        level=np.where(junc<228,350.,level)
        broaden=np.maximum(broaden,120*(1-ease(62,182,junc)))
        # Avoid extending 350 m stage from far-off branches beyond the junction.
        margin=margin+ease(153,205,junc)*(r-radius-margin)
        above=np.maximum(margin,0)
        depth=11+broaden*.24+7*mist
        # A U-shaped valley with buried water support, not a wall extruded
        # from the stage. Extend the flanks laterally across the old shelf.
        bench=blur(level,7)+33+15*grains
        bank=level+above*(.38+.16*grains)+11*ease(5,72,above)
        wall=np.maximum(level+12,bench+above*(.56+.12*soil+.08*grains))
        channel=level-depth*(1-ease(-34,1,margin))
        channel+=bank-level
        # Rocky ribs separate narrow cascades without blocking the thalweg.
        for lip in ([5] if branch==0 else [3,12] if branch==1 else []):
            a=(t[lip]+t[lip-1])*.5
            delta=along-a
            for side in [-1,1]:
                rib=side*(lake_width*(.45+.12*np.sin(.019*delta+lip+side)))
                spur=np.exp(-((lateral-rib)/10.5)**2)
                channel+=spur*(17+10*np.sin(.022*delta+side))*(1-ease(25,140,abs(delta)))

        channel+=(wall-channel)*ease(15,158,above)
        scar=(1-ease(145,685,above))*ease(-480,0,along)*(1-ease(s[-1],s[-1]+400,along))
        if branch==1:
            scar=np.maximum(scar,1-ease(0,350,margin))
        else:
            scar=np.maximum(scar,1-ease(32,160,margin))
        terrain=np.minimum(terrain,bed+scar*(channel-bed))
        # Shallow banks can be raised where a stream crosses a low saddle.
        pedestal=(level+18)*(1-ease(50,1390,above))
        support=np.maximum(support,pedestal)
        score=1-ease(-40,84,margin)
        take=(score>flow)&(margin<68)
        stage[take]=level[take]
        current[take,:2]=vec[k[take]]
        current[take,2]=(1-.94*ease(5,83,broaden[take]))*ease(0,26,level[take])
        current[take,3]=mist[take]
        flow[take]=score[take]

        if branch==0:
            ch=np.full_like(bed,np.inf)
            near=np.full_like(bed,np.inf)
        keep=margin<near
        ch[keep]=channel[keep]
        near=np.minimum(near,margin)
        paths.append(q.astype('<f4'))
    ground=np.maximum(terrain,blur(support,9))
    ground+=(ch-ground)*(1-ease(24,182,near))
    lake=1-ease(75,162,junc+5*grains)
    ground+=(310+3*grains-ground)*lake
    stage[junc<228]=350
    # No downhill advection across the surface of the three lakes.
    still=np.isin(stage,[350.,681.,713.])
    current[still,2:]=0
    oldwet=wet[win] | ((src[win]<0)&(u<4320))
    # Restore the source lake's original perimeter away from the new outlet.
    collar=ease(0,200,distance_transform_edt(~oldwet)*16)
    factor=np.maximum(collar,1-ease(20,90,near))
    factor*=ease(3600,4020,u)*(1-ease(10000,10600,u))*ease(-9056,-8450,v)*(1-ease(-470,-256,v))
    bed[:]+=factor*(ground-bed)
    bed[oldwet]=src[win][oldwet]
    draw=(flow>0)&~oldwet
    basin[draw]=stage[draw]
    hidden=(~draw)&~oldwet&(basin>0)
    basin[hidden]=np.minimum(basin[hidden],np.maximum(0,bed[hidden]-8))
    current[~draw]=0
    np.rint(current*127).astype('i1').tofile(root/'reaches.bin')
    with (root/'river-paths.bin').open('wb') as out:
        for path in paths:
            np.array([len(path)],'<u4').tofile(out)
            path.tofile(out)
