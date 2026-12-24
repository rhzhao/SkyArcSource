from pathlib import Path
import sys
base=Path(__file__).resolve().parent
t=base.parents[1]/'tmp'
s=(t/'display.html').read_text()
def generate(f,code,src=None):
 x=(src or s).replace("let k=location.hash.slice(1)","let k=window.testTab||location.hash.slice(1)")
 x=x.replace("if(img.src!==url)img.src=url;if($('z'+side).src!==url)$('z'+side).src=url;","if(window.testL)img.src=$('z'+side).src=side==='L'?window.testL.src:window.testR.src;")
 assert x!=s
 (t/f).write_text(x.replace('</script></body>',code+'\n</script></body>'))
generate('qa.html',(base/'qa.js').read_text())
for name in ('phone','teams','detail','archive','blind'):
 generate('disp-'+name+'.html',"window.testTab='"+name+"';activate(false);")
generate('point.html',"""window.testTab='detail';activate(false);document.querySelector('main').hidden=true;document.body.appendChild($('location-panel'));""")

p=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU231/originals')
im=''.join('<img hidden id="test'+side+'" src="'+str(p/('001-'+side+'.png'))+'">'for side in 'LR')
generate('qa-pair.html', """window.testTab='blind';activate(false);console.log('Pair 001 '+$('iL').alt+' '+$('iR').alt+' '+$('diffLabel').innerText);
  for (let a of [$('iL'),$('iR')])a.decode().then(()=>console.log(a.naturalWidth+' × '+a.naturalHeight)).catch(()=>console.log('failed decode'));
  document.querySelector('main').hidden=true;
  for(let id of ['pairTitle','stage','zoomWrap'])document.body.appendChild($(id));focusPixel();""",s.replace('<body>','<body>'+im))

for name,k in [('routepanel','detail'),('team','teams'),('busytable','phone')]:
 generate('qa-'+name+'.html',"""window.testTab='%s';activate(false);document.querySelector('main').hidden=true;document.body.appendChild($('%s').closest('.card'));"""%(k,name))
a=(t/'qa-pair.html').read_text().replace('001-L.png','271-L.png').replace('001-R.png','271-R.png')
a=a.replace("window.testTab='blind';activate(false);console.log('Pair 001 '","window.testTab='blind';currentPair=270;activate(false);px.value=pic[270].points.findIndex(t=>t[0]===456&&t[1]===665);focusPixel();console.log('Pair 271 '")
(t/'qa-271.html').write_text(a)
nav=s.replace("if(img.src!==url)img.src=url;if($('z'+side).src!==url)$('z'+side).src=url;","")
assert nav!=s
(t/'qa-nav.html').write_text(nav.replace('</script></body>',"""
(async()=>{
 function go(a){
  return new Promise(resolve=>{window.addEventListener('hashchange',()=>setTimeout(resolve,0),{once:true});a.click()});
 }
 await go(document.querySelector('button[data-showpair="271"]'));
 if($('blind').hidden||currentPair!==270||pic[270].points[+px.value].join()!=[456,665,132,113,92,0].join())throw Error('peak');
 await go($('returnPoint'));
 if($('detail').hidden||$('comparePair').dataset.px!=='456'||$('comparePair').dataset.py!=='665')throw Error('return peak');
 console.log('peak 271 both directions');
 let seq=[];
 for(let i=270;i<=273;i++){
   const a=$('comparePair');
   $('whichStation').querySelector('button[data-key="'+(i<272?'575':'322')+'"]').click();
   $('whichLayer').querySelector('button[data-key="'+(i%2?'post':'main')+'"]').click();
   const point=[+a.dataset.px,+a.dataset.py];await go(a);
   if($('blind').hidden||currentPair!==i||!point.every((v,j)=>pic[i].points[+px.value][j]===v))throw Error('in '+i);
   px.value=px.max;focusPixel();const p=pic[i].points.at(-1);await go($('returnPoint'));
   if($('detail').hidden||+a.dataset.px!==p[0]||+a.dataset.py!==p[1])throw Error('out '+i);
   seq.push([pic[i].id,...p.slice(0,2)])
 }
 console.log('navigation '+JSON.stringify(seq));
})().catch(e=>console.error(String(e)));
</script></body>"""))
