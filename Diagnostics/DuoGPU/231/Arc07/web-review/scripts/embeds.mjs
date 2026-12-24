import fs from 'node:fs';
import assert from 'node:assert/strict';
import {browser,Q,file} from './browser.mjs';
const gallery=JSON.parse(fs.readFileSync(Q+'/qa/gallery.json')), files=JSON.parse(fs.readFileSync(Q+'/qa/unique.json'));
const b=await browser('embeds');
const E=Q+'/tmp/embed-cache';fs.mkdirSync(E,{recursive:true});
function roi(x,y,w,h){return [Math.max(0,Math.min(w-97,x-48)), Math.max(0,Math.min(h-75,y-37))]}
const tiles={}
for(let a of gallery)if(a.count)for(const side of ['L','R']){
 const fn=a['uid'+side],t=tiles[fn]??={};
 for(const i of new Set([a.peakIndex,a.denseIndex])){
  let [x,y]=a.points[i]; const xy=roi(x,y,a.width,a.height); t[xy.join('_')]=xy;
 }
}
try{
 const table={}, crops={}, small={},sizes=[];
 const init=await b.evaluate('typeof createImageBitmap');
 assert(init==='function')
 await b.evaluate(`window.makePageAssets=async function(src,loc){const img=new Image();img.src=src;await img.decode();const c=document.createElement("canvas"),ctx=c.getContext("2d",{willReadFrequently:true});const w=img.naturalWidth,h=img.naturalHeight;function thumb(width,quality){if(w<=width)return src;c.width=width;c.height=Math.round(width*h/w);ctx.imageSmoothingQuality="high";ctx.drawImage(img,0,0,c.width,c.height);return c.toDataURL("image/webp",quality)}const out={table:thumb(520,.78),small:thumb(320,.72),crops:{}};for(let [key,[x,y]] of Object.entries(loc)){c.width=97;c.height=75;ctx.drawImage(img,x,y,97,75,0,0,97,75);out.crops[key]=c.toDataURL("image/png")}return out}; true`)
 for(const [n,fn] of files.entries()){
  const path=Q+'/stage/originals/'+fn;
  const cache=E+'/'+fn+'.json',r=tiles[fn]||{};
  let q=fs.existsSync(cache)?JSON.parse(fs.readFileSync(cache)):null;
  if(!q||JSON.stringify(Object.keys(q.crops))!==JSON.stringify(Object.keys(r))){
   let raw=fs.readFileSync(path).toString('base64')
   q=await b.evaluate('makePageAssets("data:image/png;base64,'+raw+'",'+JSON.stringify(r)+')');
   assert(q.small.startsWith('data:image/'));assert(q.table.startsWith('data:image/'));
   fs.writeFileSync(cache,JSON.stringify(q));
  }
  table[fn]=q.table;small[fn]=q.small;crops[fn]=q.crops;sizes.push(q.table.length);
  if((n+1)%50===0)console.log('Prepared',n+1)
 }
 for(const [name,data] of Object.entries({table,crops,small})){
  const text=JSON.stringify(data);fs.writeFileSync(Q+'/qa/'+name+'.json',text);console.log(name,text.length)
 }
 assert.equal(b.errs.length,0)
}finally{await b.close()}

