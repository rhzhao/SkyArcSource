import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import assert from 'node:assert/strict'

// Measuring camera behind the plane, looking down its flight path. Keep the detector fixed when changing speed,
// altitude, and bank. Only the real airborne layers contribute to the target.
const bundle=await build({stdin:{contents:`
 import * as T from 'three'
 import {Lighting} from './src/lighting.js'
 import {SeaPass} from './src/seaPass.js'
 import {FlightSpray} from './src/flightSpray.js'
 import {Scenery} from './src/scenery.js'
 import {World} from './src/world.js'
 import {lookouts} from './src/lookouts.js'
 import {CityShadow} from './src/shadow.js'
 const scene=new T.Scene(),light=new Lighting(),spray=new FlightSpray(scene,light)
 const renderer=new T.WebGLRenderer({antialias:false})
 const target=new T.WebGLRenderTarget(600,300)
 const camera=new T.OrthographicCamera(-40,40,30,-10,.25,385)
 camera.position.set(137,0,8680);camera.lookAt(137,0,8400)
 function read(view,source,rt=target){
   renderer.setRenderTarget(rt)
   renderer.render(source,view)
   const a=new Uint8Array(rt.width*rt.height*4)
   renderer.readRenderTargetPixels(rt,0,0,rt.width,rt.height,a)
   if(renderer.getContext().getError()!==0)throw Error('WebGL readback failed')
   return a
 }
 function measure(y,speed,bank,elapsed,mask=7,pitch=0){
   const p=new SeaPass(()=>-60)
   const q=new T.Quaternion().setFromEuler(new T.Euler(pitch,0,bank,'YXZ'))
   for(let i=0;i<=60;i++){
     const t=i/120
     p.tick(t,{p:{x:137,y,z:8400+(.5-t)*speed},v:{x:0,y:0,z:-speed},q})
   }
   light.u.uTime.value=.5+elapsed
   spray.update(p,.5+elapsed,camera.position)
   spray.layers.forEach((l,i)=>{l.visible=l.visible&&!!(mask&(1<<i))})
   const a=read(camera,scene)
   let left=0,right=0,high=0,spread=0,energyY=0
   for(let i=0;i<a.length;i+=4){
     const x=(i/4)%600-299.5,h=Math.floor(i/2400)/7.5-10
     if(h<=0)continue
     const weight=a[i+1]
     if(x<0)left+=weight;else right+=weight
     if(h>3)high+=weight
     energyY+=weight*h;spread+=Math.abs(x/7.5)*weight
   }
   const total=left+right
   return {y,speed,bank,pitch,elapsed,mask,left,right,high,total,
     meanHeight:+(energyY/(total||1)).toFixed(3),radius:+(spread/(total||1)).toFixed(3)}
 }
 window.testSpray=()=>[
   measure(20,240,0,0),measure(8,0,0,0),
   measure(16,240,0,0),measure(8,240,0,0),measure(3,240,0,0),
   measure(8,90,0,0),measure(8,330,0,0),
   measure(7,240,.55,0),measure(7,240,-.55,0),
   measure(8,240,0,.01,1),measure(8,240,0,.01,2),
   measure(8,240,0,.2,4),measure(8,240,0,.87,4),
   measure(8,240,0,1.65,4),measure(8,240,0,2.13),
   measure(8,240,0,0,7,-.19),measure(8,240,0,0,7,.19)
 ]
 window.testRadiance=()=>{
   const area=new T.Scene(),world=new World(area,light),buildings=new Scenery(area,light)
   const rt=new T.WebGLRenderTarget(800,480)
   const spot=lookouts[57],cam=new T.PerspectiveCamera(49,5/3,.38,42000)
   cam.position.set(...spot.eye);cam.lookAt(...spot.target);cam.updateMatrixWorld()
   light.set(spot.light);light.u.uTime.value=4.25
   world.update(cam.position,cam.position)
   buildings.update({p:cam.position,ended:'test',route:-1},false)
   const shadow=new CityShadow(buildings,light)
   shadow.update(renderer,area)
   function capture(gi,trace){
     light.u.uGI.value=gi;light.u.uTrace.value=trace
     return read(cam,area,rt)
   }
   function compare(a,b){
     let sum=0,visible=0,any=0
     for(let i=0;i<a.length;i+=4){
       let delta=0
       for(let j=i;j<i+3;j++)delta+=Math.abs(a[j]-b[j])
       if(delta>0)any++
       if(delta>=12)visible++
       sum+=delta
     }
     return {pixels:a.length/4,any,visible,sum}
   }
   const a=capture(0,0),b=capture(1,0),c=capture(1,1),d=capture(0,0)
   return {...buildings.radiance,...world.alpine.coast.cove,gi:compare(a,b),trace:compare(b,c),restored:compare(a,d)}
 }
`,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',loader:{'.bin':'binary','.mesh':'binary'}})
const browser=await openBrowser()
try{
  const p=await browser.newPage(),errors=[]
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,690))})
  p.on('pageerror',e=>errors.push(e.message))
  await p.addScriptTag({content:bundle.outputFiles[0].text})
  const spray=await p.evaluate(()=>window.testSpray())
  const lighting=await p.evaluate(()=>window.testRadiance())
  console.log(JSON.stringify({spray,lighting},null,2))
  assert.deepEqual(errors,[])
  const [cut,stop,high,medium,low,slow,fast,l,r,sheets,drops,young,old,last,end,down,up]=spray
  assert.equal(cut.total+stop.total+end.total,0)
  assert.ok(low.total>medium.total&&medium.total>high.total&&high.total>0)
  assert.ok(slow.total<medium.total&&medium.total<fast.total)
  assert.ok(l.left>2*l.right&&2*r.left<r.right)
  assert.ok(sheets.high>0&&drops.high>0)
  assert.ok(young.total>old.total&&old.total>last.total&&last.total>0)
  assert.ok(old.radius>young.radius&&up.meanHeight>down.meanHeight)
  assert.ok(lighting.gi.visible>1000&&lighting.trace.visible>1000)
  assert.equal(lighting.restored.sum,0)
}finally{await browser.close()}
