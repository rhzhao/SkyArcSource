"""Grade the approved plan on the 16 m simulation lattice, with no changes outside the city."""
from pathlib import Path
import json
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
import shapely as sh
from shapely.geometry import shape, LineString

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'reports/world143/base'
OUT=ROOT/'maps/02-Kovik-v5'
P=json.loads((OUT/'Kovik-v5.json').read_text())
def G(obj): return shape(obj['geometry'])
def parts(g):
    if g.is_empty: return
    if g.geom_type in ('Polygon','LineString','LinearRing','Point'): yield g
    else:
        for part in g.geoms: yield from parts(part)
def ease(a):
    t=np.clip(a,0,1)
    return t*t*(3.-2.*t)
def river_level(x):
    return 20.85*ease((x-1300)/264)
def sample(a,x,z):
    x,z=x/16+1536,z/16+1536
    i,j=int(x),int(z)
    u,v=x-i,z-j
    if u+v<=1: return float(a[j,i]*(1-u-v)+a[j,i+1]*u+a[j+1,i]*v)
    return float(a[j+1,i+1]*(u+v-1)+a[j+1,i]*(1-u)+a[j,i+1]*(1-v))

def build():
    original=np.fromfile(BASE/'modern','<f4').reshape(3073,3073)
    stage=np.fromfile(BASE/'water','<f4').reshape(3073,3073)
    original=original.astype(float)
    terrain=original.copy()
    # Western peninsula section and irregular east bench from the plan.
    Y,X=np.mgrid[1190:1512,1540:1832]
    x,z=(X-1536)*16,(Y-1536)*16
    section=np.s_[1190:1512,1540:1832]
    h=terrain[section]
    survey=h.copy()
    d=distance_transform_edt(original[1160:1540,1490:1940]>0)[30:352,50:342]
    sw=ease((Y-1204)/19)*ease((1381-Y)/14)*ease((1670-X)/38)*ease((X-1560)/12)*ease((d-.5)/4)
    c=1599+.33*(1340-Y)+3.2*np.sin((Y-1239)/12)
    u=(X-c)/(14+3*np.cos((Y-1248)/13))
    west=21.9+(7.6+2.3*np.cos(Y/9))*np.exp(-u*u)+2*np.sin(Y/12+X/19)
    west-=19*ease((1607-X+1.5*np.sin(Y/8))/19)*ease((Y-1300)/34)
    h-=sw*np.maximum(0,h-np.maximum(5,west))
    v=(X-(1752+.34*(Y-1260)+3*np.cos((Y-1247)/16)))/(76+7*np.sin(Y/17))
    east=22+464*ease(v)**1.35+12*np.sin(Y/11+v*4)*ease(v*2)*ease((1-v)*3)
    w=ease((Y-1214)/49)*ease((1363-Y)/25)*ease((X-1730)/22)*ease((1831-X)/12)*ease((d-.5)/5)
    h-=w*np.maximum(0,h-east)
    # Remove obsolete foundation spikes. Ease terrain into the station, old town and quay.
    def mix(target,weight): h[:]=h+(target-h)*weight
    pt=sh.points(x,z)
    def dist(f): return sh.distance(f,pt)
    inside=(h>0)&(x>800)&(x<3600)&(z< -640)&(z> -5400)
    rolled=gaussian_filter(np.where(h>0,h,13.),2.2)
    mix(rolled,inside*ease(d/5)*.87)
    westside=22+6.7*np.sin((x-1020)/189)*np.cos((z+3600)/393)
    mix(westside,ease((x-700)/280)*ease((1740-x)/350)*ease((z+3830)/650)*ease((-900-z)/380)*ease(d/3))
    mix(22.05,ease((x-1300)/365)*ease((z+4832)/340)*ease((-738-z)/480)*ease((3620-x)/160)*ease(d/3))
    for f in [G(P['port']),G(P['port']['cruise']),G(P['port']['railYard'])]:
        mix(5.8, ease(1-dist(f)/108)*(h>0))
    dredge=sh.union_all([G(P['landCut'])]+[G(b['ship']).buffer(6) for b in P['berths']])
    h[sh.contains_xy(dredge,x,z)]=-12
    mix(22.,ease(1-dist(G(P['railway']['station']))/80))
    # Short terraces across the former shipping depot, northern college and the
    # abandoned inlet at Nova. Do not reclaim open water beyond their actual lots.
    for lo,hi,left,right,floor in [(-990,-545,1320,2330,21),(-5330,-4840,1430,2120,23),(-1980,-1660,2980,3250,22)]:
        buildings=[G(a) for a in P['ordinaryBuildings'] if lo<G(a).centroid.y<hi and left<G(a).centroid.x<right]
        mask=sh.contains_xy(sh.union_all(buildings).buffer(14),x,z)
        mix(floor, ease(1.-distance_transform_edt(~mask)/4))
    # Profile samples are in metres, reconstructed using horizontal chainage.
    # Use the chainage on each actual street, including the tight switchbacks.
    # Each house gets a local bench, without regrading the next road downhill.
    best=np.full_like(h,np.inf)
    bed=h.copy()
    roi=(x>=3360)&(z< -2460)&(z> -4750)
    for street in P['hillside']['streets']:
        line=G(street)
        t=sh.line_locate_point(line,pt[roi])
        offset=sh.distance(line,pt[roi])
        values=np.interp(t,street['chain_m'],street['concept_m'])
        bed[roi]=np.where(offset<best[roi],values,bed[roi])
        best[roi]=np.minimum(best[roi],offset)
    mix(bed,ease((56-best)/39)*(h>0))
    # Compute all targets against the same street surface, avoiding dependencies
    # on lot order at the common boundary of two adjacent homes.
    weight=np.zeros_like(h);plate=np.zeros_like(h)
    for a in P['hillside']['homes']:
        g=G(a)
        cx,cz=g.centroid.coords[0]
        yy=sample(terrain,cx,cz)
        edge=min(G(a['access']).coords,key=lambda q:g.centroid.distance(sh.Point(q)))
        yy=np.clip(yy,sample(terrain,*edge)-.66,sample(terrain,*edge)+.66)
        clip=(abs(x-cx)<48)&(abs(z-cz)<48)
        w=ease((22.-sh.distance(g,pt[clip]))/16.)
        weight[clip]+=w
        plate[clip]+=yy*w
    mix(plate/np.maximum(weight,.0001),np.minimum(1.,weight)*ease((best-5.)/10.))
    # Shape water beds and place a hidden rim of water UNDER dry banks so
    # contact, the shader and mesh triangles agree at the shoreline.
    water=stage[section].copy()
    for obj,level,bank,depth in [(G(P['lake']),19.6,22.,9.),(G(P['southPark']['pond']),20.8,22.,3.5)]:
        ring=dist(obj.boundary)
        signed=np.where(sh.contains_xy(obj,x,z),-ring,ring)
        shore=level+np.where(signed<0,-depth*ease(-signed/60), (bank-level)*ease(signed/23))
        if level==19.6:
            shore=np.where(signed>0,level+1.9*ease(signed/14)+.55*ease((signed-24)/15),shore)
        mix(shore,ease((54-signed)/27))
        water[signed<24]=level
    # Reuse the same river polygon on both banks, keeping the 48 m section.
    river=G(P['river'])
    bank_dist=dist(river.boundary)
    signed=np.where(sh.contains_xy(river,x,z),-bank_dist,bank_dist)
    head=river_level(x)
    fall=ease((x-1220)/114)*ease((3895-x)/90)
    mix(head+np.clip(.21*signed,-5,1.15),ease((40-signed)/30)*fall)
    water[(signed<18)&(x<3870)]=head[(signed<18)&(x<3870)]
    # Keep bridgeheads and trestles on land. The old dam was removed.
    wheel=G(P['amusement']['wheel'])
    mix(22.60,ease((68-dist(wheel))/16))
    # Smooth the shoreward face of the business district and sports block.
    for k in [G(P['sports']['indoor']),G(P['sports']['outdoor']),*[G(o) for o in P['lots']]]:
        mix(22.05,ease(1-dist(k)/15))
    # Clear old retaining-wall spikes where the new bridge meets the south avenue.
    approach=LineString([(834,-2053),(950,-1992),(1136,-1888)])
    w=ease((58-dist(approach))/31)*(x>800)*(h>0)
    mix(np.minimum(h,23.45+np.maximum(0,950-x)*.018),w)
    import railgrade
    railgrade.grade(h,x,z,P)
    # Return to the regional surface exactly at the four patch seams.
    mix(survey,1-ease((X-1540)/6)*ease((1831-X)/6)*ease((Y-1190)/6)*ease((1511-Y)/6))
    if not np.isfinite(h).all(): raise ValueError('non-finite terrain')
    # Compact floating-point grid. Store an explicit marker in unmodified cells.
    changed=np.abs(h-survey)>.0001
    grid=np.stack((np.where(changed,h,np.nan),np.where(water!=stage[section],water,np.nan)),axis=-1)
    grid.astype('<f4').tofile(OUT/'grade.f32')
    print('grade',int(changed.sum()),'water',int((water!=stage[section]).sum()),flush=True)
    return terrain
if __name__=='__main__': build()
