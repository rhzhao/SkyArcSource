import assert from 'node:assert/strict'
import {resolve} from 'node:path'
import {build} from 'esbuild'
import {openBrowser} from './chrome.mjs'

// node tests/shoreline.mjs [path/to/0.4]
// The 384 x 256 m windows are inside separate terrain patches. Pixel
// centres sample the same world points on both sides of every LOD switch.
const beaches=[['east',3682,1321],['south',212,11704],['inlet',1100,-2464],['island',2380,3500],['quay',3020,158],['cape',1192,354],['sands',1570,347],['lagoon',1848,295]]
const cases=process.argv[2]?[['baseline',resolve(process.argv[2])]]:[]
cases.push(['current',process.cwd()])
const probe=String.raw`
  import * as T from 'three'
  import {World,ground} from './src/world.js'
  import {Lighting} from './src/lighting.js'
  const light=new Lighting(),scene=new T.Scene(),world=new World(scene,light)
  light.u.uTime.value=0
  light.u.uClouds.value=0
  const width=768,height=512
  const renderer=new T.WebGLRenderer({antialias:false})
  const target=new T.WebGLRenderTarget(width,height)
  renderer.setRenderTarget(target)
  const gl=renderer.getContext()
  const camera=new T.OrthographicCamera(-192,192,128,-128,.5,2400)
  camera.up.set(0,0,-1)
  camera.layers.set(5)
  world.sea.layers.enable(5)

  // Keep both production vertex shaders, depth tests and fragment discards.
  // Only replace their final output. Red = terrain, green = water.
  // Blue and alpha record the shader's depth in millimetres, capped at 65 m.
  function mask(material,output){
    const shader=material.fragmentShader
    material.fragmentShader=shader.replace(/gl_FragColor\s*=\s*[^;]+;\s*}\s*$/,output+'}')
    if(shader===material.fragmentShader)throw Error('Missing final colour assignment')
    material.needsUpdate=true
  }
  mask(world.patches[0].material,'gl_FragColor=vec4(1.,0.,0.,1.);')
  mask(world.sea.material,'float mm=floor(clamp(depth,0.,65.)*1000.+.5);'+
    'gl_FragColor=vec4(0.,1.,floor(mm/256.)/255.,mod(mm,256.)/255.);')

  function measure([name,x,z]){
    const patch=world.patches.find(p=>Math.abs(x-p.position.x)<832&&Math.abs(z-p.position.z)<896)
    if(!patch)throw Error('Probe must fit inside one terrain patch')
    patch.layers.enable(5)
    camera.position.set(x,1000,z);camera.lookAt(x,0,z)
    camera.updateMatrixWorld()
    const observer=new T.Vector3()
    function draw(distance){
      // Move only the LOD observer. Renderer, camera and clip planes stay fixed.
      observer.set(patch.position.x-distance,1000,patch.position.z)
      world.update(observer,camera.position)
      renderer.render(scene,camera)
      if(renderer.info.render.calls!==2)throw Error('Expected only sea and terrain')
      const pixels=new Uint8Array(width*height*4)
      renderer.readRenderTargetPixels(target,0,0,width,height,pixels)
      if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL readback failed')
      let land=0,holes=0
      for(let i=0;i<pixels.length;i+=4){
        if(pixels[i]+pixels[i+1]!==255)holes++
        land+=pixels[i]===255
      }
      return {pixels,land,holes,lod:world.grid.indexOf(patch.geometry)}
    }
    world.low=false;light.u.uLow.value=0
    const near=draw(0)
    let maxHoles=near.holes,samples=0,badDepth=0,depthError=0
    let maskError=0,maxMaskHeightM=0
    for(let j=0;j<height;j++)for(let i=0;i<width;i++){
      // readRenderTargetPixels starts from the bottom left (+Z at the bottom).
      const k=(j*width+i)*4
      const y=ground(x-192+(i+.5)*.5,z+128-(j+.5)*.5)
      const land=near.pixels[k]===255
      // At zero elevation the two surfaces coincide. Track the largest
      // vertical discrepancy separately from the strict pixel count.
      if(land!==(y>0)){
        maskError++
        maxMaskHeightM=Math.max(maxMaskHeightM,Math.abs(y))
      }
      if(!land&&y<0&&y>=-20){
        const error=Math.abs((near.pixels[k+2]*256+near.pixels[k+3])*.001+y)
        samples++;depthError+=error
        if(error>.1)badDepth++
      }
    }
    const transitions=[]
    for(const low of [false,true]){
      world.low=low;light.u.uLow.value=+low
      for(const distance of low?[3200,4600,13400]:[5900,9400,13400]){
        const before=draw(distance-1),after=draw(distance+1)
        let changed=0
        for(let i=0;i<before.pixels.length;i+=4)changed+=before.pixels[i]!==after.pixels[i]
        maxHoles=Math.max(maxHoles,before.holes,after.holes)
        transitions.push({low,distance,lod:[before.lod,after.lod],changed})
      }
    }
    patch.layers.disable(5)
    return {name,x,z,pixels:width*height,land:near.land,maxHoles,maskError,
      maxMaskHeightM:+maxMaskHeightM.toFixed(5),shallowSamples:samples,depthErrorsOver10cm:badDepth,meanDepthErrorM:+(depthError/samples).toFixed(4),
      transitions,maxChanged:Math.max(...transitions.map(t=>t.changed))}
  }
  window.shoreline=sites=>sites.map(measure)
`
const rows=[],errors=[]
const browser=await openBrowser()
try{
  for(const [revision,root] of cases){
    const bundle=await build({stdin:{contents:probe,resolveDir:root},write:false,
      bundle:true,format:'iife',loader:{'.bin':'binary','.mesh':'binary'}})
    const page=await browser.newPage()
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,1800))})
    await page.addScriptTag({content:bundle.outputFiles[0].text})
    const results=await page.evaluate(sites=>window.shoreline(sites),revision==="current"?beaches:beaches.slice(0,2)).catch(e=>{
      assert.deepEqual(errors,[])
      throw e
    })
    rows.push(...results.map(row=>({revision,...row})))
    await page.close()
  }
}finally{await browser.close()}

console.log(JSON.stringify(rows,null,2))
assert.deepEqual(errors,[])
for(const row of rows){
  const id=row.revision+' '+row.name
  assert.ok(row.land>10000&&row.land<row.pixels-10000&&row.shallowSamples>1000,id+' invalid coverage')
  assert.equal(row.maxHoles,0,id+' missing surface coverage')
  assert.ok(row.maskError<row.pixels*.001&&row.maxMaskHeightM<.02,id+' incorrect camera registration')
  if(row.revision==='baseline'){
    assert.ok(row.transitions.every(t=>t.changed>0&&t.lod[0]!==t.lod[1]),id+' did not reproduce LOD drift')
  }else{
    assert.equal(row.maxChanged,0,id+' moving coastline')
    assert.ok(row.depthErrorsOver10cm<row.shallowSamples*.001,id+' shallow water depth mismatch')
  }
}
