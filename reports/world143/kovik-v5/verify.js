const assert=require('assert'),fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(__dirname+'/index.html','utf8').split('<script>')[1].split('</script>')[0];
for(const width of [374,712]){
function obj(){return {setAttribute(){},style:{},clientWidth:width,clientHeight:width*.798,getBoundingClientRect(){return {left:0,top:0,width,height:this.clientHeight}},setPointerCapture(){}}}
let ids={},document={querySelectorAll:()=>[obj(),obj(),obj(),obj(),obj()],getElementById:n=>ids[n]??(ids[n]=obj())};
vm.runInNewContext(src+`
assert(data.length===5 && new Set(data).size===5);for(let i of [0,1,2,3,4]){tabs[i].onclick();assert(img.alt.startsWith('0'+(i+1)));assert(z===1);get('reset').onclick();box.onpointerdown({clientX:120,clientY:120});box.onpointerup({clientX:120,clientY:120});assert(z==2);let a=x;box.onpointerdown({clientX:120,clientY:120});box.onpointermove({clientX:50,clientY:70});box.onpointerup({clientX:50,clientY:70});assert(x<a&&z===2);get('note').onclick();assert(z>2&&x===1-z)}tabs[0].onclick();assert(z===1);console.log("zoom/pan and legend OK",box.clientWidth)`,{assert,document,console});
}
