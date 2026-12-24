"""Fourth edition, in local metres. Concept map, not runtime data."""
from revision import *
from shapely.geometry import mapping
from shapely.affinity import translate
def obj(g,**kw):
 assert g.is_valid and not g.is_empty
 return dict(geometry=mapping(resize(translate(g,xoff=-1536,yoff=-1536),16,16,origin=(0,0))),**kw)
ordinary=unary_union([p for _,p,_ in houses]+[hillBuildings])
assert all(ordinary.disjoint(g)for g in [railGround,green,blue,stationSite])
assert all(railGround.disjoint(p)for p in [podiums,gym,field,gatehouse,inspection,concourse,*sheds])
assert all(g.disjoint(ordinary) for k,g in v3blocks if g.intersects(railbelt))
assert all(g.disjoint(ordinary) for g in shared)
assert ordinary.disjoint(transfer) and tram.distance(transfer)<1e-6
assert alignment.distance(tram)>1 and main.distance(stationTrack)<1e-6
assert main.distance(unary_union(switches))<1e-6 and main.distance(south)<1e-6
assert all(g.distance(stationTrack)<1e-6 for g in fans)
assert all(g.disjoint(hall) for g in fans+platforms)
assert all(g.disjoint(railGround) for k,g,n in parkfaces)
assert len(plots)==7 and len(lots)==31 and len(planblocks)==9 and all(sportsMark.contains(g) for g in [gym,field])
assert all(fun.contains(Point(x,y).buffer(r)) for x,y,r,t in rides) and fun.contains(coaster)
assert lawn.contains(pond) and all(g.disjoint(pond)for g in greensources)
assert orange.contains(hillBuildings) and hillBuildings.disjoint(newRoadMask)
assert hillNet.intersects(next(g for n,g,k in roads if n=='横街')) and tie.distance(next(g for n,g,k in roads if n=='山脚路'))<1e-6
assert len(drives)==len(hillLots) and all(p.distance(g)<1e-6 and hillNet.distance(g)<.35 and g.intersection(hillBuildings).length<1e-6 for (p,*_),g in zip(hillLots,drives))
assert abs(hillBuildings.area-sum(p.area for p,j,z,n in hillLots))<1e-6
assert all(np.max(abs(np.diff(zz)/np.diff(chain)))<.07801 for chain,z,zz in profiles)
plan=dict(units='m',coordinates='SkyArc x,z / +x east, +z south',source='Kovik v4 concept; not an import file',landCut=obj(cut),oldTown=obj(oldlimit.difference(clear)),lake=obj(lake),river=obj(river),
 parks=[obj(g,id=k,use=n) for k,g,n in parkfaces],cbd=[obj(g,id=k,use=n,lanes=obj(passages[i])) for i,(k,g,n) in enumerate(planblocks)],lots=[obj(g,id=k+a,storeys=z,podium=obj(p,storeys=5),upper=obj(t))for k,a,g,p,t,z in lots],
 sports=obj(sport,mark=obj(sportsMark),indoor=obj(gym),outdoor=obj(field),pitch=obj(pitch)),port=obj(terminal,railYard=obj(railres),cruise=obj(cruise),cargoStacks=[obj(g)for _,_,g in stacks],warehouses=[obj(g)for g in sheds],gate=obj(marshalling),aprons=[obj(g)for g in aprons],hall=obj(concourse)),berths=[obj(g,ship=obj(s))for g,s in zip(faces,hulls)],
 railway=dict(main=obj(main),southernExit=obj(south),passengerBranch=obj(stationTrack),yard=[obj(g)for g in tracks+switches],crossings=obj(viaduct),bridge=obj(railBridge),reserve=obj(railGround),removedFootprints=[obj(p)for k,p,r in v3Footprints if p.intersects(railGround)],station=obj(stationSite,name='索拉百年车站',hall=obj(hall),platforms=[obj(p)for p in platforms],tracks=[obj(g)for g in fans],plaza=obj(forecourt),transfer=obj(transfer))),
 tram=obj(tram,stop=obj(stop)),roads=[obj(g,name=n,roadClass=k)for n,g,k in roads if not g.is_empty],bridges=[obj(g,name=n,mode=k) for n,g,k in bridges],paths=[obj(g)for g in paths if not g.is_empty],ordinaryBuildings=[obj(p,zone=k)for k,p,_ in houses],
 amusement=obj(fun,wheel=obj(Point(wheel)),loop=obj(funring),avenue=obj(avenue),coaster=obj(coaster),rides=[obj(Point(x,y).buffer(r),name=t)for x,y,r,t in rides]),
 southPark=obj(green,lawn=obj(lawn.difference(pond)),paving=obj(civicPaving),pond=obj(pond),footpaths=[obj(g)for g in walknet+greensources if not g.is_empty]),
 hillside=obj(orange,homes=[obj(p,storeys=n,road=j,terrain=z,access=obj(g)) for (p,j,z,n),g in zip(hillLots,drives)],streets=[obj(g,chain_m=s.tolist(),existing_m=z.tolist(),concept_m=zz.tolist())for g,(s,z,zz) in zip(hillStreets,profiles)],overlooks=[obj(Point(*q))for q in lookouts]))
(out/'Kovik-v4.json').write_text(json.dumps(plan,ensure_ascii=False,allow_nan=False))
print('validated',len(houses),len(hillLots),railCount,ordinary.intersection(railGround).area)
