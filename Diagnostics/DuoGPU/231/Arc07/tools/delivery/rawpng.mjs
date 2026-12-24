// Lossless BGRA -> PNG export, no changes to samples. One decoded file per existing image ID.
import fs from 'node:fs';
import z from 'node:zlib';
import crypto from 'node:crypto';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
const p='/Volumes/SkyArcStorage/Deliveries/DuoGPU231/',d='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/';
assert.equal(fs.realpathSync(p+'originals'),p+'originals');
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const map=fs.readFileSync(p+'evidence/display-map.csv');
assert.equal(hash(map),'e1fe5fc49e9cc2969fcd023fbdf1d86779f2be7a86908f5978c90165de926366');
function u32(n){const b=Buffer.alloc(4);b.writeUInt32BE(n);return b}
function chunk(t,b){let r=Buffer.concat([Buffer.from(t),b]);return Buffer.concat([u32(b.length),r,u32(z.crc32(r))])}
const width=1536,height=1081,stride=width*4;
const start=Buffer.from('89504e470d0a1a0a','hex'), ihdr=chunk('IHDR',Buffer.concat([u32(width),u32(height),Buffer.from([8,6,0,0,0])])),end=chunk('IEND',Buffer.alloc(0));
function encode(data){
 const scan=Buffer.allocUnsafe((stride+1)*height);
 for(let i=0,k=0;i<data.length;i+=stride) {
  scan[k++]=1; for(let j=0;j<4;j++)scan[k++]=data[i+j];
  for(let j=4;j<stride;j++)scan[k++]=data[i+j]-data[i+j-4];
 }
 return Buffer.concat([start,ihdr,chunk('IDAT',z.deflateSync(scan,{level:2})),end]);
}
const files=map.toString().trim().split(/\r?\n/).slice(1);
assert.equal(files.length,490);const known=new Map();
for(let i=0;i<files.length;i++){
 const [id,side,run,sn,layer,rep,raw,sha,sig,name]=files[i].split(',');
 assert.equal(id,String(31+Math.floor(i/2)).padStart(3,'0'));
 assert.equal(side,'LR'[i%2]);assert.equal(name,id+'-'+side+'.png');
 assert(raw.startsWith(d+'maclab/')&&raw.endsWith('.bgra'));
 assert.equal(fs.realpathSync(raw),raw);const buf=fs.readFileSync(raw);
 assert.equal(hash(buf),sha);assert.equal(buf.length,6641664);
 const dest=p+'originals/'+name;
 assert(!fs.existsSync(dest)||fs.realpathSync(dest)===dest);
 if(known.has(sha)){
  const orig=known.get(sha);
  if(!fs.existsSync(dest))execFileSync('/bin/cp',['-c',orig.dest,dest]);
  assert.equal(orig.h,hash(fs.readFileSync(dest)));continue;
 }
 for(let q=0;q<buf.length;q+=4){
  const b=buf[q];buf[q]=buf[q+2];buf[q+2]=b;
 }
 if(sig) assert.equal(hash(buf),sig);
 const out=encode(buf), h=hash(out);
 if(!fs.existsSync(dest))fs.writeFileSync(dest,out,{flag:'wx'});
 assert.equal(hash(fs.readFileSync(dest)),h);
 known.set(sha,{dest,h});
}
console.log(files.length+' numbered images exported from '+known.size+' different BGRA records.');
