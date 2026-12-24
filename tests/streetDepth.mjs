// Render the built city's opaque meshes in both batch orders. On equal
// depth the last surface wins. Disable MSAA and post effects to isolate
// 24-bit depth ties between terrain, roadways and building batches.
import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import assert from 'node:assert/strict'

const program=`
  import * as T from 'three'
  import {Lighting} from './src/lighting.js'
  import {World,floor,ground,random} from './src/world.js'
  import {buildCity} from './src/districts.js'
  import {sceneNear} from './src/precision.js'
  const renderer=new T.WebGLRenderer({antialias:false,preserveDrawingBuffer:true})
  const width=1440,height=864
  renderer.setSize(width,height)
  renderer.sortObjects=false
  const gl=renderer.getContext()
  const light=new Lighting(),scene=new T.Scene(),camera=new T.PerspectiveCamera(49,width/height,.38,42000)
  const world=new World(scene,light)
  const {city,roofTiles,updateCity}=buildCity(scene,light,null,[],ground,random)
  scene.clear()
  light.set(1);light.u.uTime.value=0;light.u.uPlane.value.set(0,-100,0)
  const groups=[...world.patches,...city.children,...roofTiles]
  function frame(reverse){
    scene.clear()
    for(const item of reverse?groups.slice().reverse():groups)scene.add(item)
    renderer.render(scene,camera)
    const pixels=new Uint8Array(width*height*4)
    gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
    return pixels
  }
  window.check=([name,eye,target])=>{
    camera.position.set(...eye);camera.lookAt(...target)
    world.update(camera.position,camera.position)
    updateCity(camera.position,false)
    const agl=eye[1]-floor(eye[0],eye[2])
    for(const tile of roofTiles){
      const sphere=tile.boundingSphere
      tile.visible=sphere.center.distanceTo(camera.position)<sphere.radius+(tile.userData.range??1790)
    }
    function measure(near){
      camera.near=near;camera.updateProjectionMatrix();camera.updateMatrixWorld()
      const a=frame(false),b=frame(true)
      let changed=0,visible=0
      for(let i=0;i<a.length;i+=4){
        const jump=Math.max(Math.abs(a[i]-b[i]),Math.abs(a[i+1]-b[i+1]),Math.abs(a[i+2]-b[i+2]))
        changed+=Number(jump>0);visible+=Number(jump>12)
      }
      return {near,changed,visible}
    }
    const baseline=measure(.38),current=measure(sceneNear(agl))
    return {name,pixels:width*height,depthBits:gl.getParameter(gl.DEPTH_BITS),error:gl.getError(),baseline,current}
  }
`
const bundle=await build({stdin:{contents:program,resolveDir:process.cwd()},bundle:true,write:false,loader:{'.bin':'binary','.mesh':'binary'}})
const browser=await openBrowser(),errors=[]
try{
  const page=await browser.newPage()
  page.on('pageerror',e=>errors.push(String(e)))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,630))})
  await page.addScriptTag({content:bundle.outputFiles[0].text})
  const tests=[
    ['city',[2600,3000,-930],[2500,0,-3000]],
    ['river',[1525,516,-2000],[2400,22,-2930]],
    ['avenue',[2188,58,-2850],[2210,45,-3130]],
    ['quay',[2298,53,-2401],[2600,23,-2380]],
    ['town',[1713,330,-141],[2130,31,-763]],
    ['coast',[18,1215,-1740],[2130,22,-2680]]
  ]
  const results=[]
  for(const entry of tests)results.push(await page.evaluate(v=>window.check(v),entry))
  assert.deepEqual(errors,[])
  const sum=key=>results.reduce((n,row)=>n+row[key].visible,0)
  console.log(JSON.stringify({results,totalFixedNear:sum('baseline'),totalAdaptive:sum('current')},null,2))
  for(const row of results)assert.equal(row.error,0)
  assert.ok(sum('current')<sum('baseline'))
}finally{await browser.close()}
