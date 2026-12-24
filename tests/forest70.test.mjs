import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {groundSource,waterLevel} from '../src/ground.js'
import {Forest,plant} from '../src/conifers.js'
import {crown,radii,treeSpecies} from '../src/forestModels.js'
import {forestCover,paintForestCover} from '../src/meadow.js'

const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))

test('Mountain slopes carry at least twice the 0.6 forest, leaving peaks and shores clear',()=>{
  // Fixed terrain and no street-tree array in either version. At 10% grade
  // or steeper, compare elevations >= 300 m using the same 10 m baseline.
  const tiles=plant(ground,random)
  let count=0,high=0,aboveLine=0,upperValley=0
  for(const {list,count:types} of tiles){
    assert.equal(list.length,types.reduce((a,b)=>a+b)*8)
    for(let i=0;i<list.length;i+=8){
      const x=list[i],y=list[i+1],z=list[i+2]
      if(y>=300){
        const dx=ground(x+5,z)-ground(x-5,z),dz=ground(x,z+5)-ground(x,z-5)
        if(dx*dx+dz*dz>1)count++
      }
      if(y>=900&&y<1200)high++
      if(y>1400||y<=waterLevel(x,z))aboveLine++
      if((x-5210)**2+(z-4140)**2<300**2)upperValley++
    }
  }
  assert.ok(count>2*274711)
  assert.ok(high>50000)
  assert.ok(upperValley>1.7*683)
  assert.equal(aboveLine,0)
  const texture=forestCover()
  paintForestCover(texture,tiles)
  const field=texture.image.data
  assert.ok(field.filter(x=>x>0).length>195000)
  assert.ok(field.filter(x=>x>163).length>25000)
  assert.equal(field[512*1024+512],0)
  paintForestCover(texture,[])
  assert.ok(field.every(x=>x===0))
})

test('Survey clearances, foliage fade ranks and reuse on quality changes',()=>{
  const light={material:()=>new T.MeshBasicMaterial(),u:{uForestCover:{value:forestCover()}}}
  const x=4350,z=3700,urban=[]
  let calls=0
  urban.excludesVegetation=(u,v,r)=>{
    calls++
    return (u-x)**2+(v-z)**2<(253+r)**2
  }
  urban.excludesVegetation.bounds=[x-253,z-253,x+253,z+253]
  const forest=new Forest(new T.Scene(),light,ground,random,urban,new T.Texture())
  assert.ok(calls>500&&calls<10000)
  let failed=0
  for(const {data,ends} of forest.tiles){
    let bin=0
    for(let i=0;i<data.count;i++){
      const a=data.array,j=i*8
      const radius=a[j+3]*a[j+5]*radii[a[j+4]]
      if((a[j]-x)**2+(a[j+2]-z)**2<(253+radius)**2)failed++
      while(i>=ends[bin])bin++
      const rank=Math.fround(Math.abs(a[j+7])*17)
      if(bin!==Math.floor((rank-Math.floor(rank))*32))failed++
    }
    assert.equal(ends[31],data.count)
  }
  assert.equal(failed,0)
  const eye=new T.Vector3(x,ground(x,z)+2,z)
  forest.update(eye,false)
  assert.ok(forest.meadow.pools.every(p=>!p.total))
  const snapshot=()=>forest.tiles.map(t=>t.mesh.visible?t.mesh.geometry.instanceCount:0)
  const initial=snapshot()
  forest.update(new T.Vector3(5210,610,4140),true)
  forest.update(eye,false)
  assert.deepEqual(snapshot(),initial)
})

test('All eight species gain additional branches and foliage at all three solid levels',()=>{
  const baseline=[[290,1156,17078],[218,948,13406],[406,1152,14864],[406,1152,14864],
    [218,948,13606],[266,1104,16240],[406,1152,14864],[646,1572,16544]]
  for(const [i,name] of treeSpecies.entries()){
    for(const [j,level] of [false,'branch',true].entries()){
      const faces=crown(i,level,random).index.count/3
      assert.ok(faces>baseline[i][j]*(level===true?1.6:1.15),name)
    }
  }
})
