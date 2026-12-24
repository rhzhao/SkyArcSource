const fs=require('fs'),vm=require('vm'),assert=require('assert');
const script=fs.readFileSync(process.argv[2],'utf8').split('<script>')[1].split('</script>')[0];
function elem(){return {style:{},children:[],value:'both',setAttribute(k,v){this[k]=v},append(x){this.children.push(x)},replaceChildren(){this.children=[]},clientWidth:600,clientHeight:500,scrollTo(l,t){this.scrollTop=t;this.scrollLeft=l},showModal(){this.open=true},close(){this.open=false},querySelector(id){return this[id]??(this[id]=elem())},click(){this.onclick()}}}
const nodes={};
vm.runInNewContext(script+`
assert.equal(tabs.length,14)
assert.equal(atlas.maps.length,56)
for(let i=0;i<14;i++){
 tabs[i].click()
 for(let k=0;k<2;k++){
  $(k?'city':'world').click()
  for(let a of ['0','1','both']){
   $('mode').value=a;$('mode').onchange()
   assert.equal($('epoch').textContent,atlas.labels[i])
   assert.equal($('sheets').children.length,a==='both'?2:1)
   for(let [j,el] of $('sheets').children.entries()){
    let author=a==='both'?j:Number(a),n=author*28+2*i+k
    let r=atlas.maps[n];assert.equal(r.id,String(n+1).padStart(2,'0'))
    assert(el.innerHTML.includes(authors[author])&&el.innerHTML.includes(views[k]))
    assert.equal(el.img.src,r.src)
    el.button.click();assert($('viewer').open);assert.equal($('big').src,r.src)
    $('plus').click();assert(zoom>1);$('fit').click();assert.equal(zoom,1)
    $('close').click();assert(!$('viewer').open)
   }
  }
 }
}
assert($('next').disabled)
$('back').click();assert.equal(period,12);tabs[0].click();assert($('back').disabled)
`,{assert,document:{getElementById:id=>nodes[id]??(nodes[id]=elem()),createElement:elem,addEventListener(){}}})
console.log("14 periods × 2 scales × 3 comparisons + zoom passed")
