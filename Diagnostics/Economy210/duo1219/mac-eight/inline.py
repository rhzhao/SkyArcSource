from pathlib import Path
import os,base64
d=Path(os.environ['D']);r=Path(os.environ['R'])
s=(r/'chart.html').read_text().replace('</html>','')
s+="""
<style>.labels{display:flex;justify-content:space-between;margin:6px 0;font-size:12px}.picture{position:relative;aspect-ratio:1000/703;overflow:hidden;border-radius:var(--radius);touch-action:pan-y;cursor:ew-resize}.picture img{position:absolute;top:0;left:0;width:100%;height:100%;user-select:none;pointer-events:none}#pos{display:block;width:100%;margin:10px 0 6px;accent-color:var(--chart-2)}#line{position:absolute;top:0;bottom:0;left:48%;width:2px;background:white;box-shadow:0 0 4px #0009}
#front{clip-path:inset(0 52% 0 0)}.intro{margin-top:15px;border-top:1px solid var(--border);padding-top:10px}
</style>
<div class="intro"><b>20　黄昏 · 低密度住宅</b>　<span class="caption">拖动看草坡长影和右岸反光</span></div>
<div class="labels"><span>左　省电</span><span>均衡开光追　右</span></div>
<div class="picture" id="pic"><img src="RIGHT" alt="20 右侧均衡开光追"><img id="front" src="LEFT" alt="20 左侧省电"><div id="line"></div></div>
<input id="pos" type="range" min="0" max="100" value="48" aria-label="20 号拉帘比较">
<script>
const slider=document.querySelector('#pos'), photo=document.querySelector('#pic');
function moveSplit(x){x=Math.max(0,Math.min(100,x));slider.value=x;document.querySelector('#line').style.left=x+'%';document.querySelector('#front').style.clipPath='inset(0 '+(100-x)+'% 0 0)'}
slider.oninput=()=>moveSplit(+slider.value);
function shift(e){const box=photo.getBoundingClientRect(); moveSplit(100*(e.clientX-box.left)/box.width)}
photo.onpointerdown=e=>{photo.setPointerCapture(e.pointerId);shift(e)};
photo.onpointermove=e=>{if(photo.hasPointerCapture(e.pointerId))shift(e)};
</script></html>"""
for side,a in [('LEFT','E'),('RIGHT','B')]:
 s=s.replace(side,'data:image/jpeg;base64,'+base64.b64encode((d/f'thumbs/{a}/20.jpg').read_bytes()).decode())
(r/'inline.html').write_text(s)
