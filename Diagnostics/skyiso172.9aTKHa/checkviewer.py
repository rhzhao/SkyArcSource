from pathlib import Path
import os
t=Path(os.environ['t'])
file=t/'dashboard-check.html'
data=Path('index.html').read_text()
(t/'syntax.js').write_text(data[data.index('<script>')+8:data.index('</script>')])
s=data.replace("el('before').src=",'').replace("el('after').src=",'').replace("el(pic).src=",'')
assert s!=data
a="""
let n=0;
for(let btn of el('cameras').children){
btn.click();
for(let heat of ['0','1','2']){
 el('thermal').value=heat; el('thermal').onchange();
 for(let letter of Object.keys(data.labels)){
  el('arm').onchange({target:{value:letter}});
  if(el('table').querySelectorAll('[data-arm]').length!==14||!el('linkA').href.includes(cam+'-01-A-00')||el('title').textContent.indexOf(group(letter)+'　')<0||el('picture').length!==17)throw Error("Mismatch "+cam);
  n++;
 }
}
for(let val of ['move','motionN']){
 el('series').value=val;el('series').onchange();
 if(el('picture').length!==(!['35','41'].includes(cam)?0:val==='move'?14:15))throw Error("Motion mismatch");
}
}
if(el('restoreCam').length!==56)throw Error("archive missing");
for(let i=0;i<56;i++){
 el('restoreCam').selectedIndex=i;compareVersions();
 if(!el('backLink').href.endsWith((i+1).toString().padStart(2,'0')+'.png'))throw Error("archive selection");
}
if(n!==252)throw Error(n);
document.body.innerHTML='<p>252 组筛选、两组移动图及 56 组恢复索引通过</p>';
console.log('verified 252 filters, motion and 56 restore pairs');
"""
file.write_text(s.replace('</script>',a+'</script>'))
