import {browser,Q,file} from './browser.mjs';
const b=await browser('looks'),page=file(process.env.OUT+'/index.html').href;
try{
 await b.size(1320,840);await b.nav(page);
 console.log(await b.evaluate('new Promise(r=>setTimeout(()=>r({n:document.images.length,tip:document.querySelector("#tip")?.textContent,ready:typeof ready!=="undefined"&&ready}),550))'));
 await b.shot('01-Desktop');
 await b.evaluate('el("flip").click();$("[data-mode=same]").click()');
 for(let [w,h,n] of [[390,844,'02-Mobile'],[1050,720,'03-Laptop'],[320,690,'04-Narrow']]){
 await b.size(w,h,1,w<480);await b.shot(n);
 console.log(w, await b.evaluate('[document.body.scrollWidth,document.body.scrollHeight,el("theater").clientWidth,el("theater").clientHeight]'))
 }
 console.log(b.errs)
}finally{await b.close()}
