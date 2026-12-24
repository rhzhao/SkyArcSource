from pathlib import Path
import csv, json
dest=Path('reports/apple164')
t=list(csv.DictReader((dest/'timing.csv').open()))
vals={key:[list(map(float,[v['elapsed_p50_ms'],v['elapsed_p95_ms']])) for v in sorted(t,key=lambda x:(x['view'],x['build'])) if v['mode']==key]for key in ('fixed','motion')}
doc='''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SkyArc A1 · 163 与 164 帧耗时</title><style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground,#222);font:14px/1.52 var(--font-sans,system-ui,sans-serif);font-variant-numeric:tabular-nums}main{--old:var(--chart-3,#8a769d);--new:var(--chart-1,#007890);--line:var(--border,#ddd);--sub:var(--muted-foreground,#64656a)}
h2{font-size:16px;font-weight:650;margin:0}header,nav,.legend,.pair,.legend span,.heading{display:flex;align-items:center}header,nav,.heading{gap:8px;flex-wrap:wrap;justify-content:space-between}.legend,.legend span{gap:6px}.legend{gap:13px;font-size:12px;color:var(--sub)}.legend i{width:9px;height:9px;border-radius:2px}nav{margin:10px 0 8px}.seg{display:flex;gap:2px;background:var(--muted,#eee);padding:3px;border-radius:8px}button{font:inherit;font-size:12px;border:0;border-radius:6px;padding:5px 10px;cursor:pointer;color:var(--sub);background:none}button[aria-pressed=true]{color:var(--foreground,#222);font-weight:600;background:var(--background,#fff);box-shadow:0 1px 2px #0001}button:focus-visible{outline:2px solid var(--ring,#168992)}
.pair{gap:7px;height:20px}.pair i{height:9px;border-radius:0 2px 2px 0}.pair span{font-size:12px}
.row{display:grid;grid-template-columns:120px minmax(0,1fr) 58px;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}.row:last-of-type{border:0}.name small,.heading,footer{font-size:12px;color:var(--sub)}.name small{display:block}.name{font-weight:550;font-size:13px}.name b{display:inline-block;font-size:11px;color:var(--sub);width:21px;font-weight:500}.name small{font-weight:400;padding-left:21px}.saving{text-align:right;font-weight:650}.bars{border-left:1px solid var(--line)}.bars>div{padding-right:39px}.bars i{flex-shrink:0}.bars .pair:nth-child(2) span{font-weight:600}footer{margin-top:8px;line-height:1.6}.heading{margin-top:6px}
@media(max-width:470px){.row{grid-template-columns:95px minmax(0,1fr) 46px;gap:6px}.name{font-size:12px}.name small{font-size:11px}.saving{font-size:13px}button{padding:5px 7px}.pair{gap:4px}.bars>div{padding-right:35px}}
</style></head><body><main>
<header><h2>SkyArc A1 · GPU 渲染对照</h2><div class="legend"><span><i style="background:var(--old)"></i>Build 163</span><span><i style="background:var(--new)"></i>Build 164</span></div></header>
<nav><div class="seg" role="group" aria-label="相机"><button data-mode="motion">连续运动</button><button data-mode="fixed">固定机位</button></div>
<div class="seg" role="group" aria-label="统计"><button data-stat="0">中位数</button><button data-stat="1">P95 慢帧</button></div></nav>
<div class="heading"><span id="metric"></span><span>耗时降幅</span></div>
<section aria-live="polite"></section><footer></footer>
<script>
const data=DATA;
const names={'03':['东岸湖面','白天'],'15':['湖西体育公园','黄昏'],'20':['机场与机库','落日'],'25':['港湾与远岛','夜间'],'33':['掠海外视角','白天'],'34':['驾驶舱','白天']};
const pick=s=>document.querySelector(s); let mode='motion',stat=1;
function render(){
 const moving=mode==='motion',rows=data[mode], ids=moving?['03','33','34']:['03','15','20','25','33','34'];
 document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode||b.dataset.stat===String(stat)));
 const max=Math.max(...rows.map(v=>v[stat]));
 pick('#metric').textContent=(moving?'相邻帧 GPU 完成间隔':'编码至 GPU 完成')+' · 毫秒，越短越好';
 pick('section').innerHTML=ids.map((id,i)=>{
 const a=rows[2*i][stat],b=rows[2*i+1][stat];
 const bar=(v,c)=>'<div class="pair"><i style="background:var(--'+c+');width:'+100*v/max+'%"></i><span>'+v.toFixed(2)+'</span></div>';
 return '<div class="row"><div class="name"><b>'+id+'</b>'+names[id][0]+'<small>'+names[id][1]+(id==='03'&&moving?' · 转向':'')+'</small></div><div class="bars">'+bar(a,'old')+bar(b,'new')+'</div><div class="saving">'+((a-b)*100/a).toFixed(1)+'%</div></div>';
 }).join('');
 pick('footer').textContent='M5 Pro · 硬件光追 · '+(moving?'1536 × 960，每版每机位 600 个间隔。东岸按完整画质转向。':'1024 × 640，每版每机位 120 帧。逐帧等待 GPU 完成。')+(stat?'P95 表示 95% 的样本耗时不超过该值。':'')+'离屏测试，未计界面、超分和上屏。';
}
document.querySelectorAll('button').forEach(b=>b.onclick=()=>{if(b.dataset.mode)mode=b.dataset.mode;else stat=Number(b.dataset.stat);render()});render()
</script></main></body></html>'''
(dest/'bench.html').write_text(doc.replace('=DATA;', '='+json.dumps(vals)+';'))
