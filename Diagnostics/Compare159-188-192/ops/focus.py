"""Show the two captures and the reason to revisit a specific peak, without changing a PNG."""
from pathlib import Path
import os
d=Path(os.environ['D'])/'ops'
def patch(name,s,t):
    p=d/name
    v=p.read_text()
    assert v.count(s)==1,(name,s[:40])
    p.write_text(v.replace(s,t))
patch('gallery.py',"a['extra']={}","""a['proof']={}
for r in rows('repeat'):
 key_=r['id']+'/'+r['mode']
 a['proof'][key_]=subset(r,'first_gt8 second_gt8 both_gt8 stable_gt8 first_peak first_peak_x first_peak_y second_at_peak self188_at_peak self192_at_peak')
assert len(a['proof'])==112
a['extra']={}""")
patch('gallery.html','<div class="wide"><div id="wipe"', '''<div id="verification" class="hint" style="margin:8px 0 15px;line-height:1.8;border-left:3px solid var(--ac);padding-left:12px"></div>
<div class="wide"><div id="wipe"''')
patch('gallery.html',"['192 原生复拍',2,9]", """['均衡 188 / 192',3,5],['188 与 192 原生复拍',7,9],['188 与 192 均衡复拍',10,12],['192 原生复拍',2,9]""")
patch('gallery.html',"$('explain').textContent=notes.join(' ');","""$('explain').textContent=notes.join(' ');
 const check=$('verification');check.replaceChildren();
 const pairCode=[i,j].sort((a,b)=>a-b).join('/');
 const mode=({'0/2':'native','3/5':'balanced','7/9':'native','10/12':'balanced'})[pairCode];
 check.hidden=!mode;
 if(mode){
   const a=data.proof[idx+'/'+mode],p=a.first_peak_x,q=a.first_peak_y;
   const slot3=state.n>=29&&state.n<=42;
   check.append(idx+'　'+(mode==='native'?'原生':'均衡')+' · 两轮比对　',slot3?'这里同时改变了太阳和天气表现。':'');
   check.append('188 与 192 相差超过 8 级的像素，首拍 '+a.first_gt8.toLocaleString()+'，复拍 '+a.second_gt8.toLocaleString()+'。两次都超过 8 且各自复拍变化不超过 2 的有 '+a.stable_gt8.toLocaleString()+' 个。');
   if(a.first_peak>0){
     const bar=document.createElement('div');bar.style.marginTop='6px';
     const locate=tab('查看首拍最大差异处',()=>{
      setZone(-1,(p+.5)/2853,(q+.5)/2007);
      if($('wipe').dataset.zoom!=='1')$('zoom').click();
      $('wipe').scrollIntoView({block:'center',behavior:'smooth'});
     },false);
     bar.append(locate,'　坐标 ('+p+', '+q+') · 首拍差 '+a.first_peak+'，复拍差 '+a.second_at_peak+'。同版本重拍，188 差 '+a.self188_at_peak+'，192 差 '+a.self192_at_peak+'。');
     check.append(bar);
   }
 }
""")
patch('gallery.html',"load(clamp(parseInt(args.get('id'),10)||7,1,56));","""if(args.has('pair')&&/^([0-9]|1[0-2])$/.test(args.get('pair'))&&presets[Number(args.get('pair'))]){
 const [,l,r]=presets[Number(args.get('pair'))];$('one').value=l;$('two').value=r;
}
load(clamp(parseInt(args.get('id'),10)||7,1,56));
if(args.get('zoom')==='1')$('zoom').click();""")
patch('gallery.html','这里同时改变了太阳和天气表现。','这里的落日和暮光采用不同光照。')
patch('gallery.html','<a href="data/matched-bound.csv">159 同分辨率补测</a>', '<a href="data/matched-bound.csv">159 同分辨率补测</a><a href="data/excluded.csv">未纳入的缺戳样本</a>')
