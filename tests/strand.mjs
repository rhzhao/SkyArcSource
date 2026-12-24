import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
import {lookouts} from '../src/lookouts.js'

// IDs belong to locations and remain the same for partial re-renders.
const shots=['headland','wheel','park','pools','orchard','beach','reef','offshore','crests','flyby']
  .map((slug,i)=>({...lookouts[43+i],id:205+i,slug}))
Object.assign(shots.at(-1),{name:'贴海逐浪',light:1,fly:true})
const film=process.argv.includes('--film')
const out=film?'.build/film':process.env.QA_OUT||'.build/strand',size=film?1440:Number(process.env.WIDTH)||1680
const ids=process.argv.slice(2).map(Number)
const errors=[]
const bundle=await build({stdin:{contents:`
 import * as T from 'three'
 import {World,floor} from './src/world.js'
 import {Plane} from './src/model.js'
 import {Flight} from './src/physics.js'
 import {Lighting} from './src/lighting.js'
 import {Scenery} from './src/scenery.js'
 import {CityShadow} from './src/shadow.js'
 import {Optics} from './src/optics.js'
 import {sceneNear} from './src/precision.js'
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(49,5/3,.38,42000)
 const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
 renderer.setSize(${size},${Math.round(size*.6)})
 const gl=renderer.getContext(),light=new Lighting(),world=new World(scene,light)
 const terrain=new Scenery(scene,light),shade=new CityShadow(terrain,light),lens=new Optics(light)
 light.u.uPlane.value.set(0,-800,0)
 light.u.uClouds.value=.86
 light.u.uTrace.value=1
 const plane=new Plane(scene,light),flight=new Flight(floor,15)
 plane.root.visible=false
 const observer={p:camera.position,route:-1,ended:'view'}
 window.shoot=({eye,target,light:sun,fly,id},time,motion=null)=>{
   if(motion!==null&&!fly){
     const a=(motion-.5)*(id===205?.19:id===207?.29:.079)
     const x=eye[0]-target[0],z=eye[2]-target[2]
     eye=[target[0]+x*Math.cos(a)+z*Math.sin(a),eye[1],target[2]+z*Math.cos(a)-x*Math.sin(a)]
   }
   if(fly){
     flight.reset(15)
     world.pass.clear()
     for(let i=0;i<Math.round(120*time);i++){
       flight.step({})
       if(!(i%2))world.pass.tick((i+1)/120,flight)
     }
     world.pass.tick(time,flight)
     plane.root.visible=true
     const {x,y,z}=flight.p
     const look=motion===null?0:motion-.5
     eye=[x+34+look*15,y+12+look*2,z+25-look*22];target=[x,y*.51,z+9]
     light.u.uPlane.value.copy(flight.p)
   }
   camera.position.set(...eye);camera.lookAt(...target)
   camera.near=sceneNear(eye[1]-floor(eye[0],eye[2]))
   camera.updateProjectionMatrix();camera.updateMatrixWorld()
   light.set(sun);light.u.uTime.value=time
   if(fly)plane.pose(flight,false)
   for(let i=0;i<(motion===null?3:1);i++){
     world.update(camera.position,camera.position)
     terrain.update(observer,false)
     shade.update(renderer,scene)
     world.reflect(renderer,scene,camera)
     lens.draw(renderer,scene,camera,false)
   }
   const src=renderer.domElement.toDataURL(motion===null?'image/png':'image/jpeg',.963).split(',')[1]
   return {src,error:gl.getError(),size:gl.drawingBufferWidth}
 }
`,resolveDir:resolve(process.env.QA_TREE||'.')},loader:{'.bin':'binary','.mesh':'binary'},bundle:true,write:false,format:'iife'})
const browser=await openBrowser()
try{
 mkdirSync(out,{recursive:true})
 const p=await browser.newPage()
 p.on('pageerror',e=>errors.push(e.message))
 p.on('console',m=>{if(m.type()==='error'&&errors.length<3)errors.push(m.text().slice(0,2000))})
 await p.addScriptTag({content:bundle.outputFiles[0].text})
 assert.deepEqual(errors,[])
 if(film){
   let index=0
   for(const [id,n,start] of [[205,72,2],[207,72,3],[210,66,2.8],[211,84,2.48],[213,54,2.9],[214,102,2.3]]){
     for(let j=0;j<n;j++){
       const row=await p.evaluate(([v,t,u])=>window.shoot(v,t,u),[shots[id-205],start+j/30,j/(n-1)])
       assert.deepEqual(errors,[]);assert.equal(row.error,0)
       writeFileSync(out+'/215-'+String(index++).padStart(3,'0')+'.jpg',Buffer.from(row.src,'base64'))
     }
     console.log(id,index,'frames completed')
   }
   assert.equal(index,450)
 }else for(const shot of shots){
   if(ids.length&&!ids.includes(shot.id))continue
   const {src,error,size:width}=await p.evaluate(([v,t])=>window.shoot(v,t),[shot,+(process.env.TIME||4.25)])
   assert.deepEqual(errors,[])
   assert.equal(error,0)
   assert.equal(width,size)
   const name=shot.id+'-'+shot.slug+'.png'
   writeFileSync(out+'/'+name,Buffer.from(src,'base64'))
   console.log(name,shot.name,width,'WebGL',error)
 }
}finally{await browser.close()}
