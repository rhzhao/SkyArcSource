const fs=require('fs'),{D,DEL,RTB}=process.env;
const sharp=require(RTB+'/node/node_modules/sharp');sharp.cache(false);sharp.concurrency(3);
const boxes=JSON.parse(fs.readFileSync(D+'/ops/roi.json','utf8'));
const builds=[188,159,192], modes=['native','balanced'];
const mkdir=p=>{fs.mkdirSync(p,{recursive:true});return p},out=mkdir(DEL+'/compare'),cache=mkdir(D+'/tmp/rgb');
const pad=i=>String(i).padStart(2,'0');
const frames=Array.from({length:56},(_,i)=>pad(i+1));
const sizes=[['overview',456,321],['near',414,278],['middle',414,278],['far',414,278]];
function rect(bg,x,y,w,h){return '<rect fill="'+bg+'" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"/>';}
function caption(x,y,s,size,col,align='middle'){return '<text font-family="Helvetica Neue,Arial,sans-serif" font-size="'+size+'" fill="'+col+'" x="'+x+'" y="'+y+'" text-anchor="'+align+'">'+s+'</text>'}
function plate(layout,idx,figures){
 const [name,w,h]=layout,stepX=w+4,stepY=h+25,W=3*stepX-4,H=2*stepY+22;
 let a='<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'">'+rect('#10181f',0,0,W,H);
 a+=caption(9,17,'#'+idx+'  /  '+name.toUpperCase(),14,'#acbebf','start');
 a+=caption(W-9,17,['DAY','DUSK','SUNSET  /  TWILIGHT (192)','NIGHT'][Math.floor((Number(idx)-1)/14)],14,'#acbebf','end');
 const cells=[];
 for(let k=0;k<6;k++){
    const left=k%3*stepX, y=Math.floor(k/3)*stepY+22;
    a+=caption(left+w/2,y+17,String(builds[k%3])+'   '+['NATIVE','BALANCED'][Math.floor(k/3)],15,k<3?'#ffffff':'#8ed5da');
    cells.push({input:figures[k],left,top:y+25});
 }
 a+='</svg>';
 return sharp(Buffer.from(a)).composite(cells).jpeg({quality:97,chromaSubsampling:'4:4:4'}).toFile(mkdir(out+'/'+name)+'/'+idx+'.jpg');
}
async function normalize(v,m,idx){
 const src=DEL+'/originals/'+v+'/'+m+'/'+idx+'.png';
 const im=sharp(src).removeAlpha(),meta=await im.metadata();
 if(meta.width!==2853||meta.height!==2007) im.resize(2853,2007,{fit:'fill',kernel:'lanczos3'});
 return im.raw().toBuffer();
}
async function main(){
 const range=process.argv[2]?process.argv[2].split(','):frames;
 for(const idx of range){
  const regions=boxes[(Number(idx)-1)%14],sets=[[],[],[],[]];
  for(let m of modes)for(let v of builds){
   const rgb=await normalize(v,m,idx);
   async function feed(){return sharp(rgb,{raw:{width:2853,height:2007,channels:3}})}
   const a=await feed();
   sets[0].push(await a.resize(456,321,{fit:'fill'}).png().toBuffer());
   for(let j=0;j<3;j++){
     const [tier,label,x,y]=regions[j],left=Math.round(x*2853)-207,top=Math.round(y*2007)-139;
     const b=await feed();
     sets[j+1].push(await b.extract({left,top,width:414,height:278}).png().toBuffer());
   }
  }
  for(let j=0;j<4;j++)await plate(sizes[j],idx,sets[j]);
  console.log(idx);
 }
}
main().catch(e=>{console.error(e);process.exit(1)});
