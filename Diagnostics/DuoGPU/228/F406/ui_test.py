"""Exercise all front-end controls in an isolated local HTML preview. No network, no photo loads."""
from render import *
import re
def check(folder):
    doc=(folder/'index.html').read_text()
    js=re.search(r'<script>(.*?)</script>',doc,re.S).group(1)
    (P/'tmp/ui-check.js').write_text(js)
    subprocess.run(['node','--check',str(P/'tmp/ui-check.js')],check=True)
    t=doc.replace("img.src='originals/'+p.file","img.dataset.file=p.file")
    js="""
<script>
try{
window.removeEventListener('resize',plot);function must(x,label){if(!x)throw Error(label)}
const go=(id,i)=>el(id).querySelectorAll('button')[i].click();
for(let r=0;r<D.blocks.length;r++){
 go('trials',r);
 for(let i=0;i<4;i++){
  go('cuts',i);
  must(el('metrics').querySelectorAll('tbody tr').length===9 && el('records').querySelectorAll('tbody tr').length===4,'metric rows');
  for(let j=0;j<3;j++){
    go('series',j);must(el('profile').querySelectorAll('polyline').length===2,'profile');
    must(!/NaN|undefined|Infinity/.test(el('profile').innerHTML),'series finite')
  }
 }
}
for(const period of [0,1]){
 go('sun',period);
 must(el('screen').querySelectorAll('tbody tr').length===D.fixed.filter(x=>x.period===period).length,'screen');
}
for(const c of el('jumpPhotos').children){
 c.click();must(hot.number===c.textContent.slice(0,2)&&pane.classList.contains('zoomed'),'photo example '+c.textContent);
 must(!el('spot').hidden,'example focus');
}
let images=0;
for(let i=0;i<refs.length;i++){
 const number=el('number');number.value=i;number.dispatchEvent(new Event('change'));
 const right=el('rightArm');images++;
 for(const item of [...right.options]){
  right.value=item.value;right.dispatchEvent(new Event('change'));images++;
  const names=Array.from(el('imglinks').querySelectorAll('a'),e=>e.textContent);
  must(names.includes(el('s1').dataset.file)&&names.includes(el('s2').dataset.file),'photo mapping');
  must(el('s1').dataset.file===refs[i].number+'-F.png'&&el('s2').dataset.file===refs[i].number+'-'+item.value+'.png','photo number');
  must(names.every((s,j)=>s===D.photos.filter(x=>x.number===refs[i].number)[j].file),'order');
  if(hot.changed) {
   el('zoom').click();must(pane.classList.contains('zoomed'),'zoom missing');
   split(75);
   const pc=Number.parseFloat(pane.style.getPropertyValue('--clip'));
   must(pc>0&&pc<100&&el('s2').style.width==='1400%','zoom clip');
   el('mark').click();must(el('spot').hidden,'visibility');
   el('mark').click();el('zoom').click();split(50);
   must(!pane.classList.contains('zoomed'),'zoom reset')
  }
  if(['21','26'].includes(hot.number)){
   must(!hot.changed&&!el('zoom').disabled&&el('zoom').innerText.includes('水面'),'water zoom control');
   el('zoom').click();must(!el('spot').hidden&&el('s1').style.width==='1400%','water zoom');
   el('mark').click();must(el('spot').hidden,'water marker');
   el('zoom').click();must(!pane.classList.contains('zoomed'),'water reset')
  }
  must(el('spot').hidden===!D.photos.find(x=>x.file===el('s2').dataset.file).changed,'hot pixel');
 }
}
must(images===D.photos.length,'all photos');
el('back').click();el('fwd').click();must(step===refs.length-1,'nav');
split(64);must(el('stage').style.getPropertyValue('--pc')==='64%','drag');
for(let i=0;i<5;i++){
 go('teams',i);must(el('teamlist').textContent.length>40,'team');
 must(!/undefined|NaN|Infinity/.test(document.body.innerText),'numeric data');
 must(document.body.scrollWidth<=document.documentElement.clientWidth+2,'wide '+document.body.scrollWidth+' vs '+document.documentElement.clientWidth);
}
const result='PASS · '+images+' originals · '+D.blocks.length+' blocks · 5 teams · '+document.documentElement.clientWidth+' px';
document.body.innerHTML='<p>'+result+'</p>';console.log(result)
}catch(err){document.body.innerHTML='<p>FAIL '+String(err)+'</p>';console.error(err)}
</script>"""
    t=re.sub(r'"original":"/Volumes/[^"]+\.png"','"original":"on-disk"',t)
    dest=P/'tmp'/'ui-test.html' 
    dest.write_text(t.replace('</body>',js+'</body>'))
if __name__=='__main__':
    check(OUT if sys.argv[1]=='final' else P/'tmp'/('preview-'+sys.argv[1]))
