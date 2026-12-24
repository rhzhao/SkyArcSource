import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'
import {resolve,join} from 'node:path'
import {readFileSync,writeFileSync} from 'node:fs'
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb'),esbuild=createRequire(join(web,'package.json'))('esbuild')
const out='reports/096/catalog/'
await esbuild.build({entryPoints:['tools/atlas/catalog/viewer.js'],bundle:true,format:'esm',nodePaths:[join(web,'node_modules')],minify:true,banner:{js:'/*! '+readFileSync(join(web,'node_modules/three/LICENSE'),'utf8')+' */'},outfile:out+'viewer.js'})
const {openBrowser}=await import(pathToFileURL(join(web,'tests/chrome.mjs')))
const browser=await openBrowser()
try{
 const p=await browser.newPage()
 p.on('pageerror',e=>console.log(e.message))
 p.on('console',m=>{if(m.type()==='error')console.log(m.text())})
 await p.goto('http://127.0.0.1:8766/index.json')
 const list=JSON.parse(readFileSync(out+'index.json'))
 await p.evaluate(async()=>{
  const {viewer,source}=await import('/viewer.js')
  const cv=document.createElement('canvas')
  const view=viewer(cv)
  view.resize(540,390)
  window.thumbnail=async a=>{
   const model=(await source(a))(0,!!a.hd),stats=view.show(a,model)
   const result=cv.toDataURL('image/webp',.925)
   return [result.slice(result.indexOf(',')+1),stats]
  }
 })
 let all={}
 for(const a of list){
  if(a.kind==='sheet')continue
  const [bytes,stats]=await p.evaluate(a=>window.thumbnail(a),a)
  if(!stats.triangles||!stats.dimensions.every(Number.isFinite))throw Error(a.key)
  all[a.id]=stats
  writeFileSync(out+a.id+'.webp',Buffer.from(bytes,'base64'))
  if(a.id%40===0)console.log(a.id,a.name)
 }
 writeFileSync('.local/catalog/stats.json',JSON.stringify(all))
}finally{await browser.close()}

