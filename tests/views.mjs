import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'

// Freeze world time and pair like-for-like views for the gallery. The old
// tree must contain its own dependency folder, no changes to either build.
const locations=[
  ['coast',[3794,112,1050],[3715,11,1285],1],
  ['windpark',[-646,124,8772],[-1040,94,8430],1],
  ['ferry',[-148,49,8536],[-53,12,8420],0],
  ['buoy',[-181,8,8512],[-158,6,8490],1],
  ['boulevard',[1948,47,-2565],[1954,26,-2622],2],
  ['tarmac',[1186,30,7612],[1154,24,7470],0],
  ['meadow',[3782.7,159.15,2998.3],[3789.5,158.17,3007.9],1],
  ['alps',[4260,1720,-6340],[4870,1610,-5910],1],
  ['burner',[19,3.9,14],[0,.24,1],2],
  ['vapour',[21,11.8,7],[0,0,0],1],
  ['vapor-front',[2,2,-27],[0,0,0],1],
  ['vapor-side',[23,2,-6],[0,0,0],0],
  ['vapor-clear',[23,2,-6],[0,0,0],0]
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
      import {Atmospherics} from './src/vapour.js'
      import {Optics} from './src/optics.js'
      const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
      renderer.setSize(1680,1008)
      const gl=renderer.getContext(),pixel=new Uint8Array(4)
      const light=new Lighting(),scene=new T.Scene(),camera=new T.PerspectiveCamera(49,5/3,.38,42000)
      const world=new World(scene,light),scenery=new Scenery(scene,light),shadow=new CityShadow(scenery,light)
      const plane=new Plane(scene,light),airShadow=new AircraftShadow(plane,light),f=new Flight(floor),fx=new Atmospherics(scene,light,plane.root)
      const observer={p:camera.position,route:-1,ended:'view'}
      const optics=new Optics(light)
      light.u.uClouds.value=.86
      light.u.uTrace.value=1
      light.u.uTime.value=0
      window.capture=([name,eye,aim,sun])=>{
        light.set(sun)
        const body=name==='burner'||name.startsWith('vap')
        fx.reset()
        f.reset(name.startsWith('vapor-')?12:5)
        if(body){
          const n=name==='burner'?245:name.startsWith('vapor-')?589:580
          for(let i=0;i<n;i++)f.step()
          light.u.uTime.value=f.time
          camera.position.set(...eye).add(f.p)
          camera.lookAt(new T.Vector3(...aim).add(f.p))
          const clear=name==='burner'||name==='vapor-clear'
          for(let i=0;i<20;i++)fx.update(f,.04,false,0,clear?0:1,true,false)
          light.u.uClouds.value=clear?0:.86
        }else{
          camera.position.set(...eye);camera.lookAt(...aim)
        }
        plane.root.visible=body;plane.pose(f,false)
        light.u.uPlane.value.copy(body?f.p:new T.Vector3(0,-500,0))
        camera.fov=body?48:49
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
          if(body)fx.refract(renderer,camera)
          gl.readPixels(840,504,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
        }
        for(let i=0;i<4;i++)draw()
        renderer.render=render
        return {name,calls,triangles,...(body?{mach:f.mach,lever:f.throttle,cone:fx.amount.x}:{}),error:gl.getError(),png:renderer.domElement.toDataURL('image/png')}
      }
    `,resolveDir:root},loader:{'.bin':'binary','.mesh':'binary'},write:false,bundle:true,format:'iife'})
    const page=await browser.newPage()
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,1600))})
    await page.addScriptTag({content:result.outputFiles[0].text})
    for(const [i,loc] of locations.entries()){
      if(i>=10&&!revision)continue
      const {png,...row}=await page.evaluate(loc=>window.capture(loc),loc)
      const id=i>=10?(100+i)+'-'+row.name:(81+2*i+revision)+'-'+row.name+'-'+(revision?'after':'before')
      writeFileSync('.build/qa/'+id+'.png',Buffer.from(png.split(',')[1],'base64'))
      assert.equal(row.error,0,errors.join('\n'))
      assert.ok(row.triangles>100)
      rows.push({id,...row})
    }
    await page.close()
  }
  assert.deepEqual(errors,[])
  console.log(JSON.stringify(rows.sort((a,b)=>parseInt(a.id)-parseInt(b.id)),null,2))
}finally{await browser.close()}
