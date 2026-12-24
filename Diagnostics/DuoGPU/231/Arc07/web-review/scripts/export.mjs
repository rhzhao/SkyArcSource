import fs from 'node:fs';
import z from 'node:zlib';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
const q=process.env.Q, p=q+'/stage/originals/';
const plan=JSON.parse(fs.readFileSync(q+'/qa/plan.json'));
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
function u32(n){let b=Buffer.alloc(4);b.writeUInt32BE(n);return b}
function chunk(t,b){let r=Buffer.concat([Buffer.from(t),b]);return Buffer.concat([u32(b.length),r,u32(z.crc32(r))])}
function encode(data,w,h){
 const stride=w*4,scan=Buffer.allocUnsafe((stride+1)*h);assert.equal(data.length,h*stride)
 for(let i=0,k=0;i<data.length;i+=stride){
  scan[k++]=1;for(let j=0;j<4;j++)scan[k++]=data[i+j];
  for(let j=4;j<stride;j++)scan[k++]=data[i+j]-data[i+j-4];
 }
 return Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',Buffer.concat([u32(w),u32(h),Buffer.from([8,6,0,0,0])])),chunk('IDAT',z.deflateSync(scan,{level:2})),chunk('IEND',Buffer.alloc(0))])
}
let cache=new Map(),log=[];
for (const a of plan){
 for(const side of ['L','R']){
  const src=a[side],b=fs.readFileSync(src.path),fn=a.id+'-'+side+'.png',dst=p+fn;assert.equal(hash(b),src.sha);
  let orig=src.path.endsWith('.png')?src.path:cache.get(src.sha);
  if(orig){
   if(!fs.existsSync(dst))execFileSync('/bin/cp',['-c',orig,dst]);
   assert.equal(hash(fs.readFileSync(dst)),hash(fs.readFileSync(orig)))
  }else{
   let out;
   if(src.path.endsWith('.bgra')){
    for(let i=0;i<b.length;i+=4){let v=b[i];b[i]=b[i+2];b[i+2]=v}
    out=encode(b,1536,1081)
   }else{assert(src.path.endsWith('.raw'));out=encode(b,128,96)}
   if(!fs.existsSync(dst))fs.writeFileSync(dst,out,{flag:'wx'});
   assert.equal(hash(fs.readFileSync(dst)),hash(out));cache.set(src.sha,dst)
  }
  log.push([a.id,side,fn,hash(fs.readFileSync(dst)),src.sha,src.path].join(','))
 }
}
fs.writeFileSync(q+'/qa/added.csv','id,side,png,sha256,source_sha256,source\n'+log.join('\n')+'\n')
console.log(log.length+' files, '+plan.length+' pairs')

