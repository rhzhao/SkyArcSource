const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const html=fs.readFileSync(process.env.D+'/review.html','utf-8')
const UI={},context={Option:function(t,v){this.text=t;this.value=v},document:{getElementById(n){return UI[n]??={style:{},classList:{toggle(){}},add(o){if(this.value===undefined)this.value=o.value}}}}}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],context)
for(let i=1;i<=28;i++){
 const n=String(i).padStart(2,'0')
 assert.ok(UI.name.textContent.startsWith(n));assert.ok(UI.costs.innerHTML.includes('FPS') && !UI.costs.innerHTML.includes('NaN'))
 for(let k of 'ERB'){
  UI.a.value=k;UI.a.onchange()
  assert.equal(UI.fg.src,'data:image/jpeg;base64,'+fs.readFileSync(process.env.D+'/thumbs/'+k+'/'+n+'.jpg').toString('base64'))
  assert.ok(UI.links.innerHTML.includes('images/'+k+'/'+n+'.png'))
 }
 UI.next.onclick()
}
assert.ok(UI.name.textContent.startsWith('01'))
UI.dusk.onclick();assert.ok(UI.name.textContent.startsWith('15'));UI.day.onclick();assert.ok(UI.name.textContent.startsWith('01'))
UI.slider.value=72;UI.slider.oninput({target:UI.slider});assert.equal(UI.bar.style.left,'72%')
console.log('28 shots, 84 embedded previews and paths checked. Navigation/period/slider OK.')
