import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {compileFunction} from 'node:vm'
import * as T from 'three'
import {fittings} from '../src/urbanJoinery.js'
import {fabric,F} from '../src/urbanMaterial.js'

// Exercise the two scalar GLSL formulas on Node, without requiring a GPU.
// Only the arithmetic subset used by lineAt and band is shared with JS.
const source=readFileSync(new URL('../src/urbanMaterial.js',import.meta.url),'utf8')
const ops={floor:Math.floor,fract:x=>x-Math.floor(x),max:Math.max,min:Math.min,
  clamp:(x,lo,hi)=>Math.max(lo,Math.min(x,hi)),smoothstep:(lo,hi,x)=>{
    const t=Math.max(0,Math.min(1,(x-lo)/(hi-lo)))
    return t*t*(3-2*t)
  }}
function scalar(name){
  const match=source.match(new RegExp('float '+name+'\\(([^)]*)\\)\\{([^{}]+)\\}'))
  assert.ok(match,name)
  const args=match[1].split(',').map(a=>a.trim().split(' ')[1])
  const formula=match[2].replaceAll('float ','const ')
  return compileFunction(formula,[...Object.keys(ops),...args]).bind(null,...Object.values(ops))
}
const lineAt=scalar('lineAt'),band=scalar('band')
test('Moving subpixel road markings conserve painted area at every lateral camera offset',()=>{
  for(const radius of [.082,.096,.114,.262]){
    for(const pixel of [.07,.53,1,2.1,5.8]){
      for(let shift=-8;shift<=8;shift++){
        let area=0
        for(let j=-8;j<=8;j++){
          const sample=lineAt((j+shift/16)*pixel,radius,pixel*.5)
          assert.ok(sample>=0&&sample<=1)
          area+=pixel*sample
        }
        assert.ok(Math.abs(area-2*radius)<1e-8)
      }
    }
  }
  assert.ok(Math.abs(lineAt(0,.082,1)-.082)<1e-8)
})
test('Unresolved windows, curb joints and crosswalks retain constant mean coverage',()=>{
  for(const duty of [.016,.08,.465,.497,.654,.934]){
    for(const footprint of [.72,.9,1,2,17.6]){
      for(let k=-79;k<=79;k++)
        assert.ok(Math.abs(band(k/9,duty,footprint)-duty)<1e-8)
    }
    // Each width below covers exactly one repeat across n adjacent samples.
    for(const n of [2,3,5,18,37]){
      let sum=0
      for(let i=0;i<n;i++)sum+=band(i/n-.137,duty,1/n)
      assert.ok(Math.abs(sum/n-duty)<1e-8)
    }
  }
  assert.equal(band(.5,.08,.001),0)
  assert.equal(band(0,.08,.001),1)
})
test('Fittings have indexed, finite geometry within the original facade kit envelope',()=>{
  const prior={balustrade:180,impeller:148,arcade:100,pilaster:60,mullion:36,dormer:72}
  for(const [name,count] of Object.entries(prior)){
    const g=fittings[name],{position,normal,uv}=g.attributes
    assert.ok(g.index.count/3>count,name)
    assert.ok(g.index.array.every(idx=>idx<position.count))
    assert.ok(position.array.every(v=>Math.abs(v)<.55))
    assert.ok(uv.array.every(Number.isFinite))
    for(let j=0;j<normal.count;j++){
      const d=Math.hypot(normal.getX(j),normal.getY(j),normal.getZ(j))
      assert.ok(Math.abs(d-1)<1e-5)
    }
  }
})

test('Opaque towers keep depth writes while close fitting batches use MSAA coverage',()=>{
  const scene=new T.Scene()
  const light={material:(vertexShader,fragmentShader,uniforms,opts)=>
    new T.ShaderMaterial({vertexShader,fragmentShader,uniforms,...opts})}
  const cityKit=fabric(scene,light),tint=[.431,.562,.693]
  cityKit.add(0,0,10,43,215,47,tint,F.curtain)
  cityKit.fine(0,0,10,3,1,2,tint,F.vent)
  cityKit.fitting(0,0,10,11,2,2,tint,F.plain,'balustrade')
  cityKit.closeup(0,0,10,8,4,.53,tint,F.plain,'gallery')
  const {city,roofTiles}=cityKit.finish()
  assert.equal(roofTiles.length,3)
  for(const tile of [...city.children,...roofTiles]){
    assert.equal(tile.material.depthWrite,true)
    assert.equal(tile.material.transparent,false)
    assert.equal(tile.material.alphaToCoverage,roofTiles.includes(tile))
  }
})
