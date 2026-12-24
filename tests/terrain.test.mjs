import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Scene,Vector3,MeshBasicMaterial} from 'three'
import {Scree} from '../src/scree.js'
import {groundSource} from '../src/ground.js'
import {readFileSync} from 'node:fs'

const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const make=()=>new Scree(new Scene(),{material:()=>new MeshBasicMaterial()},ground,random)
test('Near terrain ring reuses GPU attributes and repopulates only incoming cells',()=>{
  const ring=make(),eye=new Vector3(4125,389,4033)
  const sites=ring.cells.map(c=>c.mesh.geometry.attributes.site)
  const versions=()=>sites.map(a=>a.version)
  ring.update(eye,false)
  assert.equal(ring.cells.length,25)
  const v=versions()
  const cell=ring.cells.find(c=>c.ix===14&&c.iz===14)
  assert.ok(cell.total>0)
  const before=cell.mesh.geometry.attributes.site.array.slice(0,cell.total*4)
  eye.x+=2
  ring.update(eye,false)
  assert.deepEqual(versions(),v)
  eye.x+=288
  ring.update(eye,false)
  assert.ok(versions().filter((a,i)=>a!==v[i]).length<=5)
  for(let i=-100;i<101;i++){
    const low=i%2===0
    ring.update(eye.set(i*146,490,4100),low)
    assert.ok(ring.cells.filter(c=>c.active).length<=(low?9:25))
    for(const [j,c] of ring.cells.entries()){
      assert.equal(c.mesh.geometry.attributes.site,sites[j])
      assert.ok(c.mesh.geometry.instanceCount<=sites[j].count)
    }
  }
  ring.update(eye.set(4125,389,4033),false)
  assert.deepEqual(cell.mesh.geometry.attributes.site.array.slice(0,cell.total*4),before)
  ring.update(eye.setY(5000),false)
  assert.ok(ring.cells.every(c=>!c.mesh.visible))
})
test('Runway, apron, urban centre and open water stay clear of random rocks',()=>{
  const ring=make()
  for(const [x,z] of [[1160,6200],[2530,-3000],[-270,9030]]){
    ring.update(new Vector3(x,43,z),false)
    for(const {mesh} of ring.cells){
      const {attributes,instanceCount}=mesh.geometry
      const a=attributes.site
      for(let i=0;i<instanceCount;i++){
        const u=a.getX(i),v=a.getZ(i)
        assert.ok(ground(u,v)>.79)
        assert.ok(!(u>1101&&u<1419&&v>4570&&v<7830))
        assert.ok(Math.hypot((u-2530)/1600,(v+3000)/2420)>.738)
      }
    }
  }
})
