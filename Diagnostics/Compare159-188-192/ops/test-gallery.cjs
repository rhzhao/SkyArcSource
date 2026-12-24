const {D,DEL,RTB}=process.env, {pathToFileURL}=require('url'), {chromium}=require(RTB+'/node/node_modules/playwright'), assert=require('node:assert/strict');
const final=process.argv.includes('--final');
const source=pathToFileURL(final?DEL+'/index.html':D+'/tmp/test-gallery.html').href;
(async()=>{
 const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-gpu','--disable-background-networking','--disable-sync','--no-first-run']});
 try{
 for(let w of [1320,390]){
 const c=await browser.newContext({viewport:{width:w,height:920},offline:true});const p=await c.newPage();
 const errors=[];p.on('pageerror',e=>{errors.push(e.message)});
 p.on('requestfailed',r=>{if(final&&!r.failure()?.errorText?.includes('ABORTED'))errors.push(r.url())});
  p.setDefaultTimeout(5000);await p.goto(source,{waitUntil:'load',timeout:20000});await p.waitForSelector('#cards .snap');
 assert.equal(await p.locator('#cards .snap').count(),6);
 assert.equal(await p.locator('#index tbody a[target="_blank"]').count(),336);
 assert.equal(await p.locator('#index tbody tr').count(),56);
 assert.equal(await p.locator('#legtable tbody tr').count(),56);
 assert.equal(await p.locator('#pass tbody tr').count(),6);
 if(final)await p.waitForFunction(()=>state.loaded.length===6);
 let check=await p.evaluate(()=>[document.body.scrollWidth,innerWidth,document.getElementById('caption').textContent,document.querySelectorAll('.panel img').length]);
 console.log(w,check);assert(check[0]<=w);assert(check[2].includes('07'));
 if(final)await p.screenshot({path:D+'/tmp/gallery-'+w+'.png',fullPage:false});
 await p.locator('#periods button').nth(2).click();await p.locator('#route').selectOption('0');
 if(final)await p.waitForFunction(()=>state.loaded.length===6);
 assert.equal(await p.locator('#sun').isVisible(),true);
 assert((await p.locator('#caption').textContent()).includes('29'));
 await p.locator('#windows button').nth(2).click();
 assert((await p.locator('#plateLink').getAttribute('href')).endsWith('far/29.jpg'));
 await p.locator('#one').selectOption('3');await p.locator('#two').selectOption('5');
 await p.locator('#flip').click();assert.equal(await p.locator('#one').inputValue(),'5');
 await p.locator('#zoom').click();assert.equal(await p.locator('#wipe').getAttribute('data-zoom'),'1');
 await p.locator('#slider').evaluate(s=>{s.value='333';s.dispatchEvent(new Event('input'))});
 assert.equal(await p.locator('#handle').inputValue(),'333');
 await p.locator('#subsets button').last().click();assert.equal(await p.locator('#summary tr').count(),7);
 await p.locator('#index tbody a').first().evaluate(el=>el.click());if(final)await p.waitForFunction(()=>state.loaded.length===6);
 assert((await p.locator('#caption').textContent()).includes('01'));
 await p.locator('#cards .snap').first().evaluate(el=>{let rc=el.getBoundingClientRect();el.dispatchEvent(new MouseEvent('click',{clientX:rc.left+13,clientY:rc.top+14}))});
 assert.equal(await p.locator('#plateLink').isVisible(),false);
 assert.deepEqual(errors,[]); console.log('PASS',w);
 await c.close()
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
