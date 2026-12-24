import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'

// Optional argument is an unmodified baseline source tree with dependencies.
// Both builds share exactly the same camera, sky and resolution.
const locations=[
  ['airport',[1055,146,6660],[1288,40,6190]],
  ['city',[1880,310,-2410],[2210,75,-2840]],
  ['hills',[3835,220,4010],[4130,216,3680]]
]
const cases=process.argv[2]?[[resolve(process.argv[2]),0],[process.cwd(),1]]:[[process.cwd(),1]]
const browser=await openBrowser()
const errors=[],rows=[]
mkdirSync('.build/legacy-ground',{recursive:true})
try{
  for(const [root,revision] of cases){
    const result=await build({stdin:{contents:`
      import * as T from 'three'
      import {World} from './src/world.js'
      import {Lighting} from './src/lighting.js'
      import {Scenery} from './src/scenery.js'
      import {CityShadow} from './src/shadow.js'
      const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
      renderer.setSize(1440,864)
      const gl=renderer.getContext(),pixel=new Uint8Array(4)
      const light=new Lighting(),scene=new T.Scene(),camera=new T.PerspectiveCamera(49,5/3,.48,49000)
      const world=new World(scene,light),scenery=new Scenery(scene,light),shadow=new CityShadow(scenery,light)
      light.set(1);light.u.uClouds.value=.86
      const f={p:camera.position,route:0}
      window.capture=([name,eye,aim],low)=>{
        camera.position.set(...eye);camera.lookAt(...aim)
        world.low=low;light.u.uLow.value=+low
        function draw(){
          world.update(camera.position,f.p);scenery.update(f,low);shadow.update(renderer,scene)
          renderer.render(scene,camera)
          gl.readPixels(720,432,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
        }
        for(let i=0;i<6;i++)draw()
        const t=[]
        for(let i=0;i<15;i++){
          const start=performance.now();draw();t.push(performance.now()-start)
        }
        t.sort((a,b)=>a-b)
        const {calls,triangles}=renderer.info.render
        return {name,low,ms:+t[7].toFixed(2),calls,triangles,geometries:renderer.info.memory.geometries,
          error:gl.getError(),png:low?null:renderer.domElement.toDataURL('image/png')}
      }
      window.travel=()=>{
        let max=0
        for(let n=0;n<80;n++){
          f.p.set(2800+60*n,500,3900+120*Math.sin(n*.15))
          scenery.update(f,n%10<2)
          max=Math.max(max,scene.children.length)
        }
        return {max,final:scene.children.length}
      }
    `,resolveDir:root},loader:{'.bin':'binary','.mesh':'binary'},write:false,bundle:true,format:'iife'})
    const page=await browser.newPage()
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
    await page.addScriptTag({content:result.outputFiles[0].text})
    for(const low of [false,true])for(const [i,loc] of locations.entries()){
      const {png,...row}=await page.evaluate(([loc,low])=>window.capture(loc,low),[loc,low])
      const id=(43+2*i+revision)+'-'+row.name+'-'+(revision?'after':'before')
      if(png)writeFileSync('.build/legacy-ground/'+id+'.png',Buffer.from(png.split(',')[1],'base64'))
      assert.equal(row.error,0,errors.join('\n'))
      rows.push({id,...row})
    }
    const count=await page.evaluate(()=>window.travel())
    assert.equal(count.final,count.max)
    await page.close()
  }
  assert.deepEqual(errors,[])
  console.log(JSON.stringify(rows.sort((a,b)=>a.id.localeCompare(b.id)||a.low-b.low),null,2))
}finally{await browser.close()}
