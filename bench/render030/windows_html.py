"""Local, self-contained overview of pre-registered flight windows."""
import csv,json
from package_217 import R
with (R/'Duo/Holdout/Windows.csv').open() as f:
 data=[[int(r['block']),int(r['position']),r['scope'],float(r['dt_ms']),r['heat'],float(r['gpu_completion_ms']),float(r['encode_ms']),float(r['wait_ms']),int(r['uploads'])] for r in csv.DictReader(f)]
assert len(data)==84
view="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>诺拉湖 · 12 趟上屏实测</title>
<style>
:root{color-scheme:light dark;--cool:#168a87;--warm:#d77839;--line:var(--border,rgba(129,136,145,.32));--sub:var(--muted-foreground,#75818d)}
@media(prefers-color-scheme:dark){:root{--cool:#5ac7bd;--warm:#ffaa6a;--sub:#a0a8b5}}
html,body{font-family:var(--font-sans,-apple-system,BlinkMacSystemFont,sans-serif);margin:0;padding:0}body{color:var(--foreground,CanvasText);font-size:14px;font-variant-numeric:tabular-nums;line-height:1.52}
main{max-width:798px;margin:auto;padding:0}p{margin:4px 0}h2{margin:0;font-size:17px;font-weight:650}.sub{color:var(--sub);font-size:12px}.top,nav,.legend{display:flex;align-items:center;gap:6px 12px;flex-wrap:wrap}.top{justify-content:space-between}nav{margin:14px 0 12px;gap:6px}
button,select{margin:0;outline-offset:3px;font:inherit;font-size:12px;color:inherit;border-radius:7px;background:transparent;border:1px solid var(--line);padding:5px 9px}
button{cursor:pointer}button[aria-pressed=true]{background:color-mix(in srgb,var(--cool) 12%,transparent);border-color:var(--cool)}select{max-width:100%}
.legend{font-size:12px}.legend i{display:inline-block;width:9px;height:9px;background:var(--cool);border-radius:2px;margin-right:5px}.legend .orange{background:var(--warm)}
.legend span:last-child{margin-left:auto}.axis,.row{display:grid;grid-template-columns:104px minmax(70px,1fr) 112px;column-gap:9px;align-items:center}
.axis{font-size:11px;color:var(--sub);margin-top:10px}.axis div:nth-child(2){display:flex;justify-content:space-between}.axis div:last-child{text-align:right}
.row{height:47px;border-bottom:1px solid var(--line)}.label{line-height:1.25;font-size:13px}.label small{display:block;color:var(--sub);font-size:10.5px;margin-top:3px}
.track{height:28px;position:relative;background:repeating-linear-gradient(90deg,var(--line) 0 1px,transparent 1px 25%);border-right:1px solid var(--line)}
.bar{position:absolute;height:8px;left:0;top:4px;background:var(--cool);border-radius:0 2px 2px 0}.bar.after{background:var(--warm);top:16px}
.values{text-align:right;white-space:nowrap;font-size:12px;line-height:1.3}.values b{font-weight:550;display:block;font-size:12px}
#context{margin:9px 0 4px;font-size:12px}.row:last-child{border-bottom:0}.note{border-top:1px solid var(--line);padding-top:10px;font-size:12px;color:var(--sub)}
@media(max-width:460px){.axis,.row{grid-template-columns:84px minmax(42px,1fr) 92px;column-gap:6px}.label{font-size:12px}.values,.values b{font-size:11px}.label small{font-size:10px}.legend{gap:6px}.axis{font-size:10px}button,select{padding:5px 7px;font-size:11px}.row{height:45px}}
</style></head><body><main>
<div class="top"><h2>诺拉湖连续飞行 · iPhone Duo</h2><span class="sub">Build 217　Arc 07　均衡 RT</span></div>
<p class="sub">12 趟实测，每组连飞三趟。以真实上屏间隔衡量，数值越小越流畅。</p>
<nav id="pick"><button data-mode="all" aria-pressed="true">四组合计</button><button data-mode="1">黄昏</button><button data-mode="0">白天</button><select id="pair" aria-label="按采集组查看"><option value="">按组查看</option><option value="0">第 1 组 · 黄昏</option><option value="1">第 2 组 · 白天</option><option value="2">第 3 组 · 白天</option><option value="3">第 4 组 · 黄昏</option></select></nav>
<div class="legend"><span><i></i>首趟</span><span><i class="orange"></i>第三趟</span><span>平均毫秒 / 帧</span></div>
<div class="axis"><div>飞行位置</div><div><span>0</span><span>15</span><span>30</span><span>45</span><span>60</span></div><div>首趟 → 第三趟</div></div>
<div id="rows" aria-live="polite"></div><div id="context"></div>
<p class="note">组前间隔 240 秒，组内间隔 10 秒。各组等权，差值按未舍入数据计算。第三趟热级均高于首趟，无法分离运行次序和热状态的影响。</p></main>
<script>
const values=DATASET;
const ranges=[['W1','港铁进老城','6.18–7.18 s'],['W2','绿穹顶','8.60–9.60 s'],['W3','进入湖心','13.12–14.12 s'],['W4','湖心','14.30–15.30 s'],['W5','东岸高楼','16.30–17.30 s'],['W6','越顶','17.80–18.80 s'],['all','全程','0–21 s']];
const all=[...document.querySelectorAll('button')],sel=document.querySelector('#pair');
function show(mode='all',id=''){
 const groups=id!==''?[+id]:mode==='1'?[0,3]:mode==='0'?[1,2]:[0,1,2,3];
 const get=(s,j,key=3)=>values.filter(v=>groups.includes(v[0])&&v[1]===j&&v[2]===s).reduce((sum,v)=>sum+v[key],0)/groups.length;
 all.forEach(b=>b.setAttribute('aria-pressed',String(id===''&&b.dataset.mode===mode)));
 document.querySelector('#rows').innerHTML=ranges.map(([s,name,time])=>{
  const a=get(s,0),b=get(s,2),d=b-a;
  return `<div class="row"><div class="label">${name}<small>${time}</small></div><div class="track"><div class="bar" style="width:${a/0.6}%"></div><div class="bar after" style="width:${b/0.6}%"></div></div><div class="values">${a.toFixed(2)} → ${b.toFixed(2)}<b>${d>0?'+':''}${d.toFixed(2)} ms</b></div></div>`
 }).join('');
 const line=(k)=>[0,2].map(j=>get('W4',j,k).toFixed(2)).join(' → ');
 document.querySelector('#context').textContent='湖心窗口内，GPU 完成间隔 '+line(5)+' ms，CPU 编码 '+line(6)+' ms。'+(id!==''?'该组三趟热级为 '+values.filter(v=>v[0]==+id&&v[2]==='W4').map(v=>v[4]).join('、')+'。':'');
}
all.forEach(b=>b.onclick=()=>{sel.value='';show(b.dataset.mode)});sel.onchange=()=>show('all',sel.value);show()
</script></body></html>"""
(R/'Windows.html').write_text(view.replace('DATASET',json.dumps(data,separators=(',',':'))))
