"""Compile survey143 and seven independently selectable Kovik v5 districts.
Set ATLAS_SURVEY to the file written by world::daylight::export_atlas143.
"""
import os
from scipy.ndimage import map_coordinates
from mesh import *
from terrain import ROOT,P
import docks,west,leisure,nora,architecture,parks,transport

dest=ROOT/'graphics/assets/atlas145'
dest.mkdir(exist_ok=True)
orig=np.fromfile(BASE/'modern','<f4').reshape(3073,3073)
height=orig.copy()
grade=np.fromfile(OUT/'grade.f32','<f4').reshape(322,292,2)
np.copyto(height[1190:1512,1540:1832],grade[:,:,0],where=np.isfinite(grade[:,:,0]))
survey=Mesh(height)
district=P['industrialQuarter']
history=P['historic']
lake=G(P['lake'])
fair=G(P['amusement'])
port=P['port']
north=Polygon([(740,-2478),*survey.river,(4000,-5000),(740,-5000)])
houses=[(i,G(h)) for i,h in enumerate(P['ordinaryBuildings']) if h['zone']=='heritage' and survey.north(G(h).centroid)]
# Measured 19.2 m survey deck. Include its pylons, stays and BOTH approaches.
oldroad=LineString([(755,-3010),(767,-2890),(757,-2850),(723,-2800),
    (684,-2750),(650,-2700),(633,-2650),(632,-2573),(631,-2310),
    (629,-2220),(635,-2100),(652,-2050),(697,-2000),(793,-1950),
    (895,-1920),(969,-1898),(1009,-1850),(1048,-1800),(1100,-1740)])
north_ramp=oldroad.buffer(33).intersection(sh.box(530,-3008,820,-2573.4))
bridge=transport.west_alignment()
# The broad southern greenway connects the footpath to the riverbank.
greenway=sh.union_all([lake.buffer(74),G(P['paths'][7]).buffer(51),
    Polygon([(2340,-2860),(2880,-2990),(3005,-2720),(2760,-2540),(2375,-2445)])])
greenway=greenway.difference(sh.union_all([fair,G(P['sports']),G(P['river']).buffer(11),G(P['oldTown'])]))
regions=[
 sh.union_all([G(port),G(port['cruise']),G(port['railYard']),*[G(b['ship']) for b in P['berths']]]).buffer(6).union(north_ramp),
 G(district).buffer(3),G(P['sports']).buffer(4),greenway,fair.buffer(5),
 sh.union_all([G(P['oldTown']).intersection(north),G(history['wall']['reserve']),G(history['castle']),G(history['lookout']),*[g for i,g in houses],*[G(b).buffer(25) for b in P['bridges'][:2]]]).buffer(7).difference(fair),
 bridge.buffer(26).union(oldroad.buffer(33))]
zones=np.zeros((1280,1280),'u1')
for i,area in enumerate(regions):
    sh.prepare(area)
    zones[sh.contains_xy(area,np.arange(-510,4608,4)[None,:],np.arange(-5630,-512,4)[:,None])]|=1<<i
if __name__=='__main__':zones.tofile(dest/'zones.bin')

def module(i):
    m=Mesh(height)
    roads=[]
    if i in (0,1,5):
        for o in P['roads']:
            if o['name']=='西渡大桥':continue
            for line in parts(G(o).intersection(regions[i])):
                if line.length>2: roads.append(o|{'geometry':sh.geometry.mapping(line)})
    if i==0:
        docks.build(m,P)
        for obj in P['railway']['yard']:
            for line in parts(G(obj)):transport.tracks(m,transport.frame(m,line,12,6.38),4.4)
    elif i==1:
        for j,obj in enumerate(district['buildings']):west.mill(m,obj,j)
        for j,obj in enumerate(district['chimneys']):west.chimney(m,G(obj),j)
        west.promenade(m,G(district['walk']),P)
    elif i==2:leisure._sports(m,P)
    elif i==3:
        transport.path(m,lake.buffer(18).exterior,5.3,'bfb59d',height=.12,level=21.72)
        planting=parks.Planting(m,P)
        parks.shores(m,P,planting,lake_only=True)
        planting.scatter(greenway.difference(lake.buffer(32)),2200,(6.5,15.5))
    elif i==4:leisure._fair(m,P)
    elif i==5:
        m.nora_roofs=[]
        divide=nora.lots(P)
        for j,g in houses:
            rng=random.Random(23187+j)
            for sub in divide(g):architecture.town(m,sub,rng,True)
        nora.build(m,P)
        west.city_wall(m,P)
        west.castle(m,history['castle'],P)
        west.lookout(m,G(history['lookout']),P)
    elif i==6:
        roads=[o for o in P['roads'] if o['name']=='西渡大桥']
        assert roads
        link=LineString([max([bridge.coords[0],bridge.coords[-1]]),(1100,-1740)])
        roads.append(dict(name='接线',geometry=sh.geometry.mapping(link),roadClass=2))
    for j in {2:[11,12,13],3:[7],4:[2,3],5:[8,18,19]}.get(i,[]): transport.path(m,G(P['paths'][j]),3.4)
    transport.streets(m,P|dict(roads=roads,bridges=P['bridges'][:2] if i==5 else []),local=True)
    print(i,len(roads),m.faces,len(m.trees),len(m.beacons),flush=True)
    assert m.faces>0
    (dest/f'{i+1:02}.lights').write_bytes(np.array(m.beacons,'<f4').tobytes())
    (dest/f'{i+1:02}.z').write_bytes(m.packed())

def port_link():
    # The old bridge lands inside the new cruise terminal. When the user
    # keeps that bridge, turn its last span east around the berth instead.
    m=Mesh(height)
    t=np.linspace(0.,1.,85)[:,None]
    q=np.array([[632.33,-2573.44],[632,-2700],[843,-2578],[866,-2780]])
    line=LineString((1-t)**3*q[0]+3*t*(1-t)**2*q[1]+3*t*t*(1-t)*q[2]+t**3*q[3])
    assert line.distance(G(port['hall']))>13 and line.distance(G(P['berths'][2]['ship']))>15
    rows=transport.frame(m,line,5,lambda x,z,s,total:33.-26.58*s/total)
    transport.deck(m,rows,19.2,posts=44,spacing=5)
    transport.strip(m,rows,-9.6,9.6,'000000',24,road=True)
    (dest/'port-link.z').write_bytes(m.packed())

def base(fused=None, edit=None):
    f=open(os.environ['ATLAS_SURVEY'],'rb')
    def read(n,d):
        return np.fromfile(f,d,int(np.fromfile(f,'<u4',1)[0])*n).reshape(-1,n)
    v,t,s,u,l,r,o,b=[read(n,d)for n,d in [(11,'f'),(1,'I'),(12,'f'),(12,'f'),(4,'f'),(11,'f'),(1,'I'),(4,'f')]]
    assert not f.read()
    t=t.reshape(-1,3);o=o.ravel()
    delta=height-orig
    def flags_for_road(x,z):
        ix,iz=((x+512)//4).astype(int),((z+5632)//4).astype(int)
        ok=(ix>=0)&(ix<1280)&(iz>=0)&(iz<1280)
        flags=np.zeros(len(x),'u1')
        flags[ok]=zones[iz[ok],ix[ok]]
        return flags
    def align(a):
        x,z=a[:,0],a[:,2]
        y=map_coordinates(delta,[z/16+1536,x/16+1536],order=1,mode='nearest')
        # Follow the new port's lower terrace with a continuous cross-section.
        flags=flags_for_road(x,z)
        ribbon=(x>580)&(x<812)&(z<-2573.4)&(z>-2980)&((flags&64)!=0)
        y[ribbon]=np.interp(-z[ribbon],[2573.4,2720,2820,2960,2980],[0,-10,-24,-44,-44.6])
        # The wheel and its reflector survive every combination.
        wheel=(np.abs(x-1929.36)<54)&(np.abs(z+2687.71)<25)
        if a is s or a is u:y[wheel]=0
        a[:,1]+=y
        if a is l:a[:,3]+=y
        if a is s or a is u:flags[wheel]=32 if fused else 0
        return flags
    bits=np.bitwise_or.reduce(align(v)[t],axis=1)
    # Propagate the intersection to every part of an owned site, including its fascia.
    _,rev=np.unique(o,return_inverse=True)
    groups=np.zeros(rev.max()+1,'u1')
    np.bitwise_or.at(groups,rev,bits)
    groups[0]=0
    bits|=groups[rev]
    bits[o==1]=32 if fused else 0
    x,y,z=v[t[:,0],:3].T
    keep=~((v[t[:,0],9]==31)&(x>1300)&(x<3900)&(z>-2900)&(z<-2200))
    arrays=[(a,align(a)) for a in (s,u,l,r,b)]
    if edit is not None:
        edit(v,t,bits,keep,arrays)
    if fused:
        ids,inv=np.unique(t[keep&(bits==0)].ravel(),return_inverse=True)
        buf=bytearray()
        for data in (v[ids],inv.astype('<u4'),*[a[tags==0] for a,tags in arrays]):
            buf.extend(struct.pack('<I',len(data)))
            buf.extend(data.tobytes())
        fused.write_bytes(zlib.compress(buf,4))
        return
    keys=np.unique(np.concatenate([bits,*[tags for a,tags in arrays]]))
    buf=bytearray(struct.pack('<I',len(keys)))
    for k in keys:
        ids,inv=np.unique(t[keep&(bits==k)].ravel(),return_inverse=True)
        buf.extend(struct.pack('<I',k))
        for a in (v[ids],inv.astype('<u4'),*[a[tags==k] for a,tags in arrays]):
            buf.extend(struct.pack('<I',len(a)))
            buf.extend(a.tobytes())
        print('survey',k,len(ids),flush=True)
    (dest/'base.z').write_bytes(zlib.compress(buf,3))

if __name__=='__main__':
    port_link()
    for i in range(7):module(i)
    base()
