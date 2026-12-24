import {build} from 'esbuild'
import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'
// Fixed view, clock and track origin. Measure how much the rendered water
// actually changes at each speed and height, with no aircraft or fake wake.
const result=await build({stdin:{contents:`
import * as T from 'three'
import {World} from './src/world.js'
import {Lighting} from './src/lighting.js'
const scene=new T.Scene(),light=new Lighting(),world=new World(scene,light)
const renderer=new T.WebGLRenderer({antialias:false})
const target=new T.WebGLRenderTarget(420,640)
const camera=new T.OrthographicCamera(-26.25,26.25,40,-40,.5,240)
camera.position.set(137,102,8429);camera.up.set(0,0,-1);camera.lookAt(137,0,8429)
camera.layers.set(5);world.sea.layers.enable(5)
renderer.setRenderTarget(target)
light.u.uTime.value=3
function capture(height,speed,elapsed=0){
  world.pass.clear()
  for(let i=0;i<=180;i++){
    const t=i/60
    world.pass.tick(t,{p:{x:137,y:t<=3-elapsed?height:50,z:8394+(3-t)*speed},v:{x:0,z:-speed}})
  }
  world.update(camera.position,camera.position)
  renderer.render(scene,camera)
  const pixels=new Uint8Array(420*640*4)
  renderer.readRenderTargetPixels(target,0,0,420,640,pixels)
  if(renderer.getContext().getError())throw Error('readPixels failed')
  return pixels
}
window.check=()=>{
  const base=capture(25,240)
  const cases=[[20,240],[8,0],[16,240],[8,240],[3,240],[8,90],[8,330],[8,240,2.85]]
  return cases.map(([height,speed,elapsed=0])=>{
    const now=capture(height,speed,elapsed)
    let delta=0,changed=0
    for(let i=0;i<now.length;i+=4){
      const d=Math.abs(now[i]-base[i])+Math.abs(now[i+1]-base[i+1])+Math.abs(now[i+2]-base[i+2])
      delta+=d
      if(d>12)changed++
    }
    return {height,speed,elapsed,delta,changed}
  })
}
`,resolveDir:process.cwd()},loader:{'.bin':'binary'},bundle:true,format:'iife',write:false})
const browser=await openBrowser()
try{
  const p=await browser.newPage(),errors=[]
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,730))})
  await p.addScriptTag({content:result.outputFiles[0].text})
  const rows=await p.evaluate(()=>window.check())
  console.log(JSON.stringify(rows,null,2))
  assert.deepEqual(errors,[])
  const [limit,stopped,high,normal,low,slow,fast,faded]=rows
  for(const row of [limit,stopped,faded])assert.equal(row.delta,0)
  assert.ok(high.delta>5000&&low.delta>normal.delta&&normal.delta>high.delta)
  assert.ok(slow.delta<normal.delta&&normal.delta<fast.delta)
}finally{await browser.close()}

