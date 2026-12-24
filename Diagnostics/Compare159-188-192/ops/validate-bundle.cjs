const {D,DEL,RTB}=process.env,fs=require('fs'),path=require('path'),{pathToFileURL,fileURLToPath}=require('url'),assert=require('node:assert/strict'),{chromium}=require(RTB+'/node/node_modules/playwright');
(async()=>{
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-gpu','--disable-background-networking','--no-first-run']});
try {
 for(const width of [1366,390]){
 const ctx=await browser.newContext({viewport:{width,height:925},offline:true});
 const p=await ctx.newPage();const errors=[];
 p.setDefaultTimeout(10000);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORTED'))errors.push(r.url())});
 for(let component of ['Report.html','index.html']){
 const url=pathToFileURL(path.join(DEL,component)).href;
 await p.goto(url,{waitUntil:'load',timeout:25000});
 const [w,links]=await p.evaluate(()=>[document.documentElement.scrollWidth,[...document.querySelectorAll('a[href],img[src]')].map(a=>a.href||a.src)]);
 assert(w<=width,'overflow '+component+' '+width+' / '+w);
 for(const link of links){
  if(!link.startsWith('file:')) throw Error(link);
  if(!fs.existsSync(fileURLToPath(link))) throw Error('missing '+link);
 }
 console.log(width,component,links.length,'links and assets valid');
 if(component=='Report.html'){
    await p.screenshot({path:D+'/tmp/Report-'+width+'.png'});continue;
 }
 await p.waitForFunction(()=>state.loaded.length===6);
 await p.locator('#timemode button').nth(2).click();
 assert.equal(await p.locator('#clock .row').count(),6);
 await p.locator('#clock button').last().focus();assert((await p.locator('#clockStatus').textContent()).includes('192'));
 await p.locator('#timeTitle').evaluate(x=>x.scrollIntoView());
 await p.screenshot({path:D+'/tmp/timeline-'+width+'.png'});
 for(let n of (width===390 ? [1,14,15,28,29,42,43,56]:Array.from({length:56},(_,n)=>n+1))) {
    const data=await p.evaluate(async i=>{
       load(i);
       const sec=document.getElementById('cards');
       await Promise.all([...sec.querySelectorAll('img')].map(im=>im.decode()));
       return [document.getElementById('caption').textContent,Array.from(document.querySelectorAll('a[href]')).filter(a=>/\.png|\.jpg/.test(a.href)&&!a.closest('#index')).map(a=>a.href)];
    },n);
    const id=String(n).padStart(2,'0');
    assert(data[0].startsWith(id));
    assert.equal(data[1].length,15);
    for(const url of data[1]){
        assert(fs.existsSync(fileURLToPath(url)),url);
        assert(path.basename(url).startsWith(id+'.'),url)
    }
    await p.waitForFunction(()=>state.loaded.length===6);
 }
 await p.locator('#shortcuts button').nth(4).click();
 await p.evaluate(async()=>{await document.getElementById('la').decode();await document.getElementById('rb').decode()});
 assert((await p.locator('#la').getAttribute('src')).includes('matched/159'));
 assert((await p.locator('#pixel').textContent()).includes('RGB'));
 await p.locator('#shortcuts button').last().click();assert((await p.locator('#rb').getAttribute('src')).includes('repeats'));
 console.log('interactions validated',width);
 }
 assert.deepEqual(errors,[]);
 await ctx.close()
 }
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
