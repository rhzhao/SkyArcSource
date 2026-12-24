// Isolate shading aliasing from changes to the plan, traffic and skyline.
// Both roots render the same four surfaces with their actual WebGL2 shaders.
// No PNGs or app bundles are created. Supply a 0.6 checkout as the argument
// to measure it first, or omit the argument to check just this build.
import {build} from 'esbuild'
import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'

const width=1440,height=900,step=.2
// Fractional phases avoid locking the centre paint to a single pixel row.
const phases=[[0,0],[.31,-.43],[-.39,.26]]
const source=`
  import * as T from 'three'
  import {Lighting} from './src/lighting.js'
  import {fabric,F} from './src/urbanMaterial.js'
  window.sample=({width,height,step,phases})=>{
    const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
    renderer.setClearColor(0xff00ff)
    const gl=renderer.getContext(),ext=gl.getExtension('WEBGL_debug_renderer_info')
    const device=ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL 2'
    const camera=new T.PerspectiveCamera(49,width/height,.38,42000)
    const light=new Lighting()
    light.u.uTime.value=0
    light.u.uPlane.value.set(0,-500,0)
    const out={}
    function frame(scene,w,h,dx,dy){
      // An off-axis sub-frustum gives the same pixel footprint as the full
      // display, without a postprocessing resize or a moving sun.
      camera.setViewOffset(width,height,(width-w)/2+dx,(height-h)/2+dy,w,h)
      renderer.render(scene,camera)
      const data=new Uint8Array(w*h*4),y=new Float32Array(w*h)
      gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data)
      for(let i=0;i<y.length;i++){
        const j=i*4
        if(data[j]===255&&data[j+1]===0&&data[j+2]===255)throw Error('Crop left the test surface')
        y[i]=data[j]*.2126+data[j+1]*.7152+data[j+2]*.0722
      }
      return y
    }
    for(const name of ['road','roof','glass','brick']){
      const street=name==='road',top=street||name==='roof'
      const scene=new T.Scene(),kit=fabric(scene,light)
      const x=2220,z=-3070,y=street?22.66:102
      if(street){
        const path=Array.from({length:41},(_,i)=>({x,y,z:z+(i-20)*6}))
        kit.ribbon(path,19.6,y,24)
      }else if(top)kit.add(x,y-1,z,96,2,84,[.47,.49,.54],F.slate)
      else kit.add(x,y,z+22,72,142,44,name==='glass'?[.22,.35,.44]:[.67,.39,.27],name==='glass'?F.curtain:F.brick)
      kit.finish()
      let pairs=0,total=0,energy=0,large=0,bend=0,triples=0,min=255,max=0,repeatMax=0
      for(const distance of [270,580,1040]){
        const focal=.5*height/Math.tan(camera.fov*Math.PI/360)
        const w=Math.floor((street?15:51)*focal/distance)
        const h=Math.floor((street?70:top?38:86)*focal/distance)
        const dir=top?new T.Vector3(0,.71,-.7):new T.Vector3(-.23,.11,-1)
        renderer.setSize(w,h,false)
        camera.position.set(x,y,z).addScaledVector(dir.normalize(),distance)
        camera.lookAt(x,y,z)
        for(const sun of [1,2])for(const [u0,v0] of phases){
          light.set(sun)
          const ref=frame(scene,w,h,u0,v0)
          const still=frame(scene,w,h,u0,v0)
          for(let i=0;i<ref.length;i++) {
            repeatMax=Math.max(repeatMax,Math.abs(ref[i]-still[i]))
            min=Math.min(min,ref[i]);max=Math.max(max,ref[i])
          }
          for(const [dx,dy] of [[step,0],[0,step]]){
            const a=frame(scene,w,h,u0-dx,v0-dy),b=frame(scene,w,h,u0+dx,v0+dy)
            for(let i=0;i<ref.length;i++){
              const u=ref[i]-a[i],v=b[i]-ref[i]
              total+=Math.abs(u)+Math.abs(v)
              energy+=u*u+v*v
              large+=(Math.abs(u)>12)+(Math.abs(v)>12)
              // A linear change under a smooth pan has zero second difference.
              bend+=Math.abs(v-u);triples++;pairs+=2
            }
          }
        }
      }
      const round=x=>Number(x.toFixed(4))
      out[name]={pairs,meanAbs:round(total/pairs),rms:round(Math.sqrt(energy/pairs)),
        jumpsOver12Percent:round(100*large/pairs),meanAbsSecond:round(bend/triples),
        stillMax:round(repeatMax),range:round(max-min)}
    }
    const error=gl.getError()
    renderer.dispose()
    return {device,error,surfaces:out}
  }
`
const browser=await openBrowser()
async function sample(root){
  const {outputFiles}=await build({stdin:{contents:source,resolveDir:root},
    loader:{'.bin':'binary','.mesh':'binary'},write:false,bundle:true,format:'iife'})
  const page=await browser.newPage(),errors=[]
  try{
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,1800))})
    await page.addScriptTag({content:outputFiles[0].text})
    const result=await page.evaluate(opts=>window.sample(opts),{width,height,step,phases})
    assert.deepEqual(errors,[])
    assert.equal(result.error,0)
    for(const s of Object.values(result.surfaces)){
      assert.ok(s.range>8&&s.pairs>0,'insufficient rendered contrast')
      assert.ok(s.stillMax<=1,'frozen camera flicker')
    }
    return {version:JSON.parse(readFileSync(resolve(root,'package.json'))).version,...result}
  }finally{await page.close()}
}
try{
  const before=process.argv[2]?await sample(resolve(process.argv[2])):undefined
  const after=await sample(process.cwd())
  const reduction={}
  if(before){
    assert.equal(before.device,after.device)
    for(const [name,s] of Object.entries(after.surfaces)){
      const b=before.surfaces[name]
      assert.equal(s.pairs,b.pairs)
      assert.ok(s.meanAbsSecond<=b.meanAbsSecond*1.05,name+' subpixel ripple increased')
      assert.ok(s.jumpsOver12Percent<=b.jumpsOver12Percent*1.05+.05,name+' large jumps increased')
      reduction[name]=Number((100*(1-s.meanAbsSecond/b.meanAbsSecond)).toFixed(2))
    }
  }
  console.log(JSON.stringify({width,height,stepPx:step,phases,distancesM:[270,580,1040],sky:['noon','dusk'],
    units:'8-bit RGB luma. Adjacent-frame changes at 0.2 px and absolute second differences over three samples.',
    scope:'Fixed single-surface interior crops. Excludes silhouettes, surface intersections, vehicles, postprocessing and shadow animation.',
    before,after,meanAbsSecondReductionPercent:before&&reduction},null,2))
}finally{await browser.close()}
