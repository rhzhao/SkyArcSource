import fs from 'node:fs';
import assert from 'node:assert/strict';
import {browser,Q} from './browser.mjs';
const gallery=JSON.parse(fs.readFileSync(Q+'/qa/gallery.json')), clips=JSON.parse(fs.readFileSync(Q+'/qa/crops.json'));
const b=await browser('compact');const tiles={};
function clamp(x,max){return Math.max(0,Math.min(max,x))}
try{
 await b.evaluate('window.clipper=async(src,dx,dy)=>{let im=new Image(); im.src=src;await im.decode();let c=document.createElement("canvas");c.width=65;c.height=51;c.getContext("2d").drawImage(im,dx,dy,65,51,0,0,65,51);return c.toDataURL("image/png")};true')
 for(let a of gallery)if(a.count)for(const side of ['L','R']){
   const fn=a['uid'+side],t=tiles[fn]??={};
   for(const i of new Set([a.peakIndex,a.denseIndex])){
    let [x,y]=a.points[i],ox=clamp(x-48,a.width-97),oy=clamp(y-37,a.height-75),nx=clamp(x-32,a.width-65),ny=clamp(y-25,a.height-51);
    const key=nx+'_'+ny;if(!t[key]){
     const src=clips[fn][ox+'_'+oy];assert(src&&nx>=ox&&ny>=oy);t[key]=await b.evaluate('clipper("'+src+'",'+[nx-ox,ny-oy].join(',')+')')
    }
   }
 }
 let out=JSON.stringify(tiles);fs.writeFileSync(Q+'/qa/compact.json',out);console.log(out.length,b.errs)
}finally{await b.close()}
