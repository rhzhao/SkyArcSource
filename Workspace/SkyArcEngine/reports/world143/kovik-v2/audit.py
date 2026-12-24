"""Export a planning overlay in local engine metres. Does not patch terrain or scene assets."""
from plan import *
from shapely.geometry import mapping
from shapely.affinity import translate
assert old.difference(oldlimit).area<1e-8
assert oldland.area > 1.8*old.intersection(dry).area
assert len(plots)==7
assert not gym.intersects(field) and not sport.intersects(lake)
assert all(dry.contains(g) for g in [gym,field,railplot])
assert abs(podiums.area-sum(p.area for p,t,l in plots))<1e-7
assert all(podiums.disjoint(g) for _,g,_ in roads)
assert all(podiums.disjoint(g) for g in paths)
assert all(podiums.disjoint(g) for _,g,_ in houses)
assert all(sport.contains(g) for g in [gym,field])
assert all(g.intersection(dry).area<1e-6 for g in [lake,river])
assert all(0<l.intersection(land).length<l.length for l in map(line,quays))
assert np.array_equal(orig[orig<=0],height[orig<=0])
assert np.all(orig>=height)
def obj(g,**kw):
 return dict(geometry=mapping(resize(translate(g,xoff=-1536,yoff=-1536),16,16,origin=(0,0))),**kw)
ov=dict(units='m',coordinates='SkyArc x,z / +x east, +z south',source='world143/kovik-v2 conceptual overlay, not a Studio import',extent=obj(oldlimit),oldTownLandHa=oldland.area*.0256,previousLandHa=old.intersection(dry).area*.0256,districts=[obj(g,use=k) for k,g in areas if not g.is_empty],cbd=obj(cbd),towerBlocks=[],sports=[obj(gym,name='综合体育馆'),obj(field,name='露天足球场'),obj(box(1630.2-34/16,1324.75-52.5/16,1630.2+34/16,1324.75+52.5/16),name='比赛草坪')],roadways=[obj(g,name=n,roadClass=i) for n,g,i in roads],berths=[obj(g,use=u) for g,u in zip(docks,['货船','货船','邮轮'])],railway=[obj(g) for g in sidings],parks=obj(parks),waterfront=[obj(g) for g in paths])
for i,(p,t,l) in enumerate(plots):
 assert cbd.covers(p) and dry.contains(p) and p.contains(t)
 assert 1/3<=t.area/p.area<=.5 and 28<=l<=32
 ov['towerBlocks'].append(dict(id=i+1,podium=obj(p,floors=5),tower=obj(t,floors=l-5),total=l,ratio=round(t.area/p.area,3)))
(out/'Kovik-v2.json').write_text(json.dumps(ov,ensure_ascii=False))
iz,ix=np.where(height<orig)
np.savez_compressed(out/'terrain-v2.npz',ix=ix,iz=iz,metersPerPost=16,zeroAtIndex=1536,original=orig[iz,ix],proposal=height[iz,ix])
print('checked',len(iz),'terrain posts',ov['oldTownLandHa'],ov['previousLandHa'],[t['ratio']for t in ov['towerBlocks']])
