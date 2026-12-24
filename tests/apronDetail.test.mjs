import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {buildAirport} from '../src/airport.js'
import {groundSource} from '../src/ground.js'

const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const light={material:(vertexShader,fragmentShader,uniforms={},options)=>new T.ShaderMaterial({vertexShader,fragmentShader,uniforms,...options})}
const {airport,airportBlocks,ramp}=buildAirport(new T.Scene(),light,new T.ShaderMaterial(),ground,random)
const {stats,inventory}=airport.userData
airport.updateMatrixWorld(true)

test('Airport inventories correspond to actual stand locations and distinct equipment',()=>{
  for(const [category,count] of [['aircraft',14],['groundSupport',44]]){
    const items=inventory.filter(item=>item.category===category)
    assert.equal(items.length,stats[category].count)
    assert.ok(items.length>=count*2)
    assert.equal(new Set(items.map(i=>i.name)).size,stats[category].models)
    assert.ok(stats[category].models>=12)
    assert.equal(new Set(items.map(({x,z})=>[x,z].join('/'))).size,items.length)
    for(const {x,z} of items){
      assert.ok(Math.abs(x-1160)>59)
      assert.equal(ground(x,z),24)
    }
  }
})

test('Measure indexed geometry once per instance, ignoring empty LODs and points',()=>{
  let total=0,meshes=0
  const checked=new Set()
  airport.traverse(o=>{
    if(!o.isMesh)return
    const g=o.geometry
    meshes++
    if(!checked.has(g)){
      for(const attr of Object.values(g.attributes))assert.ok(attr.array.every(Number.isFinite))
      if(g.index)assert.ok(g.index.array.every(v=>v<g.attributes.position.count))
      checked.add(g)
    }
    total+=(g.index||g.attributes.position).count/3*(o.isInstancedMesh?o.count:1)
  })
  assert.equal(total,stats.triangles)
  assert.ok(total>=1885660)
  assert.equal(meshes,stats.meshBatches)
})

test('The entire 112 m inner strip is free of geometry above the single runway surface',()=>{
  const matrix=new T.Matrix4(),p=new T.Vector3()
  for(const [cx,cz,w,d] of airportBlocks){
    assert.ok(Math.abs(cx-1160)>59+w+4||Math.abs(cz-6200)>1630+d+4)
  }
  for(let z=5790;z<6550;z+=8)for(let x=951;x<1053;x+=8)assert.equal(ground(x,z),24)
  airport.traverse(o=>{
    if(!o.isMesh)return
    const a=o.geometry.attributes.position
    for(let j=0;j<(o.isInstancedMesh?o.count:1);j++){
      if(o.isInstancedMesh)o.getMatrixAt(j,matrix)
      else matrix.identity()
      matrix.premultiply(o.matrixWorld)
      assert.ok(matrix.determinant()>0)
      for(let i=0;i<a.count;i++){
        p.fromBufferAttribute(a,i).applyMatrix4(matrix)
        if(Math.abs(p.x-1160)<56&&Math.abs(p.z-6200)<=1630)assert.ok(p.y<=24.04,o.name)
      }
    }
  })
})

test('Nearby fittings are culled for distant views and the static shadow pass keeps aircraft',()=>{
  const camera=new T.PerspectiveCamera()
  function visibleTriangles(x,y,z){
    camera.position.set(x,y,z)
    camera.updateMatrixWorld()
    airport.traverse(o=>{if(o.isLOD)o.update(camera)})
    let total=0
    airport.traverseVisible(o=>{
      if(o.isMesh)total+=(o.geometry.index||o.geometry.attributes.position).count/3*(o.isInstancedMesh?o.count:1)
    })
    return total
  }
  assert.ok(visibleTriangles(1290,39,6410)>visibleTriangles(1160,5400,6800))
  assert.ok(visibleTriangles(1160,5400,6800)<stats.triangles*.15)
  const sun=new T.OrthographicCamera()
  sun.layers.set(3)
  airport.traverse(o=>{if(o.isLOD)o.update(sun)})
  let airframes=0
  airport.traverseVisible(o=>{if(o.layers.isEnabled(3)&&o.isInstancedMesh&&stats.aircraft.types[o.name])airframes+=o.count})
  assert.equal(airframes,19)
  assert.ok(ramp.every(o=>!o.layers.isEnabled(3)))
})

test('Service vehicles clear the new aircraft, rotor disks and other vehicles',()=>{
  const occupied=[],matrix=new T.Matrix4()
  airport.traverse(mesh=>{
    if(!mesh.isInstancedMesh||!(mesh.name in stats.aircraft.types||mesh.name in stats.groundSupport.types))return
    mesh.geometry.computeBoundingBox()
    for(let i=0;i<mesh.count;i++){
      mesh.getMatrixAt(i,matrix)
      const box=mesh.geometry.boundingBox.clone().applyMatrix4(matrix.premultiply(mesh.matrixWorld))
      assert.ok(box.min.y>23.99&&box.min.y<24.23,mesh.name)
      for(const [name,area] of occupied)assert.ok(!area.intersectsBox(box),name+' overlaps '+mesh.name)
      occupied.push([mesh.name,box])
    }
  })
  assert.equal(occupied.length,19+48)
})
