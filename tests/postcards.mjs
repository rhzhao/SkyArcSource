import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'

// Freeze world time and pair like-for-like views for the gallery. The old
// tree must contain its own dependency folder, no changes to either build.
const locations=[
  ['terminal',[1055,146,6660],[1288,40,6190],1],
  ['district',[1510,330,-2120],[2180,154,-2900],1],
  ['woodland',[3835,220,4010],[4130,216,3680],1],
  ['summit',[3550,2000,-7080],[5620,1750,-5650],1],
  ['emerald',[-8200,1260,4610],[-6550,749,4240],1],
  ['glacier',[9500,2170,-6370],[8890,1264,-7960],0],
  ['bay',[-1680,102,3905],[-1480,34,3760],1],
  ['skyline',[1400,1800,2220],[-2400,1320,-1060],0],
  ['exterior',[1436,1944,2272],[1420,1940,2260],1],
  ['cockpit',[1160,27.33,7606.62],[1160,27.33,7500],2]
]
const cases=process.argv[2]?[[resolve(process.argv[2]),0],[process.cwd(),1]]:[[process.cwd(),1]]
const browser=await openBrowser()
const errors=[],rows=[]
mkdirSync('.build/qa',{recursive:true})
try{
  for(const [root,revision] of cases){
    const result=await build({stdin:{contents:`
      import * as T from 'three'
      import {World,floor} from './src/world.js'
      import {Lighting} from './src/lighting.js'
      import {Scenery} from './src/scenery.js'
      import {CityShadow,AircraftShadow} from './src/shadow.js'
      import {Plane} from './src/model.js'
      import {Flight} from './src/physics.js'
      import {Cockpit} from './src/cockpit.js'
      ${revision?"import {Optics} from './src/optics.js'":""}
      const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
      renderer.setSize(1680,1008)
      const gl=renderer.getContext(),pixel=new Uint8Array(4)
      const light=new Lighting(),scene=new T.Scene(),camera=new T.PerspectiveCamera(49,5/3,.38,42000)
      const world=new World(scene,light),scenery=new Scenery(scene,light),shadow=new CityShadow(scenery,light)
      const plane=new Plane(scene,light),airShadow=new AircraftShadow(plane,light),f=new Flight(floor),cockpit=new Cockpit()
      const observer={p:camera.position,route:-1,ended:'view'}
      const optics=${revision?'new Optics(light)':'null'}
      light.u.uClouds.value=.86
      light.u.uTrace.value=1
      light.u.uTime.value=3.8
      window.capture=([name,eye,aim,sun])=>{
        light.set(sun)
        const body=name==='exterior',inside=name==='cockpit'
        f.reset(inside?2:0)
        plane.root.visible=body;plane.pose(f,true)
        light.u.uPlane.value.copy(body?f.p:new T.Vector3(0,-500,0))
        camera.position.set(...eye);camera.lookAt(...aim)
        camera.fov=inside?68:body?43:49
        camera.updateProjectionMatrix();camera.updateMatrixWorld()
        let calls=0,triangles=0
        const render=renderer.render.bind(renderer)
        renderer.render=(target,cam)=>{
          render(target,cam)
          if(target===scene&&cam===camera){
            calls=renderer.info.render.calls
            triangles=renderer.info.render.triangles
          }
        }
        function draw(){
          world.update(camera.position,body?f.p:camera.position)
          scenery.update(observer,false)
          shadow.update(renderer,scene)
          airShadow.update(renderer,scene,body)
          if(optics){
            world.reflect(renderer,scene,camera)
            optics.draw(renderer,scene,camera,false)
          }else renderer.render(scene,camera)
          if(inside){
            cockpit.paint(renderer,f,camera.aspect,light,false)
            triangles+=renderer.info.render.triangles
            calls+=renderer.info.render.calls
          }
          gl.readPixels(840,504,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
        }
        for(let i=0;i<4;i++)draw()
        renderer.render=render
        return {name,calls,triangles,error:gl.getError(),png:renderer.domElement.toDataURL('image/png')}
      }
    `,resolveDir:root},loader:{'.bin':'binary','.mesh':'binary'},write:false,bundle:true,format:'iife'})
    const page=await browser.newPage()
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,1600))})
    await page.addScriptTag({content:result.outputFiles[0].text})
    for(const [i,loc] of locations.entries()){
      const {png,...row}=await page.evaluate(loc=>window.capture(loc),loc)
      const id=(51+2*i+revision)+'-'+row.name+'-'+(revision?'after':'before')
      writeFileSync('.build/qa/'+id+'.png',Buffer.from(png.split(',')[1],'base64'))
      assert.equal(row.error,0,errors.join('\n'))
      assert.ok(row.triangles>100)
      rows.push({id,...row})
    }
    await page.close()
  }
  assert.deepEqual(errors,[])
  console.log(JSON.stringify(rows.sort((a,b)=>a.id.localeCompare(b.id)),null,2))
}finally{await browser.close()}
