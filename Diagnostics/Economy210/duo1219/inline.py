from measure import *
import base64
def build(data,dest):
 html="""<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
body{margin:0;color:var(--foreground);font:14px/1.38 var(--font-sans);font-variant-numeric:tabular-nums}*{box-sizing:border-box}
button{font:inherit;padding:4px 10px;background:transparent;color:inherit;border:1px solid var(--border);border-radius:var(--radius);cursor:pointer}button[aria-pressed=true]{background:var(--secondary);font-weight:600;border-color:var(--foreground)}
header,nav,.labels,.legend{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header,.labels{justify-content:space-between}.legend{gap:16px;font-size:13px;margin:10px 0 5px}
i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px}
.E{background:var(--chart-2)}.R{background:var(--chart-4)}.B{background:var(--chart-1)}
.g{display:grid;grid-template-columns:73px 1fr;align-items:center;gap:8px;border-top:1px solid var(--border);padding:7px 0}
.g small,.sub{font-size:12px;opacity:.78}.bar{display:flex;align-items:center;gap:6px;height:18px;font:12px var(--font-mono)}
.bar u{border-radius:0 3px 3px 0;display:inline-block;height:11px}
header{padding:6px 0}.labels{font-size:12px;margin:5px 0}.sep{margin-top:12px;border-top:1px solid var(--border);padding-top:10px}
.pic{position:relative;aspect-ratio:1000/703;overflow:hidden;border-radius:var(--radius);touch-action:pan-y;cursor:ew-resize}
.pic img{position:absolute;top:0;left:0;width:100%;height:100%;user-select:none;pointer-events:none}#pos{display:block;width:100%;margin:7px 0 6px;accent-color:var(--chart-2)}
#line{position:absolute;top:0;bottom:0;left:48%;width:2px;background:white;box-shadow:0 0 4px #0009}
#front{clip-path:inset(0 52% 0 0)}
@media(max-width:480px){.legend{font-size:12px;gap:9px}.g{grid-template-columns:62px 1fr}.bar{font-size:11px}nav{gap:5px}button{padding:4px 8px;font-size:12px}}
</style></head><body>
<header><strong>iPhone Duo · Build 210</strong><nav><button id="all" aria-pressed="true">全程</button><button id="city">城区</button><button id="core">住宅与高楼</button></nav></header>
<div class="legend"><span><i class="E"></i>省电</span><span><i class="R"></i>均衡关光追</span><span><i class="B"></i>均衡开光追</span></div>
<div id="groups"></div><div class="sub">实飞平均 FPS。各档每时段一趟，白天从省电开始，黄昏反序。设备热态会影响读数。</div>
<header class="sep"><strong id="title">20　黄昏住宅区</strong><nav><button id="n20" aria-pressed="true">20 树影</button><button id="n22">22 水面</button></nav></header>
<div class="labels"><span>左　省电</span><span>均衡开光追　右</span></div>
<div class="pic" id="pic"><img id="back" alt="右侧均衡开光追"><img id="front" alt="左侧省电"><div id="line"></div></div>
<input id="pos" type="range" min="0" max="100" value="48" aria-label="拖动比较两档画面"><div class="sub" id="tip"></div>
<script>
const rows=STATS,imgs=IMGS,$=id=>document.getElementById(id);
function choose(v){for(const id of ['all','city','core'])$(id).setAttribute('aria-pressed',id===v);
$('groups').innerHTML=[0,1].map((p)=>{let col=rows[p][v];
return '<div class="g"><div><b>'+['白天','黄昏'][p]+'</b><br><small>'+col.n+' 段</small></div><div>'+['E','R','B'].map(a=>'<div class="bar"><u class="'+a+'" style="width:'+col[a]/60*76+'%"></u>'+col[a].toFixed(1)+'</div>').join('')+'</div></div>'}).join('')}
for(const k of ['all','city','core'])$(k).onclick=()=>choose(k);choose('all');
function move(x){x=Math.max(0,Math.min(100,x));$('pos').value=x;$('line').style.left=x+'%';$('front').style.clipPath='inset(0 '+(100-x)+'% 0 0)'}
function show(n){$('front').src=imgs[n].E;$('back').src=imgs[n].B;
$('title').textContent=n===20?'20　黄昏住宅区':'22　黄昏林地低飞';
$('tip').textContent=n===20?'来回拖动，观察机尾下方草坪的树影和右岸水面。':'把分界线拖到左侧约三分之一处，观察水面上的折线。';
for(const q of [20,22])$('n'+q).setAttribute('aria-pressed',q===n);move(n===20?48:26)}
for(const n of [20,22])$('n'+n).onclick=()=>show(n);show(20);
$('pos').oninput=e=>move(+e.target.value);
function shift(e){const box=$('pic').getBoundingClientRect();move(100*(e.clientX-box.left)/box.width)}
$('pic').onpointerdown=e=>{$('pic').setPointerCapture(e.pointerId);shift(e)};
$('pic').onpointermove=e=>{if($('pic').hasPointerCapture(e.pointerId))shift(e)};
</script></body></html>"""
 imgs={n:{a:'data:image/jpeg;base64,'+base64.b64encode((D/f'thumbs/{a}/{n}.jpg').read_bytes()).decode() for a in 'EB'} for n in (20,22)}
 dest.write_text(html.replace('STATS',json.dumps(data)).replace('IMGS',json.dumps(imgs)))
if __name__=='__main__':
 v=rows(R/'summary.csv'); result=[]
 for p in ('0','1'):
  row={}
  for k in ('all','city','core'):
   sel={r['arm']:r for r in v if r['id']==k and r['period']==p}; assert len(sel)==3
   row[k]={'n':int(sel['E']['legs']),**{a:float(sel[a]['fps']) for a in 'ERB'}}
  result.append(row)
 build(result,R/'inline.html')
