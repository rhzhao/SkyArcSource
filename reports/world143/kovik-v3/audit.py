"""Export the conceptual master plan in game metres. No changes to runtime assets."""
from plan import *
from shapely.geometry import mapping
from shapely.affinity import translate
def obj(g,**kw):
 return dict(geometry=mapping(resize(translate(g,xoff=-1536,yoff=-1536),16,16,origin=(0,0))),**kw)
assert all(g.is_valid and dry.contains(g) and sport.contains(g) and sportsMark.contains(g) and g.disjoint(rr) for g in [gym,field,pitch])
assert field.contains(pitch) and gym.disjoint(field) and abs(pitch.area*256-105*68)<.05
assert sport.intersection(oldSports).area==0 and sport.difference(sportsMark).area<1e-7
assert all(g.disjoint(sport) for _,g,_ in houses)
assert len([p for _,p,_ in houses if p.intersects(oldSports)])>50
assert len(lots)==31 and len(planblocks)==9 and len(plots)==7
assert len(parkfaces)==11
for k,g,n in planblocks+parkfaces:
 assert g.is_valid and dry.contains(g) and g.boundary.difference(roadmask.buffer(1e-6)).length<1e-6
 assert g.intersection(rr).area<1e-6
for i,(k,g,n) in enumerate(planblocks):
 pieces=[lot for name,_,lot,*rest in lots if name==k]
 assert len(pieces) in [3,4] and g.symmetric_difference(union(passages[i],*pieces)).area<1e-6
assert all(piece.buffer(.04).covers(p) and p.covers(t) for k,a,piece,p,t,z in lots)
assert all(1/3<t.area/p.area<=.50 and 28<=z<=32 for p,t,z in plots)
assert abs(podiums.area-sum(p.area for _,_,_,p,t,z in lots))<1e-6
assert all(g.disjoint(unary_union([p for _,p,_ in houses])) for g in [podiums,garden.buffer(-.05),port.buffer(-.05)])
assert port.difference(originalLand).area<1e-6 and port.difference(dry).area<1e-6
for i,(g,l,hull) in enumerate(zip(faces,[320,320,288],hulls)):
 assert abs(g.length*16-l)<1e-5 and g.difference(land.boundary.buffer(.0001)).length<1e-6
 assert hull.disjoint(land) and abs(hull.distance(g)*16-1.68)<.001
 assert abs(hull.distance(g)-hull.distance(land))<1e-5
assert all(port.buffer(.001).contains(g) for g in [concourse,gatehouse,inspection,marshalling,*sheds,*aprons]+[p for x,y,p in stacks])
assert all(abs(t.length*16-720)<1e-6 and min(l.distance(t)for l in switches)<1e-6 for t in tracks)
assert all(abs(a.distance(b)*16-5.76)<1e-5 for a,b in zip(tracks,tracks[1:]))
assert lead.distance(rail)<1e-6 and lead.difference(land).length<1e-6
assert all(a.distance(b)<1e-6 for a,b in zip(switches[:2]+switches[3:5]+[switches[2],switches[5]],switches[1:3]+switches[4:6]+[lead,lead]))
plan=dict(units='m',coordinates='SkyArc x,z / +x east, +z south',source='Kovik v3 conceptual land use, not a Studio import',landCut=obj(cut),oldTown=obj(oldlimit),lake=obj(lake),parks=[obj(g,id=k,use=n) for k,g,n in parkfaces],cbd=[obj(g,id=k,use=n,lanes=obj(passages[i])) for i,(k,g,n) in enumerate(planblocks)],lots=[obj(g,id=k+a,storeys=z,podium=obj(p,storeys=5),upper=obj(t))for k,a,g,p,t,z in lots],sports=obj(sport,mark=obj(sportsMark),indoor=obj(gym),outdoor=obj(field),pitch=obj(pitch),formerSite=obj(oldSports)),port=obj(terminal,railYard=obj(railres),cruise=obj(cruise),cargoStacks=[obj(g)for _,_,g in stacks],warehouses=[obj(g)for g in sheds],gate=obj(marshalling),aprons=[obj(g)for g in aprons],hall=obj(concourse)),berths=[obj(g,ship=obj(s))for g,s in zip(faces,hulls)],railway=[obj(g)for g in tracks+switches+[surfacelead,tunnel]],roads=[obj(g,name=n,roadClass=k)for n,g,k in roads],paths=[obj(g)for g in paths],ordinaryBuildings=[obj(p,zone=k)for k,p,_ in houses])
(out/'Kovik-v3.json').write_text(json.dumps(plan,ensure_ascii=False))
print('OK',sport.area*.0256,terminal.area*.0256,len(stacks),lead.length*16,len(lots),len(parkfaces))
