from common import *
data=rows(R/'steady/overview.csv')
raw={key:{int(cut):[{k:float(z[k]) for k in ('fps','worst','p99_ms','p95_ms','oldtown_fps','east_fps')} for z in data if z['cut_ms']==cut and z['cohort']==key]for cut in ['0','500','1000','2000']}for key in {x['cohort'] for x in data}}
assert all(len(v)in [1,2]for w in raw.values()for v in w.values())
page="""<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Duo 实飞分段</title>
<style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground,CanvasText);font:14px/1.5 var(--font-sans,system-ui);font-variant-numeric:tabular-nums}select,button{font:inherit;color:inherit;border:1px solid var(--border,#8888);border-radius:var(--radius,7px);background:transparent;padding:6px 10px;cursor:pointer}select{width:100%;max-width:355px;background:var(--card,Canvas)}.wrap,.legend,.controls,.head{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.wrap,.head{justify-content:space-between}.controls{gap:5px}button{min-width:44px;padding:5px 8px}button[aria-pressed=true]{background:var(--secondary,#8882);font-weight:650;border-color:var(--foreground,currentColor)}.legend,small,.note{color:var(--muted-foreground,GrayText);font-size:12px}.legend{margin:13px 0 12px;gap:15px}.dot{display:inline-block;height:9px;width:9px;border-radius:2px;margin-right:5px}.a{background:var(--chart-2,#397fa8)}.f{background:var(--chart-1,#c17435)}section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 22px}.metric{border-top:1px solid var(--border,#8886);padding-top:8px}.head{margin-bottom:4px;font-size:13px;gap:3px}.line{display:grid;grid-template-columns:14px 1fr 56px;align-items:center;gap:5px;height:22px;font-size:13px}.val{text-align:right;font-family:var(--font-mono,monospace)}.track{position:relative;height:9px;background:var(--secondary,#8882);border-radius:2px}.bar{height:9px;border-radius:2px}.target{position:absolute;top:-3px;height:15px;width:1px;background:var(--foreground,CanvasText)}.note{margin:13px 0 5px;max-width:68ch}b{font-weight:620}@media(max-width:545px){section{grid-template-columns:1fr;gap:10px}select{max-width:none}.wrap{gap:10px}.line{height:20px}}
</style><body>
<div class="wrap"><select id="group" aria-label="选择时段和样本组">
<option value="day_bal_confirm">白天 · 均衡确认 · 每臂 4 趟</option><option value="day_bal_repeat">白天 · 均衡复测 · 每臂 2 趟</option><option value="dusk_bal_deepen">黄昏 · 均衡深化 · 每臂 4 趟</option><option value="day_bal_deepen">白天 · 均衡深化 · 每臂 4 趟</option>
<option value="day_bal_AA">白天 · 均衡原版 · 8 趟</option><option value="dusk_bal_AA">黄昏 · 均衡原版 · 8 趟</option>
<option value="day_nat_AA">白天 · 原生原版 · 8 趟</option><option value="dusk_nat_AA">黄昏 · 原生原版 · 8 趟</option><option value="dusk_nat_rep">黄昏 · 原生原版复测 · 8 趟</option></select>
<div class="controls" aria-label="正式航程起算点"><button data-c="0">全程</button><button data-c="500">0.5 秒后</button><button data-c="1000">1 秒后</button><button data-c="2000">2 秒后</button></div></div>
<div class="legend"><span><i class="dot a"></i>A 原版</span><span id="fl"><i class="dot f"></i>F 老城材质</span><span>竖线为目标</span><span>上屏间隔越短越好</span></div>
<section aria-live="polite" id="metrics"></section><div class="note" id="note"></div>
<script>
const data=REPLACE_DATA;let cut=1000;
const group=document.getElementById("group"), metrics=document.getElementById("metrics");
const defs=[['fps','航程平均','FPS',50,0],['worst','最慢一秒','帧',32,30],['oldtown_fps','老城','FPS',50,45],['east_fps','东岸 CBD','FPS',50,45],['p95_ms','上屏 P95','毫秒',165,0],['p99_ms','上屏 P99','毫秒',165,0]];
function paint(){
 const a=data[group.value][cut],both=a.length===2;
 document.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",Number(b.dataset.c)===cut?"true":"false"));
 document.getElementById("fl").hidden=!both;
 metrics.innerHTML=defs.map(([k,label,unit,max,t])=>{
 let diff=both?a[1][k]-a[0][k]:0;
 let hint=both?"F − A "+(diff>0?"+":"")+diff.toFixed(2):"仅 A";
 return '<div class="metric"><div class="head"><b>'+label+' <small>'+unit+'</small></b><small>'+hint+'</small></div>'+a.map((d,i)=>'<div class="line"><span>'+(i?'F':'A')+'</span><div class="track"><div class="bar '+(i?'f':'a')+'" style="width:'+100*d[k]/max+'%"></div>'+(t?'<i title="目标 '+t+'" class="target" style="left:'+100*t/max+'%"></i>':'')+'</div><span class="val">'+d[k].toFixed(3)+'</span></div>').join('')+'</div>'}).join('');
 document.getElementById("note").textContent="Build 221 · "+(cut?"从正式起点后 "+cut/1000+" 秒计至 21 秒":"正式 21 秒全程")+"。两端均在窗内才计间隔。城区目标 45 FPS，最慢整秒目标 30 帧。"+(group.value==='dusk_bal_deepen'?'黄昏没有独立确认。':'')+(both?'两个方案都存在漂移告警。':'没有同档配对候选计入本组。')+"截窗不能证明资产已驻留。";}
document.querySelectorAll("button").forEach(b=>b.onclick=()=>{cut=Number(b.dataset.c);paint()});group.onchange=paint;paint();
</script></body></html>"""
with (R/'steady/chart.html').open('x') as f:f.write(page.replace('REPLACE_DATA',json.dumps(raw,ensure_ascii=False,sort_keys=True)))
