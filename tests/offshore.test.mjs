import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {Flight} from '../src/physics.js'
import {groundSource} from '../src/ground.js'
import {Maritime,ferryPose} from '../src/maritime.js'

const {ground,floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const time={value:0},scene=new T.Scene()
const light={u:{uTime:time},material:()=>new T.MeshBasicMaterial()}
const sea=new Maritime(scene,light,ground,random)
const routes=sea.fleets.flatMap(f=>f.routes),marks=sea.buoys.flatMap(b=>b.sites)
const triangles=mesh=>mesh.geometry.index.count/3
const vertices=mesh=>mesh.geometry.attributes.position.count
const originals=[
  [sea.fleets[0].mesh,7860,10941],[sea.fleets[1].mesh,6204,10974],[sea.fleets[2].mesh,1297,2587],
  [sea.wind.stems,2808,4714],[sea.wind.rotors,744,1249]
]

test('Near models preserve detailed hulls, deck fittings and rotor geometry',()=>{
  assert.ok(routes.length>=22&&sea.fleets.length>=6)
  assert.ok(marks.length>28&&sea.buoys.length>=4)
  assert.equal(sea.wind.styles.length,3)
  for(const [mesh,faces,points] of originals){
    assert.ok(triangles(mesh)>=faces*10,mesh.name)
    assert.ok(vertices(mesh)>=points*10,mesh.name)
  }
  for(const {mesh,middle,far,routes} of sea.fleets){
    const length=routes[0].length
    assert.ok(routes.every(route=>route.length===length))
    for(const model of [mesh,middle,far]){
      const p=model.geometry.attributes.position
      for(let i=0;i<p.count;i++)
        assert.ok(Math.hypot(p.getX(i),p.getZ(i))<=length*.56,model.name)
    }
    assert.ok(triangles(mesh)>10*triangles(middle),mesh.name)
    assert.ok(triangles(middle)>triangles(far))
  }
  for(const mesh of scene.children){
    const g=mesh.geometry
    for(const attr of Object.values(g.attributes))assert.ok(attr.array.every(Number.isFinite),mesh.name)
    assert.ok(g.index.array.every(i=>i<vertices(mesh)))
  }
})

test('Full hull footprints stay in deep sea, outside every mark and wind tower',()=>{
  for(const [x,z] of marks)assert.ok(-ground(x,z)>18&&floor(x,z)===0)
  for(const route of routes){
    const {length,period}=route
    for(let i=0;i<4096;i++){
      const {x,z,yaw}=route.pose(i*period/4096)
      const a=length*Math.sin(yaw),b=length*Math.cos(yaw)
      for(const u of [-.5,-.25,0,.25,.5])for(const v of [-.18,0,.18]){
        const px=x+u*a+v*b,pz=z+u*b-v*a
        assert.ok(ground(px,pz)<-25)
      }
      for(const [mx,mz] of marks)assert.ok(Math.hypot(x-mx,z-mz)>.56*length+8)
      for(const [tx,tz] of sea.towers)assert.ok(Math.hypot(x-tx,z-tz)>.56*length+80)
    }
  }
})

test('Closed courses stay apart even if vessel phases are changed',()=>{
  // Each hull fits in a circle with radius .58 L. Account for half the
  // distance travelled between adjacent samples of BOTH continuous courses.
  const n=360
  const course=routes.map(r=>Array.from({length:n},(_,i)=>r.pose(i*r.period/n)))
  const bound=routes.map(r=>r.length*.58+r.period*r.speed/(2*n))
  for(let i=0;i<course.length;i++)for(let j=0;j<i;j++){
    let dist2=Infinity
    for(const a of course[i])for(const b of course[j])
      dist2=Math.min(dist2,(a.x-b.x)**2+(a.z-b.z)**2)
    assert.ok(dist2>(bound[i]+bound[j])**2,'courses '+i+' and '+j)
  }
})

test('Each range selects a single vessel and turbine model, with valid transforms and foam grids',()=>{
  const m=new T.Matrix4()
  for(const low of [false,true]){
    for(const fleet of sea.fleets)for(const r of fleet.routes){
      time.value=.71*r.period
      const {x,z}=r.pose(time.value)
      sea.update({x,y:16,z},low)
      assert.ok(fleet.mesh.visible)
      for(const {mesh,middle,far,routes} of sea.fleets){
        let expected=0
        for(const r of routes){
          const p=r.pose(time.value)
          if(Math.hypot(p.x-x,16,p.z-z)<=(low?3860:7380))expected++
        }
        assert.equal(mesh.count+middle.count+far.count,expected)
      }
      for(const mesh of scene.children){
        if(!mesh.visible||!mesh.isInstancedMesh)continue
        assert.ok(mesh.count>0&&mesh.count<=mesh.instanceMatrix.count)
        for(let i=0;i<mesh.count;i++){
          mesh.getMatrixAt(i,m)
          assert.ok(m.determinant()>0)
        }
      }
      const g=sea.wakes.mesh.geometry
      assert.ok(g.drawRange.count>0&&g.drawRange.count<=g.index.count)
    }
    for(const site of sea.wind.sites){
      sea.update({x:site.x,y:111,z:site.z},low)
      assert.ok(sea.wind.styles[site.style].visible)
      assert.equal(sea.wind.stems.count,sea.wind.rotors.count)
      assert.equal(sea.wind.midTower.count,sea.wind.midBlade.count)
      assert.equal(sea.wind.horizon.count,sea.wind.blades.count)
    }
  }
  time.value=0
  const pose=ferryPose(0)
  sea.update({x:pose.x,y:1800,z:pose.z},false)
  assert.ok(!sea.fleets[0].mesh.visible&&sea.fleets[0].far.visible)
  assert.ok(!sea.wind.stems.visible)
})

test('The default low flight clears the buoys, towers and opening ship traffic',()=>{
  const f=new Flight(floor,15),pose={}
  let markMin=Infinity,shipMin=Infinity
  for(let i=0;i<120*28;i++){
    f.step({})
    const {x,z}=f.p
    for(const [u,v] of marks)markMin=Math.min(markMin,Math.hypot(u-x,v-z))
    for(const [u,v] of sea.towers)assert.ok(Math.hypot(u-x,v-z)>100)
    for(const vessel of routes){
      const {x:u,z:v}=vessel.pose(f.time,pose)
      shipMin=Math.min(shipMin,Math.hypot(u-x,v-z)-vessel.length*.56)
    }
  }
  assert.ok(markMin>30)
  assert.ok(shipMin>30)
})
