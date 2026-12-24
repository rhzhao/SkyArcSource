const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const data=fs.readFileSync('index.html','utf8')
const a=[...data.matchAll(/data-period="(\d+)" data-scene="(\d+)" data-city="(\d+)"/g)].map(m=>({dataset:{period:m[1],scene:m[2],city:m[3]}}))
const e={city:{pressed:'false',setAttribute(_,value){this.pressed=String(value)},getAttribute(){return this.pressed}},scene:{value:''},period:{value:''},clear:{},total:{}}
const document={getElementById:id=>e[id],querySelectorAll:()=>a,querySelector:()=>({getBoundingClientRect:()=>({top:40})})}
vm.runInNewContext(fs.readFileSync('/tmp/sky166/web-check.js','utf8'),{document})
function check(n){assert.equal(a.filter(i=>!i.hidden).length,n)}
check(56)
e.city.onclick();check(32)
e.period.value='1';e.period.onchange();check(8)
e.scene.value='6';e.scene.onchange();check(1)
e.clear.onclick();check(56)
e.scene.value='13';e.scene.onchange();check(4)
console.log('Verified filtering across 56 captures')
