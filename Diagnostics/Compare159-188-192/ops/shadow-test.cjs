const {D,DEL,RTB}=process.env,fs=require('fs'),path=require('path'),{pathToFileURL,fileURLToPath}=require('url'),assert=require('node:assert/strict'),{chromium}=require(RTB+'/node/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-gpu','--disable-background-networking','--no-first-run']});
 try{
 for(const width of [1120,390]) {
    const ctx=await browser.newContext({viewport:{width,height:970},offline:true});
    const p=await ctx.newPage(),errors=[];p.setDefaultTimeout(12000);
    p.on('pageerror',e=>errors.push(e.message));
    await p.goto(pathToFileURL(DEL+'/shadows.html').href);
    for(const id of ['06','40']){
       await p.locator('[data-id="'+id+'"]').click();
       for(const mode of ['native','balanced']){
        await p.locator('[data-mode="'+mode+'"]').click();
        await p.waitForFunction(()=>ready);
        const metrics=await p.evaluate(()=>{
          const img=base.slice(2).map(el=>Array.from(el.getContext('2d').getImageData(cur[0]-c.x,cur[1]-c.y,1,1).data));
          const errs=img.map((ar,i)=>Math.abs(ar[0]-(cur[i+3]===1150?24:102)));
          return {imgs:img.slice(0,2),errs,w:document.documentElement.scrollWidth,note:$('point').textContent,labels:Array.from(document.querySelectorAll('figcaption')).map(el=>el.textContent),links:Array.from(document.querySelectorAll('a[href]')).map(el=>el.href)}
        });
        console.log(width,mode,metrics.note,metrics.errs);
        assert(metrics.note.startsWith(id)&&metrics.w<=width);
        for(const txt of metrics.labels)assert(txt.startsWith(id));
        for(const url of metrics.links)if(!process.argv.includes('--draft')||!url.includes('.html'))assert(fs.existsSync(fileURLToPath(url)),url);
        assert(metrics.errs.every(e=>e<0.01));
        if(mode==='native')await p.screenshot({path:D+'/tmp/shadows-'+id+'-'+width+'.png',fullPage:true});
        await p.locator('#m0').focus();await p.keyboard.press('ArrowRight');assert.notEqual(await p.locator('#point').textContent(),metrics.note);
      }
    }
   assert.deepEqual(errors,[]);await ctx.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
