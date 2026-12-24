const fs=require("node:fs"),vm=require('node:vm'),assert=require('node:assert');
const body=fs.readFileSync('compare.html','utf8').split('<script>')[1].split('</script>')[0];
const ids=[...fs.readFileSync('compare.html','utf8').matchAll(/ id="([^"]+)"/g)].map(x=>x[1]);
class El{constructor(){this.children=[];this.style={setProperty(){}};this.classList={toggle(){},add(){},remove(){}}}
add(v){this.append(v)} append(v){this.children.push(v)} replaceChildren(){this.children=[]} setAttribute(){} set src(val){assert.ok(fs.existsSync(val),val);this.path=val;this.onload()}}
const elements=Object.fromEntries(ids.map(k=>[k,new El()]));
const ctx={location:{hash:''},document:{getElementById:n=>elements[n],createElement:()=>new El()},Option: class{constructor(label,value){this.value=value}},window:{addEventListener(){}}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync('views.js','utf8')+'\n'+body,ctx);
assert.equal(elements.shot.children.length,48);
let n=0;
for(let i=1;i<=48;i++){
 let id=String(i).padStart(2,'0');ctx.location.hash='#'+id;ctx.show();assert.equal(elements.heading.textContent.slice(0,2),id);
 if(i>=41&&i<=44){assert.equal(elements.raw.children.length,1);assert(elements.before.hidden);continue}
 for(const l of elements.left.children)for(const r of elements.right.children){
 elements.left.value=l.value;elements.right.value=r.value;ctx.paint();
 assert.equal(elements.before.path,'frames/'+l.value+'/'+id+'.png');
 assert.equal(elements.after.path,'frames/'+r.value+'/'+id+'.png');
 assert.equal(elements.raw.children[0].href,elements.before.path);
 assert.equal(elements.raw.children[1].href,elements.after.path);
 assert.equal(elements.notice.textContent,'');n++;
 }}
console.log('Verified',n,'compare states plus 4 single app views',ids.length,'controls');
