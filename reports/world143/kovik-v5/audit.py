"""Fifth edition, in local metres. Concept map, not runtime data."""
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
assert ordinary.disjoint(transfer) and stationRoad.distance(transfer)<1e-6
assert main.distance(stationTrack)<1e-6
assert main.distance(unary_union(switches))<1e-6 and main.distance(south)<1e-6
assert all(g.distance(stationTrack)<1e-6 for g in fans)
assert all(g.disjoint(hall) for g in fans+platforms)
assert all(g.disjoint(railGround) for k,g,n in parkfaces)
assert len(lots)==9 and len(planblocks)==10 and all(sportsMark.contains(g) for g in [gym,field])
assert all(fun.contains(Point(x,y).buffer(r)) for x,y,r,t in rides) and fun.contains(coaster)
assert lawn.contains(pond) and all(g.disjoint(pond)for g in greensources)
assert orange.contains(hillBuildings) and hillBuildings.disjoint(newRoadMask)
assert hillNet.intersects(next(g for n,g,k in roads if n=='横街')) and tie.distance(next(g for n,g,k in roads if n=='山脚路'))<1e-6
assert len(drives)==len(hillLots) and all(p.distance(g)<1e-6 and hillNet.distance(g)<.35 and g.intersection(hillBuildings).length<1e-6 for (p,*_),g in zip(hillLots,drives))
assert abs(hillBuildings.area-sum(p.area for p,j,z,n in hillLots))<1e-6
assert all(np.max(abs(np.diff(zz)/np.diff(chain)))<.07801 for chain,z,zz in profiles)
industry=unary_union([g for i,g,u in shops])
assert industry.disjoint(ordinary) and industry.disjoint(railGround) and art.covers(industry)
assert art.disjoint(ordinary) and not any(n=='货运专道' or '电车' in n for n,g,k in roads+bridges)
assert len(kilns)==6 and all(p.distance(industry)>.5 for p in kilns)
assert all(g.disjoint(ordinary)for g in [wallLand,lookout,castleSite,reserve,cbd])
assert all(ordinary.disjoint(g)for g in wallBlocks)
assert castleSite.within(dry) and lookout.within(dry) and wall.distance(lake)<1e-6 and wall.disjoint(sport)
assert wall.disjoint(port) and len(restored)>70
assert all(1/3<=t.area/p.area<=.50 and p.covers(t) and g.covers(p)for k,g,p,t,z in lots)
assert len([g for k,g,n in planblocks if k.startswith('N')])==6
assert len([g for k,g,n in planblocks if k.startswith('S')])==4
assert reserve.disjoint(podiums) and abs(sum(g.area for k,g,n in planblocks)-cbd.area)<1e-6
assert main.is_simple and main.difference(land).length<.001 and viaduct.difference(ringRoad.buffer(.00001)).length<.001
assert railBridge.intersects(river) and railBridge.distance(bridges[-1][1])>3.8 and lakeArc.distance(land.boundary)>.5
plan=dict(industrialQuarter=obj(art,formerUse="旧工业基地",buildings=[obj(g,id=i,use=t)for i,g,t in shops],chimneys=[obj(p)for p in kilns],walk=obj(seafront)),historic=obj(oldArt,reinstated=[obj(g)for n,g,r in restored],wall=obj(wall,reserve=obj(wallLand),gates=[obj(p,crossroad=n)for n,p in gates]),castle=obj(castle,turrets=[obj(p)for p in bastions]),lookout=obj(watch)),units='m',coordinates='SkyArc x,z / +x east, +z south',source='Kovik v5 concept; not an import file',landCut=obj(cut),oldTown=obj(oldland.difference(clear)),lake=obj(lake),river=obj(river),
 parks=[obj(g,id=k,use=n) for k,g,n in parkfaces],cbd=dict(name="洛拉商务区",blocks=[obj(g,id=k,use=n)for k,g,n in planblocks],landmarkReserve=obj(reserve)),lots=[obj(g,id=k,storeys=z,podium=obj(p,storeys=5),upper=obj(t))for k,g,p,t,z in lots],
 sports=obj(sport,mark=obj(sportsMark),indoor=obj(gym),outdoor=obj(field),pitch=obj(pitch)),port=obj(terminal,railYard=obj(railres),cruise=obj(cruise),cargoStacks=[obj(g)for _,_,g in stacks],warehouses=[obj(g)for g in sheds],gate=obj(marshalling),aprons=[obj(g)for g in aprons],hall=obj(concourse)),berths=[obj(g,ship=obj(s))for g,s in zip(faces,hulls)],
 railway=dict(main=obj(main),southernExit=obj(south),passengerBranch=obj(stationTrack),yard=[obj(g)for g in tracks+switches],sharedWithRingRoad=obj(viaduct,roadLevel="lower",railLevel="upper"),southLakeAlignment=obj(lakeArc),reinstated=[obj(p)for p in recovered],bridge=obj(railBridge),reserve=obj(railGround),removedFootprints=[obj(p)for k,p,r in v3Footprints if p.intersects(railGround)],station=obj(stationSite,name='索拉百年车站',hall=obj(hall),platforms=[obj(p)for p in platforms],tracks=[obj(g)for g in fans],plaza=obj(forecourt),stationWalk=obj(transfer))),
 roads=[obj(g,name=n,roadClass=k)for n,g,k in roads if not g.is_empty],bridges=[obj(g,name=n,mode=k) for n,g,k in bridges],paths=[obj(g)for g in paths if not g.is_empty],ordinaryBuildings=[obj(p,zone=k)for k,p,_ in houses],
 amusement=obj(fun,wheel=obj(Point(wheel)),loop=obj(funring),avenue=obj(avenue),coaster=obj(coaster),rides=[obj(Point(x,y).buffer(r),name=t)for x,y,r,t in rides]),
 southPark=obj(green,lawn=obj(lawn.difference(pond)),paving=obj(civicPaving),pond=obj(pond),footpaths=[obj(g)for g in walknet+greensources if not g.is_empty]),
 hillside=obj(orange,homes=[obj(p,storeys=n,road=j,terrain=z,access=obj(g)) for (p,j,z,n),g in zip(hillLots,drives)],streets=[obj(g,chain_m=s.tolist(),existing_m=z.tolist(),concept_m=zz.tolist())for g,(s,z,zz) in zip(hillStreets,profiles)],overlooks=[obj(Point(*q))for q in lookouts]))
(out/'Kovik-v5.json').write_text(json.dumps(plan,ensure_ascii=False,allow_nan=False))
print('validated',len(houses),len(hillLots),railCount,ordinary.intersection(railGround).area)
