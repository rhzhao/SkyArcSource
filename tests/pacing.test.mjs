import test from 'node:test'
import assert from 'node:assert/strict'
import {FramePacing,renderScale} from '../src/pacing.js'
import {preferences} from '../src/controls.js'
function feed(p,hz,seconds,auto=true){
  for(let i=0;i<hz*seconds;i++)p.sample(1/hz,auto)
}
test('Touch defaults to automatic and desktop to ultra',()=>{
  assert.equal(preferences(true).quality,0)
  assert.equal(preferences(false).quality,2)
  assert.equal(renderScale(0,true,3,852,393,1),1.5)
  assert.equal(renderScale(2,true,3,852,393,.62),2)
  assert.equal(renderScale(1,true,3,852,393,1),.86)
})
test('Sustained 50 fps steps down, recovers slowly and stays bounded',()=>{
  const p=new FramePacing()
  feed(p,50,3)
  assert.equal(p.factor,.92)
  feed(p,60,4)
  assert.equal(p.factor,.92)
  feed(p,60,4)
  assert.equal(p.factor,.96)
  feed(p,30,30)
  assert.equal(p.factor,.62)
  feed(p,120,90)
  assert.equal(p.factor,1)
})
test('Fixed quality, background gaps and isolated stalls do not reduce resolution',()=>{
  const p=new FramePacing()
  feed(p,40,5,false)
  p.sample(5,true)
  feed(p,60,2)
  p.sample(.14,true)
  feed(p,60,5)
  assert.equal(p.factor,1)
})
test('Frequent dropped frames lower resolution even at high average fps',()=>{
  const p=new FramePacing()
  for(let i=0;i<250;i++)p.sample(i%10===0?.033:.012,true)
  assert.ok(p.fps>60&&p.p95>30&&p.factor<1)
})

import * as T from 'three'
import {SeaTiles} from '../src/seaTiles.js'
import {seaGrid} from '../src/tide.js'
test('Sea tiles retain every triangle and the far ring, and cull behind the camera',()=>{
  const grid=seaGrid(),tiles=new SeaTiles(grid,new T.MeshBasicMaterial())
  const source=grid.index.array,seen=new Uint8Array(512*512)
  for(const mesh of tiles.group.children){
    const g=mesh.geometry,a=g.index.array
    assert.equal(g.attributes.position,grid.attributes.position)
    for(let i=0;i<a.length;i+=6){
      const cell=Math.floor(a[i]/513)*512+a[i]%513
      seen[cell]++
      for(let k=0;k<6;k++)assert.equal(a[i+k],source[cell*6+k])
    }
  }
  assert.ok(seen.every(n=>n===1))
  const cam=new T.PerspectiveCamera(43,2,.38,42000)
  for(const x of [-.1,0,4.1]){
    cam.position.set(x,10,0);cam.updateMatrixWorld()
    tiles.update(cam)
    const count=tiles.group.children.filter(t=>t.visible).reduce((n,t)=>n+t.geometry.index.count,0)
    assert.ok(count>0&&count<source.length*.55)
    assert.equal(tiles.offset.x,Math.floor(x/4)*4)
  }
})
