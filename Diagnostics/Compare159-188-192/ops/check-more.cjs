const {D,DEL,RTB}=process.env, fs=require('fs'),path=require('path'),{pathToFileURL}=require('url'),assert=require('node:assert/strict'),{chromium}=require(RTB+'/node/node_modules/playwright');
(async()=>{
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-gpu','--disable-background-networking','--disable-sync','--no-first-run']})
const draft=process.argv.includes('--draft')
try{
 for(const w of [1366,390]){
 const ctx=await browser.newContext({viewport:{width:w,height:914},offline:true})
 const p=await ctx.newPage(),errors=[];
 p.setDefaultTimeout(10000)
 p.on('pageerror',e=>errors.push(e.message))
 const address=(name)=>pathToFileURL(draft?D+'/tmp/'+name:DEL+'/'+name).href
 await p.goto(address(draft?'test-gallery.html':'index.html')+'?id=07&pair=0&zoom=1#diff')
 await p.waitForFunction(()=>state.loaded.length===6)
 assert((await p.locator('#verification').textContent()).includes('2018, 1412'))
 await p.locator('#verification button').click()
 assert((await p.locator('#wipe').getAttribute('data-zoom'))==='1')
 await p.locator('#shortcuts button').nth(5).click()
 assert((await p.locator('#verification').textContent()).includes('均衡'))
 await p.locator('#shortcuts button').nth(3).click()
 assert(await p.locator('#verification').isHidden())
 assert.equal(await p.locator('#roiStats button').count(),24)
 await p.locator('#roiStats button').nth(13).click()
 assert.equal(await p.locator('#one').inputValue(),'6')
 assert.equal(await p.locator('#two').inputValue(),'0')
 assert(await p.evaluate(()=>state.zone===1&&state.n===7))
 assert((await p.locator('#roiStats button').nth(13).getAttribute('title')).includes('54,904')||(await p.locator('#roiStats button').nth(13).getAttribute('title')).includes('54904'))
 await p.goto(address(draft?'test-gallery.html':'index.html')+'?id=23&subject=falls#region')
 await p.waitForFunction(()=>state.loaded.length===6)
 assert(await p.evaluate(()=>state.zone===-1&&state.n===23))
 await p.goto(address(draft?'chart-draft.html':'chart.html'))
 for(let i=0;i<7;i++){
    await p.locator('#tabs button').nth(i).click()
    for(let j=0;j<4;j++){
        await p.locator('#metric').selectOption({index:j})
        const read=await p.evaluate(()=>[document.documentElement.scrollWidth,Number(selected),document.querySelectorAll('.val').length,document.body.textContent.includes('NaN')])
        assert(read[0]<=w);assert(read[1]===i)
        if(!draft)assert(read[2]===8)
        assert(!read[3])
    }
 }
 assert.deepEqual(errors,[])
 await ctx.close()
 console.log('PASS',w,'views, repeat, waterfall, all 28 metric/route combinations')
 }
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
