const fs=require('fs'), path=require('path'), crypto=require('crypto');
const {D,DEL,RTB}=process.env;
const sharp=require(RTB+"/node/node_modules/sharp");
sharp.cache(false);sharp.concurrency(3);
const vlist=[188,159,192], modes=['native','balanced'],ids=Array.from({length:56},(_,i)=>String(i+1).padStart(2,'0'));
const dir=p=>(fs.mkdirSync(p,{recursive:true}),p);
const key=(version,mode)=>version+'/'+mode;
const data=dir(DEL+'/data');
const tasks=process.argv.slice(2);
async function prepare(version,mode,label='run1'){
 const p=D+'/raw/'+key(version,mode)+'/'+label+'/photos';
 const meta=JSON.parse(fs.readFileSync(p+'/valid.json'));
 if(meta.samples!==56||meta.source_build!=version||meta.quality!= (mode==='native'?2:1))throw Error(p);
 const dest=dir(DEL+'/originals/'+key(version,mode));
 const small=dir(DEL+'/previews/'+key(version,mode));
 const rows=[];
 for(let id of ids){
  let file=p+'/data/'+id+'.png',link=dest+'/'+id+'.png',scaled=small+'/'+id+'.jpg';
  let buf=fs.readFileSync(file);
  const h=crypto.createHash('sha256').update(buf).digest('hex');
  if(fs.existsSync(link)){
    if(crypto.createHash('sha256').update(fs.readFileSync(link)).digest('hex')!==h)throw Error("Conflicting original: "+link)
  }else fs.linkSync(file,link);
  const img=sharp(buf);const {width,height,format}=await img.metadata();
  if(width!==meta.resolution[2]||height!==meta.resolution[3]||format!=='png')throw Error(file);
  if(!fs.existsSync(scaled))await img.resize({width:896,kernel:'lanczos3'}).removeAlpha().jpeg({quality:95,chromaSubsampling:'4:4:4'}).toFile(scaled);
  rows.push([id,version,mode,label,width,height,buf.length,h,path.relative(DEL,link)].join(','));
 }
 fs.writeFileSync(data+'/png-'+version+'-'+mode+'.csv','id,build,mode,run,w,h,bytes,sha256,path\n'+rows.join('\n')+'\n');
 console.log(new Date().toISOString(),version,mode,rows.length);
}
(async()=>{
 for(let item of tasks){
   const [v,which,lab]=item.split('-');
   for(let m of modes)if(!which||which===m)await prepare(+v,m,lab);
 }
})().catch(e=>{console.error(e);process.exit(1)});
