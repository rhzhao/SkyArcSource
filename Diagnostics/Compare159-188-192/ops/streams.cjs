const {DEL,RTB}=process.env;
const sharp=require(RTB+'/node/node_modules/sharp'),{once}=require('events');
sharp.cache(false);sharp.concurrency(3);
(async()=>{
 const keys=process.argv.slice(2);
 for(let n=1;n<=56;n++){
  const idx=String(n).padStart(2,'0');
  for(let key of keys) {
    let im=sharp(DEL+'/originals/'+key+'/'+idx+'.png').removeAlpha();
    const meta=await im.metadata();
    if(meta.width!==2853||meta.height!==2007)im.resize(2853,2007,{fit:'fill',kernel:'lanczos3'});
    const pixels=await im.raw().toBuffer();
    if(pixels.length!==2853*2007*3)throw Error('RGB mismatch');
    if(!process.stdout.write(pixels))await once(process.stdout,'drain');
  }
 }
})().catch(e=>{console.error(e);process.exit(1)});
