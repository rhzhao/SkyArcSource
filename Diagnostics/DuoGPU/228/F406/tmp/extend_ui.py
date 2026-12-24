from pathlib import Path
f=Path('review-ui.html')
s=f.read_text().replace('#spot[hidden]{display:none}', '''#spot[hidden]{display:none}
.focusTools{margin-top:10px;display:flex;gap:7px;align-items:center;flex-wrap:wrap}
.focusTools label{flex:1;min-width:98px}
#zoom[aria-pressed=true]{color:var(--paper)}
.stage.zoomed img{image-rendering:pixelated;max-width:none;max-height:none;object-fit:fill}
.stage.zoomed #s2{clip-path:inset(0 0 0 var(--clip,50%))}
.stage .pin{z-index:2}
#split{z-index:1}
#spot{z-index:3}
body{overflow-wrap:break-word}''')
s=s.replace('<small id="status" hidden>', '''<div class="focusTools"><button id="zoom" aria-pressed="false">放大差点</button><button id="mark" aria-pressed="true">显示标记</button><small id="centerInfo"></small></div>
<small id="status" hidden>''')
s=s.replace("function split(n){","""let zoomed=false,mark=true,hot=null;
function arrange(){
 if(!hot)return;
 const stage=el('stage'),spot=el('spot'),p=hot;
 const z=zoomed&&p.changed?14:1;
 const x=p.changed?(p.x+.5)/2853:.5,y=p.changed?(p.y+.5)/2007:.5;
 const dx=Math.min(0,Math.max(1-z,.5-z*x)),dy=Math.min(0,Math.max(1-z,.5-z*y));
 stage.classList.toggle('zoomed',z>1);
 stage.style.setProperty('--clip',((Number(el('slider').value)-dx*100)/z)+'%');
 for(const id of ['s1','s2']){
   const a=el(id);
   Object.assign(a.style,{width:100*z+'%',height:100*z+'%',top:dy*100+'%',left:dx*100+'%',right:'auto',bottom:'auto'})
 }
 spot.style.left=(dx+z*x)*100+'%';spot.style.top=(dy+z*y)*100+'%';spot.hidden=!p.changed||!mark;
 el('zoom').disabled=el('mark').disabled=!p.changed;
 el('zoom').setAttribute('aria-pressed',String(z>1));el('mark').setAttribute('aria-pressed',String(!!p.changed&&mark));
 write('zoom',z>1?'回到全图':'放大差点');write('mark',p.changed&&mark?'隐藏标记':'显示标记');
 write('centerInfo',p.changed?'最大差点 ('+p.x+', '+p.y+')'+(z>1?' · 14×':''):'本机位同图')
}
el('zoom').onclick=()=>{zoomed=!zoomed;arrange()};
el('mark').onclick=()=>{mark=!mark;arrange()};
function split(n){""")
s=s.replace("el('stage').style.setProperty('--pc',i+'%')","el('stage').style.setProperty('--pc',i+'%');arrange()")
s=s.replace("const spot=el('spot');spot.hidden=!c.changed;\n if(c.changed){spot.style.left=(100*(c.x+.5)/2853)+'%';spot.style.top=(100*(c.y+.5)/2007)+'%'}","hot=c;zoomed=false;mark=true;split(50)")
s=s.replace('拖动分界线切换原图，点击图名可看全尺寸。圆圈标出一个最大差点。','拖动分界线切换原图，有差异时可放大到最大差点并隐藏标记。点击图名可看全尺寸。')
s=s.replace("el('zoom').disabled=el('mark').disabled=!p.changed;","el('zoom').disabled=el('mark').disabled=!p.changed;el('zoom').parentElement.hidden=!p.changed;")
s=s.replace("if(!hot)return;","if(!hot)return;")
f.write_text(s)
q=Path('ui_test.py')
s=q.read_text().replace("  must(el('spot').hidden===!D.photos", """  if(hot.changed) {
   el('zoom').click();must(pane.classList.contains('zoomed'),'zoom missing');
   split(75);
   const pc=Number.parseFloat(pane.style.getPropertyValue('--clip'));
   must(pc>0&&pc<100&&el('s2').style.width==='1400%','zoom clip');
   el('mark').click();must(el('spot').hidden,'visibility');
   el('mark').click();el('zoom').click();split(50);
   must(!pane.classList.contains('zoomed'),'zoom reset')
  }
  must(el('spot').hidden===!D.photos""")
q.write_text(s)
