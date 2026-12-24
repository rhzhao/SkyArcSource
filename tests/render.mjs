// Repeat exactly the same flight frames in both modes. One synchronous pixel
// read per frame in the TEST ONLY makes this a combined CPU+GPU+readback cost.
import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import {mkdirSync,writeFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const out=process.env.QA_OUT||'.build/qa'
mkdirSync(out,{recursive:true})
const browser=await openBrowser()
const url=pathToFileURL(resolve('dist/index.html')).href
try{
  const page=await browser.newPage({viewport:{width:1280,height:800}})
  page.on('pageerror',e=>console.error(e.message))
  await page.addInitScript(()=>{
    // Deterministic timestamps for the rendering comparison, isolated from the
    // independent real-time test in browser.mjs.
    window.requestAnimationFrame=f=>{window.nextFrame=f;return 1}
  })
  await page.goto(url)
  const result=await page.evaluate(()=>{
    const el=id=>document.getElementById(id),canvas=el('scene')
    const press=k=>window.dispatchEvent(new KeyboardEvent('keydown',{code:k}))
    const set=(name,i)=>document.querySelector('[data-setting='+name+'][data-value="'+i+'"]').click()
    const gl=canvas.getContext('webgl2')
    const info=gl.getExtension('WEBGL_debug_renderer_info')
    const device=info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):'WebGL 2'
    // Hangar, frozen time. Capture two comparable frames as PNGs for QA.
    const photos=[],pixels=[],samples=[[],[]]
    const px=new Uint8Array(4)
    const draw=stamp=>{window.nextFrame(stamp);gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px)}
    const stamp=performance.now()+50
    el('settings').click()
    set('quality',2)
    for(let i=0;i<2;i++){
      set('trace',i+1)
      draw(stamp+100*i)
      const buf=new Uint8Array(canvas.width*canvas.height*4)
      gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,buf)
      pixels.push(buf)
      photos.push(canvas.toDataURL('image/png').split(',')[1])
    }
    let changed=0
    for(let i=0;i<pixels[0].length;i+=4){
      if(Math.abs(pixels[0][i]-pixels[1][i])+Math.abs(pixels[0][i+1]-pixels[1][i+1])+Math.abs(pixels[0][i+2]-pixels[1][i+2])>7)changed++
    }
    el('ok').click()
    el('play').click()
    // ABBA order reduces bias from shader warmup and machine temperature.
    for(const i of [0,1,1,0]){
      press('Escape');el('options').click()
      set('trace',i+1)
      el('ok').click()
      press('KeyR')
      const start=performance.now()
      for(let j=0;j<92;j++){
        const then=performance.now()
        draw(start+(j+1)*(1000/60))
        if(j>=20)samples[i].push(performance.now()-then)
      }
    }
    const stats=samples.map(list=>{
      list.sort((a,b)=>a-b)
      const ms=x=>Number(x.toFixed(2))
      return {frames:list.length,mean:ms(list.reduce((a,b)=>a+b,0)/list.length),median:ms(list[Math.floor(list.length/2)]),p95:ms(list[Math.floor(.95*list.length)])}
    })
    return {device,size:[canvas.width,canvas.height],changedPixels:changed,off:stats[0],on:stats[1],error:gl.getError(),photos}
  })
  const {photos,...data}=result
  console.log(JSON.stringify(data,null,2))
  assert.equal(data.error,0)
  assert.ok(data.changedPixels>200,'Reflection pass must visibly affect the render')
  for(const [i,name] of ['21-rt-off','22-rt-on'].entries())writeFileSync(out+'/'+name+'.png',Buffer.from(photos[i],'base64'))
}finally{await browser.close()}
