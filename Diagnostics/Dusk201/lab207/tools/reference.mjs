// Regenerate or verify the reference with the actual SkyArcWeb 0.7.4 code.
// Requires the sibling Web project with its original npm dependencies.
import {readFileSync,writeFileSync,readdirSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
import {runInThisContext} from 'node:vm'
import {createRequire} from 'node:module'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL('..',import.meta.url)))
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb')
const pkg=resolve(web,'package.json'),requireWeb=createRequire(pkg)
const sha=b=>createHash('sha256').update(b).digest('hex')
const flags=new Set(process.argv.slice(2))
const write=flags.has('--write')
if(write&&!flags.has('--chrome'))throw Error('Writing a reference requires --chrome')
assert.equal(JSON.parse(readFileSync(pkg)).version,'0.7.4')
const {build}=requireWeb('esbuild')
const files={}
const result=await build({entryPoints:['tools/web-source.js'],absWorkingDir:process.cwd(),
  alias:{'sky-web/terrain.bin':resolve(web,'assets/terrain.bin'),'sky-web':resolve(web,'src')},
  loader:{'.bin':'binary'},bundle:true,format:'iife',write:false,metafile:true,
  target:['safari16','chrome105']})
for(const p of Object.keys(result.metafile.inputs)){
  const name=resolve(p)
  if(name.startsWith(web+'/'))files[name.slice(web.length+1)]=sha(readFileSync(name))
}
for(const key of ['core/bridge.c','package-lock.json','package.json','core/portable/simd/simd.h'])files[key]=sha(readFileSync(resolve(web,key)))
for(const key of ['include/AeroPhysicsCore.h',...readdirSync('vendor/agy/src').filter(s=>s.endsWith('.c')).map(s=>'src/'+s)]){
  files['core/'+key]=sha(readFileSync(resolve(web,'core',key)))
  assert.equal(files['core/'+key],sha(readFileSync('vendor/agy/'+key)),key)
}
const js=result.outputFiles[0].text
runInThisContext(js,{filename:'SkyArcWeb-v0.7.4.bundle.js'})
const world={}
for(const [key,bytes] of Object.entries(globalThis.skyTerrain())){
  const path='fixtures/world/'+key
  if(write)writeFileSync(path,bytes)
  else assert.equal(sha(readFileSync(path)),sha(bytes),key)
  world[key]=sha(bytes)
}
let browser,page
const summaries=[]
const out='fixtures/web'
const frozen=write?null:JSON.parse(readFileSync(out+'/manifest.json'))
const audit=[]
mkdirSync(out,{recursive:true})
const inputNames=readdirSync('fixtures/inputs').filter(s=>s.endsWith('.csv')).sort()
try{
  if(flags.has('--chrome')){
    const {openBrowser}=await import(pathToFileURL(resolve(web,'tests/chrome.mjs')))
    browser=await openBrowser();page=await browser.newPage()
    await page.addScriptTag({content:js})
  }
  for(const f of inputNames){
    const name=f.slice(0,-4)
    const text=readFileSync('fixtures/inputs/'+f,'utf8')
    const node=globalThis.captureSkyWeb(name,text)
    let data=write?null:readFileSync(out+'/'+name+'.bin')
    let statistics=write?null:frozen.cases.find(c=>c.name===name)
    if(page){
      const live=await page.evaluate(([name,text])=>{
        const {data,statistics}=window.captureSkyWeb(name,text)
        let binary=''
        for(let i=0;i<data.length;i+=8192)binary+=String.fromCharCode(...data.subarray(i,i+8192))
        return {base64:btoa(binary),statistics}
      },[name,text])
      data=Buffer.from(live.base64,'base64')
      statistics=live.statistics
    }
    const hash=sha(data)
    const local=Buffer.from(node.data)
    assert.equal(local.length,data.length)
    assert.ok(local.subarray(0,24).equals(data.subarray(0,24)))
    let peak=0,first=null,at=-1
    for(let i=0;i<statistics.frames;i++){
      let off=24+i*772
      assert.equal(local.readUInt32LE(off),data.readUInt32LE(off))
      for(let j=0;j<96;j++){
        off+=j===0?4:8
        const a=local.readDoubleLE(off),b=data.readDoubleLE(off)
        const delta=Math.abs(a-b)
        if(delta>0&&first===null)first=i+1
        if(delta>peak){peak=delta;at=j}
        assert.ok(delta<=(j<76?0:1e-10),name+' Chrome/Node tick '+(i+1)+' field '+j+' '+a+' vs '+b)
      }
    }
    audit.push({name,first,peak,at,web:hash,node:sha(local)})

    if(write)writeFileSync(out+'/'+name+'.bin',data)
    else assert.equal(sha(readFileSync(out+'/'+name+'.bin')),hash,name)
    summaries.push({...statistics,input:sha(text),sha256:hash})
    console.log(name,statistics.frames,'ticks',statistics.terminal,'end',hash.slice(0,16),page?'Chrome':'fixture','vs Node',peak,'channel',at)
  }
  if(page){
    const output=JSON.stringify({chrome:browser.version(),node:process.version,audit},null,2)+'\n'
    if(write)writeFileSync(out+'/capture.json',output)
    else {mkdirSync('.local',{recursive:true});writeFileSync('.local/browser.json',output)}
  }
  const manifest={web:'0.7.4',source:'Chrome',world,files:Object.fromEntries(Object.entries(files).sort(([a],[b])=>a<b?-1:1)),cases:summaries}
  if(write)writeFileSync(out+'/manifest.json',JSON.stringify(manifest,null,2)+'\n')
  else assert.deepEqual(manifest,JSON.parse(readFileSync(out+'/manifest.json')))
}finally{if(browser)await browser.close()}
