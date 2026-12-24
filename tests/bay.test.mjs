import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {setup} from './detail.mjs'
import {plan,dist,offset,closest} from '../src/urbanPlan.js'
import {footprint,overlaps} from '../src/urbanEdge.js'
import {buildRoads} from '../src/urbanRoads.js'
import {promenadePose} from '../src/urbanTraffic.js'
import {groundSource} from '../src/ground.js'
import {Flight} from '../src/physics.js'
import {waveTile} from '../src/seaTexture.js'
const {ground,floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const rng=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const net=plan(ground,rng),bay=net.routes.filter(r=>r.dedicated)
const noop=()=>{}
buildRoads({add:noop,fine:noop,fitting:noop,ribbon:noop,canal:noop},net,[],[],ground,rng,[])
const {city,blocks,airportBlocks,urban}=setup()
const {venues,link,roadSegments}=city.userData

test('The airport loop, island and quays have no dangling ends or vertical steps at their terminals',()=>{
  assert.equal(bay.length,12)
  for(const road of bay){
    for(const p of [road.path[0],road.path.at(-1)]){
      assert.ok(net.routes.some(r=>r!==road&&r.path.some(q=>dist(p,q)<.01&&Math.abs(p.y-q.y)<.01)),road.name)
    }
  }
  const south=net.routes.find(r=>r.name==='South ridge')
  assert.equal(south.rank,2)
  const end=net.express.at(-1)
  assert.ok(dist(end,south.path.at(-1))<.001)
  assert.ok(dist(net.express[0],{x:1433,z:6580})<.01)
  assert.ok(net.express.at(-1).d>7500)
  const tidal=net.routes.find(r=>r.name==='Tidal road')
  assert.ok(net.express.some(p=>dist(p,closest(tidal.path,p.x,p.z))<4))
  assert.ok(south.path.some(p=>dist(p,closest(net.routes.find(r=>r.name==='Museum mile').path,p.x,p.z))<5))
})
test('Both terminals have a curb road. All new traffic lanes are clear of buildings and terrain',()=>{
  const boxes=[...blocks,...airportBlocks]
  for(const z of [5935,6470])assert.ok(dist({x:1409,z},closest(net.express,1409,z))<29)
  for(const road of bay){
    for(let i=1;i<road.path.length;i++){
      const a=road.path[i-1],b=road.path[i],length=dist(a,b)
      assert.ok(length>0&&length<7.1)
      assert.ok(Math.abs(b.y-a.y)/length<(road.express?.06:.091))
      assert.ok(urban.excludesVegetation(b.x,b.z,0))
      for(const t of [0,.25,.5,.75]){
        for(const k of [-.5,0,.5]){
          const u=offset(a,k*road.width),v=offset(b,k*road.width)
          assert.ok(a.y+(b.y-a.y)*t>ground(u.x+t*(v.x-u.x),u.z+t*(v.z-u.z)),road.name)
        }
      }
      for(const [x,z,w,d,top,bottom=-Infinity,c=1,s=0] of boxes){
        if(top<b.y+2||bottom>b.y+3)continue
        const dx=x-b.x,dz=z-b.z
        if(Math.abs(dx*c-dz*s)<w+road.width*.36&&Math.abs(dx*s+dz*c)<d+road.width*.36)
          assert.fail(road.name+' intersects building at '+[x,z])
      }
    }
  }
})
test('Maps, vehicle paths, seaward bridge profiles and buildings refer to one survey',()=>{
  assert.equal(link.towers,2)
  assert.equal(link.stays,104)
  assert.ok(link.piers>=70&&link.length>5800)
  assert.deepEqual(roadSegments.express.map(p=>[p.x,p.y,p.z]),net.express.map(p=>[p.x,p.y,p.z]))
  const drawn=new Set(roadSegments.filter(a=>a[4]===2).map(a=>a.slice(0,4).join(',')))
  for(let i=1;i<net.express.length;i++){
    const a=net.express[i-1],p=net.express[i]
    assert.ok(drawn.has([a.x,a.z,p.x,p.z].join(',')))
    const car=promenadePose(net.express,i-.5)
    assert.ok(Math.abs(car.y-(a.y+p.y)/2)<.001)
  }
  for(const {id,x,z,yaw,w,d} of venues.places){
    if(/^(Strand|Beach walk|Palm promenade|Sailing marina|Harbour gardens)/.test(id))continue
    const plot=footprint(x,z,yaw,w,d)
    for(const r of bay)assert.ok(!r.path.some(p=>overlaps(plot,footprint(p.x,p.z,p.yaw,r.width,7))),id)
  }
})
test('Public spaces, residential courts and resort are populated',()=>{
  const {counts,places}=venues
  assert.ok(counts.canopies===10&&counts.courts===8&&counts.stalls>=40&&counts.courtsBuilt>=20)
  assert.ok(counts.palms>120&&counts.yachts>=30)
  for(const label of ['University cloister','Old exchange','Fish market','Lagoon hotel','Tide hall','Sailing marina'])
    assert.ok(places.some(s=>s.id===label))
})
test('New departure crosses the terminal, bridge and city without contact during the first 47 seconds',()=>{
  const f=new Flight(floor,14)
  let min=Infinity
  for(let i=0;i<120*47;i++){
    f.step()
    assert.equal(f.ended,'')
    const {x,y,z}=f.p
    min=Math.min(min,Math.hypot(x-2350,z-720))
    if(i%4===0)for(const [u,v,w,d,h,,c=1,s=0] of blocks){
      if(h+4<y)continue
      assert.ok(Math.abs(c*(x-u)-s*(z-v))>w+4||Math.abs(s*(x-u)+c*(z-v))>d+4)
    }
  }
  assert.ok(min<110&&f.p.z< -2700)
})
test('Wave slopes are deterministic, directional, periodic and match central differences at the seam',()=>{
  const n=512,data=waveTile(n)
  assert.throws(()=>waveTile(100))
  assert.equal(data.length,4*n*n)
  assert.deepEqual(waveTile(128),waveTile(128))
  let xx=0,zz=0,xh=0,zh=0,dx2=0,dz2=0
  const sample=(x,z)=>data[4*(((z+n)%n)*n+(x+n)%n)+3]
  for(let j=0;j<n;j++)for(let i=0;i<n;i++){
    const id=(j*n+i)*4,X=data[id]-127.5,Z=data[id+1]-127.5
    const dx=sample(i+1,j)-sample(i-1,j),dz=sample(i,j+1)-sample(i,j-1)
    xx+=X*X;zz+=Z*Z;xh+=X*dx;zh+=Z*dz;dx2+=dx*dx;dz2+=dz*dz
  }
  assert.ok(xx>2.3*zz&&zz>100*n*n)
  assert.ok(xh/Math.sqrt(xx*dx2)>.98&&zh/Math.sqrt(zz*dz2)>.97)
})
