from pathlib import Path
import os
s=(Path(os.environ['B'])/'index.html').read_text().replace("location.hash.slice(1).split('/')","(window.TEST||'home').split('/')")
end="""<script>
let pages=['home','flight','flight/solar','flight/base','flight/log/balF1','flight/log/m2',...D.teams.map(t=>'team/'+t.g),...D.pairs.map(t=>'image/'+t.i),'chip','chip/solar','chip/tiers','chip/next',...kinds.map(a=>'sources/'+a[0])],notes=[]
function issues(msg){notes.push(msg)}
for(let key of pages){
 try{
  window.TEST=key;render(); if(key==='sources/blind'){state.pairs='regular';filtered(sub);if(document.querySelectorAll('tbody tr').length!==122)issues('blindsel')}
  if(/undefined|NaN|Infinity/.test(app.textContent))issues(key+':'+app.textContent.match(/.{0,20}(undefined|NaN|Infinity).{0,10}/)?.[0])
  if(document.documentElement.scrollWidth>innerWidth+1)issues(key+' overflow '+document.documentElement.scrollWidth)
  if($('scrub')){$('scrub').value=75;$('scrub').oninput(); if($('divider').style.left!=='75%')issues('slider')}
  if(key==='chip'){document.querySelector('[data-mat="51"]').click();if(!$('drill').textContent.includes('51 返回'))issues('mat')}
  if(key==='flight'){for(let j=0;j<5;j++)document.querySelector('[data-key="metric"][data-value="'+j+'"]').click()}
  if(key==='chip/solar'||key==='chip/tiers')document.querySelector('[data-key="chipDay"][data-value="1"]')?.click()
 }catch(err){issues(key+' '+err.stack.slice(0,250))}
}
window.TEST='home'; render()
function done(g){$('app').innerText=JSON.stringify({g,size:pages.length,notes},null,1); console.log($('app').innerText)}
done('waiting')
loadDocs().then(()=>done(Object.keys(corpus).length)).catch(e=>done(e.toString()))
</script>"""
Path('check.html').write_text(s.replace('</body>',end+'</body>'))
for i,h in enumerate(['home','flight','image/15','team/F1','chip']):
 Path('see'+str(i)+'.html').write_text(s.replace("window.TEST||'home'","window.TEST||'"+h+"'").replace('</head>','<style>#app{max-height:920px;overflow:hidden}footer{display:none}</style></head>'))

