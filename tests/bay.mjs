import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
import {lookouts} from '../src/lookouts.js'

// IDs belong to locations and remain the same for partial re-renders.
const shots=['terminal','palm','crossing','harbour','campus','ocean','arcade','marina']
  .map((slug,i)=>({...lookouts[35+i],id:191+i,slug}))
const out=process.env.QA_OUT||'.build/bay',size=Number(process.env.WIDTH)||1680
const ids=process.argv.slice(2).map(Number)
const errors=[]
const bundle=await build({stdin:{contents:`
 import * as T from 'three'
 import {World,floor} from './src/world.js'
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
 const observer={p:camera.position,route:-1,ended:'view'}
 window.shoot=({eye,target,light:sun},time)=>{
   camera.position.set(...eye);camera.lookAt(...target)
   camera.near=sceneNear(eye[1]-floor(eye[0],eye[2]))
   camera.updateProjectionMatrix();camera.updateMatrixWorld()
   light.set(sun);light.u.uTime.value=time
   for(let i=0;i<3;i++){
     world.update(camera.position,camera.position)
     terrain.update(observer,false)
     shade.update(renderer,scene)
     world.reflect(renderer,scene,camera)
     lens.draw(renderer,scene,camera,false)
   }
   const src=renderer.domElement.toDataURL('image/png').split(',')[1]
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
 for(const shot of shots){
   if(ids.length&&!ids.includes(shot.id))continue
   const {src,error,size:width}=await p.evaluate(v=>window.shoot(v,4.25),shot)
   assert.deepEqual(errors,[])
   assert.equal(error,0)
   assert.equal(width,size)
   const name=shot.id+'-'+shot.slug+'.png'
   writeFileSync(out+'/'+name,Buffer.from(src,'base64'))
   console.log(name,shot.name,width,'WebGL',error)
 }
}finally{await browser.close()}
