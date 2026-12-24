import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {groundSource} from '../src/ground.js'
import {Flight,dt} from '../src/physics.js'
import {sprayPower,SeaPass,emitPass,passLife} from '../src/seaPass.js'
import {swellHeight,seaScale} from '../src/swells.js'
import {plan,dist,offset} from '../src/urbanPlan.js'
import {buildRoads} from '../src/urbanRoads.js'
import {footprint,overlaps} from '../src/urbanEdge.js'
import {ReefWash} from '../src/reefWash.js'
import {setup} from './detail.mjs'

const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const {ground,floor,coast}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const net=plan(ground,random),noop=()=>{}
buildRoads({add:noop,fine:noop,fitting:noop,canal:noop,ribbon:noop},net,[],[],ground,random,[])
const {city,blocks}=setup(),{strand,architecture,roads}=city.userData

test('Coastal refinement has consistent 4 m triangles, page boundaries and a sparse budget',()=>{
  assert.ok(coast.pages>8000&&coast.bytes.length<8*1024*1024)
  let checked=0,changes=0
  for(let i=0;i<coast.index.length;i+=3){
    const k=coast.index[i]-1
    if(k<0)continue
    const x=(i%1024-512)*32,z=(Math.floor(i/1024)-512)*32
    const a=x+4*(k%8),b=z+4*((k>>3)%8)
    if(coast.delta(k,3,5)!==0)changes++
    const A=ground(a,b),B=ground(a+4,b),C=ground(a,b+4),D=ground(a+4,b+4)
    assert.ok(Math.abs(ground(a+1,b+2)-(.25*A+.25*B+.5*C))<.001)
    assert.ok(Math.abs(ground(a+3,b+2)-(.25*D+.5*B+.25*C))<.001)
    assert.ok(Math.abs(ground(x+32-.0001,z+11)-ground(x+32+.0001,z+11))<.005)
    checked++
  }
  assert.ok(checked>2000&&changes>850)
})

test('Infill follows surveyed frontages without overlapping other new sites',()=>{
  const lots=strand.parcels
  assert.ok(strand.seafront>=200&&strand.interior>=450)
  assert.equal(strand.seafront+strand.interior,lots.length)
  assert.ok(architecture.plots>2250&&strand.counts.length===8&&strand.counts.every(n=>n>50))
  assert.equal(lots.length,strand.counts.reduce((a,b)=>a+b,0))
  assert.equal(strand.sites.length,6)
  assert.ok(roads.streetSets>650&&strand.beach.palms>=45&&strand.beach.umbrellas>=70)
  const all=[...lots,...strand.sites.map(p=>footprint(p.x,p.z,p.yaw,p.w,p.d))]
  for(let i=0;i<all.length;i++)for(let j=i+1;j<all.length;j++)assert.ok(!overlaps(all[i],all[j]))
  assert.ok(all.every(p=>ground(p.x,p.z)>6))
})

test('Every strand route joins another road with clear lanes and a continuous grade',()=>{
  const routes=net.routes.filter(r=>r.strand)
  assert.equal(routes.length,10)
  for(const r of routes){
    for(const p of [r.path[0],r.path.at(-1)]){
      assert.ok(net.routes.some(other=>other!==r&&other.path.some(q=>dist(p,q)<.01&&Math.abs(p.y-q.y)<.01)),r.name)
    }
    for(let i=1;i<r.path.length;i++){
      const a=r.path[i-1],b=r.path[i]
      assert.ok(Math.abs(a.y-b.y)<.09*dist(a,b),r.name)
      for(const sign of [-1,0,1]){
        const u=offset(a,r.width*.5*sign),v=offset(b,r.width*.5*sign)
        for(const t of [0,.25,.5,.75]){
          const x=u.x+t*(v.x-u.x),z=u.z+t*(v.z-u.z)
          assert.ok(a.y+t*(b.y-a.y)>ground(x,z),r.name+' buried at '+[x,z])
        }
      }
      for(const [x,z,w,d,top,bottom=-Infinity,c=1,s=0] of blocks){
        if(top<b.y+1||bottom>b.y+4)continue
        const dx=x-b.x,dz=z-b.z
        assert.ok(Math.abs(c*dx-s*dz)>w+r.width*.41||Math.abs(s*dx+c*dz)>d+r.width*.41,r.name+' blocked at '+[x,z])
      }
    }
  }
})

test('Water displacement has significant 3D relief without moving the mean waterline',()=>{
  let total=0,squares=0,peak=-1,trough=1
  for(let i=0;i<8192;i++){
    const h=seaScale*swellHeight(i*7%1013-500,i*53%769+7939,.115*i)
    total+=h;squares+=h*h
    peak=Math.max(h,peak);trough=Math.min(h,trough)
  }
  assert.ok(Math.sqrt(squares/8192)>.69)
  assert.ok(Math.abs(total/8192)<.006&&peak-trough>3.1)
})

test('Flyby response increases with speed and proximity over water only',()=>{
  for(const y of [1,4,8,12,16,19.95]){
    let last=0
    for(const speed of [40,100,180,240,330,450]){
      const power=sprayPower(y,speed,-60)
      assert.ok(power>last&&power<=1&&power>sprayPower(y+.04,speed,-60))
      last=power
    }
  }
  for(const args of [[-1,120,-30],[20,330,-30],[35,250,-40],[2,0,-5],[2,220,0],[2,220,13]])
    assert.equal(sprayPower(...args),0)
})

const jet=(x,y,z,vx=210,vz=0)=>({p:{x,y,z},v:{x:vx,z:vz}})
test('Wake samples are frame independent, stationary on pause and clear after climb or reset',()=>{
  const tracks=[30,60,120].map(fps=>{
    const p=new SeaPass(()=>-45)
    for(let i=0;i<=fps*3;i++)p.tick(i/fps,jet(i/fps*210,6,0))
    return p
  })
  for(const p of tracks){
    assert.equal(p.count,tracks[0].count)
    for(let i=0;i<p.count;i++)assert.ok(p.samples[i].clone().sub(tracks[0].samples[i]).length()<.001)
  }
  const p=tracks[1],before=JSON.stringify(p.samples)
  p.tick(3,jet(630,6,0))
  assert.equal(JSON.stringify(p.samples),before)
  p.tick(3.1,jet(630,8,21,0,210))
  assert.ok(p.samples.slice(0,p.count).some(v=>v.x<516&&v.y===0))
  assert.ok(p.samples[0].y===21)
  for(let i=1;i<(passLife+.5)*60;i++)p.tick(3.1+i/60,jet(630,32,21+i*3.5,0,210))
  assert.equal(p.uniforms.uTracks.value,0)
  p.tick(7,jet(695,2,25));p.tick(7.02,null)
  assert.equal(p.count,0)
})

test('Spray respects dry land, pauses and teleports without joining disconnected paths',()=>{
  const p=new SeaPass((x,z)=>x>150||z<0?9:-14)
  for(let i=0;i<120;i++)p.tick(i/120,jet(i*210/120,4,1))
  let drops=0
  emitPass(p,1,(x,z)=>{assert.ok(x<150&&z>0);drops++})
  assert.ok(drops>50)
  p.tick(1.01,jet(-3400,4,9))
  assert.ok(p.samples.slice(0,p.count).every(v=>v.x===-3400))
  p.tick(1.02,jet(-3398,4,9))
  p.tick(0,jet(0,4,9))
  assert.equal(p.count,2)
})

test('Foam remains locked to reef positions when the local grid moves',()=>{
  const foam=new ReefWash()
  foam.add(45,15,9,6,.4)
  const read=x=>{
    foam.update({x,y:10,z:0})
    return Array.from({length:40},(_,i)=>foam.bytes[(15-foam.origin.y)*512+25+i-foam.origin.x])
  }
  const a=read(47)
  assert.deepEqual(a,read(48))
  assert.ok(Math.max(...a)===255&&Math.min(...a)===0)
  foam.update({x:48,y:500,z:0})
  assert.equal(foam.origin.z,0)
})

test('The new departure produces a wake, stays clear, then climbs out of spray range',()=>{
  const f=new Flight(floor,15),p=new SeaPass(ground)
  let minimum=Infinity,active=0
  for(let i=0;i<120*31;i++){
    f.step({})
    if(i%4===0)p.tick(f.time,f)
    minimum=Math.min(minimum,f.p.y-seaScale*swellHeight(f.p.x,f.p.z,f.time))
    if(p.count)active++
    assert.equal(f.ended,'')
  }
  assert.ok(minimum>2.6&&active>120*15)
  assert.ok(f.p.y>20&&p.count===0)
})

