import {browser,Q,file,P} from './browser.mjs';
const b=await browser('renders'),dest=process.env.DEST||Q+'/stage';
try{
for(const arg of process.argv.slice(2)){
 const [id,w=1240,h=920,mode='local',act='']=arg.split(',');
 await b.size(+w,+h,1,+w<=460);
 const page=({simple:'summary.html',photos:'photos.html'})[id]||'index.html';
 await b.nav(file(dest+'/'+page).href+(mode==='standalone'?'?embedded=1':'')+'#'+id);
 await b.evaluate('Promise.all(Array.from(document.images,x=>x.src && !x.loading?.includes("lazy")?x.decode().catch(()=>{}):null)).then(()=>true)');
 const fn=(code)=>b.evaluate(code);if(act==='near')await fn('document.getElementById("near").scrollIntoView()');
 if(act==='stand')await fn('document.getElementById("clipReticle").click();document.getElementById("near").scrollIntoView()');
 if(act==='open')await fn('document.querySelector("#expand").click()');
 if(act==='grid')await fn('document.querySelector("#gridButton").click()');
 if(act==='both')await fn('document.querySelector("button[data-mode=both]").click()');
 if(act==='mark')await fn('document.querySelector("#marks").click()');
 if(act==='index')await fn('document.querySelector("#casebook").scrollIntoView()')
 let sizes=await b.evaluate('({href:location.hash,scroll:document.documentElement.scrollWidth,viewport:innerWidth,pending:document.querySelector("#imgstate")?.textContent,dim:document.querySelector("#iL")?.naturalWidth,photos:document.images.length})');
 console.log(arg,sizes);if(b.errs.length)console.log(b.errs.slice(-2));
 await b.shot('view-'+id+'-'+w+'-'+mode+act)
}
}finally{await b.close()}
