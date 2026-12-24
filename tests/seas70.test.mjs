import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {groundSource} from '../src/ground.js'
import {Maritime} from '../src/maritime.js'
import {Lakes} from '../src/lakes.js'
import {basins} from '../src/lakebeds.js'
import {seaGrid,shoreLimit,shoreEdges} from '../src/tide.js'
import {swellHeight,lakeHeight,swellWeight} from '../src/swells.js'

const {ground,floor,node}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const light={u:{uTime:{value:0}},material:()=>new T.MeshBasicMaterial()}

test('Sea and lake spectra move downwind, preserve mean water level and produce sharper crests',()=>{
  for(const [height,dx,dz,minRms,max] of [[swellHeight,9.8,3,.28,.97],[lakeHeight,5.1,-2.7,.075,.244]]){
    const n=8192
    let downwind=0,upwind=0,mean=0,square=0,third=0,absThird=0
    for(let i=0;i<n;i++){
      const x=i*7%1013-500,z=i*53%769+7939,t=.115*i
      const y=height(x,z,t)
      assert.ok(Math.abs(y)<=max)
      mean+=y;square+=y*y;third+=y**3;absThird+=Math.abs(y)**3
      downwind+=(y-height(x+dx,z+dz,t+1))**2
      upwind+=(y-height(x-dx,z-dz,t+1))**2
    }
    assert.ok(downwind<.12*upwind&&downwind>0)
    assert.ok(Math.abs(mean/n)<.002)
    assert.ok(Math.sqrt(square/n)>minRms)
    assert.ok(third>.045*absThird)
  }
})

test('Slopes used for water normals agree with the derivatives of the displaced surface',()=>{
  const epsilon=.001,slope={}
  for(const height of [swellHeight,lakeHeight])for(let i=0;i<420;i++){
    const x=i*57-11390,z=9017-i*43,t=i*2.23
    height(x,z,t,slope)
    const dx=(height(x+epsilon,z,t)-height(x-epsilon,z,t))/(2*epsilon)
    const dz=(height(x,z+epsilon,t)-height(x,z-epsilon,t))/(2*epsilon)
    assert.ok(Math.abs(slope.x-dx)<2e-8&&Math.abs(slope.z-dz)<2e-8)
  }
})

test('Navigation marks ride the geometry wave through the camera grid falloff',()=>{
  const maritime=new Maritime(new T.Scene(),light,ground,random)
  const {mesh,far,sites}=maritime.buoys[0]
  const [x,z]=sites[0],transform=new T.Matrix4()
  assert.ok(ground(x,z)<-12)
  for(const d of [0,586,770,885,995,1004]){
    const eye=new T.Vector3(x+d,30,z)
    for(const t of [0,.71,3.28,7.93]){
      light.u.uTime.value=t
      maritime.update(eye,false)
      const mark=d===0?mesh:far
      assert.ok(mark.count>0)
      mark.getMatrixAt(0,transform)
      const y=transform.elements[13]
      assert.ok(Math.abs(y-swellHeight(x,z,t)*swellWeight(d))<.008)
      assert.equal(floor(x,z),0)
    }
  }
})

test('Each lake swaps its far disk for one shared wave mesh with a dry rim',()=>{
  const lakes=new Lakes(new T.Scene(),light,ground,random)
  assert.equal(lakes.grid.index.count/3,131072)
  for(const {l,extent,uniforms,surface,disk} of lakes.sites){
    const eye=new T.Vector3(l.x,l.y+45,l.z)
    lakes.update(eye,false)
    assert.equal(surface.geometry,lakes.grid)
    assert.equal(uniforms.uDetailed.value,1)
    assert.equal(floor(l.x,l.z),l.y)
    const [a,b,c,d]=uniforms.uBasin.value
    for(let j=0;j<256;j++){
      const u=l.a*Math.cos(Math.PI*j/128),v=l.b*Math.sin(Math.PI*j/128)
      const x=l.c*u+l.s*v,z=-l.s*u+l.c*v
      assert.ok(Math.abs(Math.hypot(a*x+c*z,b*x+d*z)-1)<1e-6)
      assert.ok(Math.abs(x)<=extent.x&&Math.abs(z)<=extent.y)
      assert.ok(ground(l.x+x,l.z+z)>l.y)
    }
    eye.x+=extent.x+265
    lakes.update(eye,true)
    assert.equal(surface.geometry,disk)
    assert.equal(uniforms.uDetailed.value,0)
  }
})

test('The wave guard covers every grid edge and steep bank on this terrain',()=>{
  const sea=seaGrid(),points=sea.attributes.position,index=sea.index.array
  const middle=256*513+256,actual=new Set()
  for(let k=0;k<index.length;k+=3){
    if(index[k]!==middle&&index[k+1]!==middle&&index[k+2]!==middle)continue
    for(let j=k;j<k+3;j++)if(index[j]!==middle)
      actual.add([points.getX(index[j])/4,points.getZ(index[j])/4].join(','))
  }
  assert.deepEqual(actual,new Set(shoreEdges.map(edge=>edge.join(','))))
  // Only coarse cells touching a contour can contain a wet triangle with
  // a dry corner. The maximum drop sets a safe early-out in deep water.
  for(const l of [{x:0,y:0,z:0,a:24000},...basins]){
    const step=l.y?2:4
    let checked=0,deepest=0
    for(let i=0;i<1024;i++)for(let j=0;j<1024;j++){
      const x=i*32-16384,z=j*32-16384
      if(Math.abs(x-l.x)>l.a+32||Math.abs(z-l.z)>l.a+32)continue
      const a=node(i,j),b=node(i+1,j),c=node(i,j+1),d=node(i+1,j+1)
      if(Math.min(a,b,c,d)>=l.y||Math.max(a,b,c,d)<l.y)continue
      for(let u=x;u<=x+32;u+=step)for(let v=z;v<=z+32;v+=step){
        const depth=l.y-ground(u,v)
        if(depth<=0)continue
        if(!shoreEdges.some(([du,dv])=>ground(u+step*du,v+step*dv)>=l.y))continue
        checked++;deepest=Math.max(deepest,depth)
      }
    }
    assert.ok(checked>5000&&deepest<shoreLimit)
  }
})

test('No wave trough crosses the wet mask over the nearshore sampling windows',()=>{
  const samples=[]
  for(const [x,z] of [[3682,1321],[212,11704]]){
    const measured=(a,b)=>{
      let shallow=-ground(a,b)
      const depth=shallow
      for(const [u,v] of shoreEdges)shallow=Math.min(shallow,-ground(a+4*u,b+4*v))
      return T.MathUtils.smoothstep(depth,1.45,12)*T.MathUtils.smoothstep(shallow,.04,.81)
    }
    for(let u=x-191.75;u<x+192;u+=.5)for(let v=z-127.75;v<z+128;v+=.5){
      const bed=ground(u,v)
      if(bed>=0||bed< -1)continue
      const a=Math.floor(u/4)*4,b=Math.floor(v/4)*4,dx=(u-a)/4,dz=(v-b)/4
      const upper=dx+dz>1
      const triangle=[[a+4,b,upper?1-dz:dx],[a,b+4,upper?1-dx:dz],
        [a+(upper?4:0),b+(upper?4:0),Math.abs(1-dx-dz)]]
      samples.push([bed,triangle.map(([x,z,w])=>[x,z,w*measured(x,z)])])
    }
  }
  assert.ok(samples.length>12000)
  for(let j=0;j<31;j++)for(const [bed,triangle] of samples){
    let wave=0
    for(const [x,z,k] of triangle)if(k)wave+=k*swellHeight(x,z,j*.4)
    assert.ok(wave>bed)
  }
})
