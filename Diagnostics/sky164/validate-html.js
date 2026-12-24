const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert");
const code=(name)=>fs.readFileSync("reports/apple164/"+name+".html","utf-8").split("<script>")[1].split("</script>")[0]
const store={};
const item=()=>({style:{setProperty(){}},children:[],append(x){this.children.push(x)},add(x){this.children.push(x)},setAttribute(){},replaceChildren(){this.children=[]},classList:{add(){},remove(){}}})
const query=k=>store[k]||(store[k]=item());
const common={console,assert,location:{hash:''},window:{addEventListener(){}},Option:function(text,value){return {text,value}},document:{createElement:item,getElementById:query,querySelector:query,querySelectorAll:()=>[]}}
vm.runInNewContext(code("compare")+`
let seen=0;
for (let record of views) {
 for (let key of Object.keys(record.src)) {
   location.hash='#'+record.n;choice=key;show();assert.equal($('profile').value,key);
   assert.equal($('before').src,record.src[key][0]);assert.equal($('after').src,record.src[key][1]);assert.equal($('raw').children.length,2);
   for(let i of [0,1])assert.equal($('raw').children[i].href,record.src[key][i]);
   seen++;
 }
}
assert.equal(seen,114);console.log(seen,'pairs of links & images');`,common);
vm.runInNewContext(code("bench")+`
for (let m of ['motion','fixed'])for(let s of [0,1]){
 mode=m;stat=s;render();
 const out=pick('section').innerHTML;assert(!out.includes('NaN')&&!out.includes('undefined'));
 assert.equal((out.match(/class="row"/g)||[]).length,m==='motion'?3:6);
 console.log(m,s,Array.from(out.matchAll(/class="saving">([0-9.]+)%/g)).map(v=>v[1]));
}`,common)
