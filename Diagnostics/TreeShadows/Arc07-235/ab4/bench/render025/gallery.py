"""Use a single fixed mapping for all 56 full-resolution, unmodified pairs."""
from run import D,digest
from pathlib import Path
import csv,json,math,re
R=Path('/Volumes/SkyArcStorage/Deliveries/Materials211')
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
r=read(R/'checked.csv')
names=re.findall(r'leg\("([^"]+)"', (D/'frozen/graphics/src/apple/route.rs').read_text())
assert len(names)==14
periods=['白天','黄昏','暮光','夜间']
def camera(i,t):
    def smooth(x):
        u=min(max(x,0.),1.)
        return u*u*(3.-2.*u)
    if i<5:
        u=t+[0,9,17,23,28][i]
        h=smooth((u-17)/7)
        y=15+165*smooth((u-9)/6)+435*h-275*smooth((u-26)/10)
        pitch=10+9*h
    else:
        y,pitch=[(195,19),(263,15),(212,27),(2620,22),(816,12),(1270,23),(910,24),(580,22),(690,16)][i-5]
    return round(y+36*math.sin(math.radians(pitch)),1)
entries=[]
assert len(r)==56
index=['# 211 修订版原图对照','', 'M5 Pro 离屏原生 2853 × 2007，外部视角，硬件光追，原天气。A 为冻结对照，B 为 FP32 地形加海面可见性判定。相机海拔按 route.rs 的外置镜头公式算出。复拍与原件相同时链接共用。峰差为 RGB 单通道最大绝对差，范围 0–255。','']
for n,row in enumerate(r):
    key=row['id']
    assert key==f'{n+1:02d}'
    if n%14==0:
        index+=['','## '+periods[n//14],'','| 编号 | 机位 | 秒 | 海拔 m | 首拍 | 复拍 | 峰差 首次 / 复拍 |','|---|---|---:|---:|---|---|---:|']
    for a in ('A','B','A2','B2'):
        p=Path(row[a]);assert p.name==key+'.png' and p.is_file()
        assert digest(p)==digest(D/'run/Checked-photo-2'/p.parent.name/p.name)
    t=int(row['ms'])/1000
    alt=camera(n%14,t)
    links=lambda a:f"[{a}]({row[a]})"
    label=f"{key}　{periods[n//14]} · {names[n%14]}"
    entries.append(dict(label=label,t=t,alt=alt,peak=row['first_peak'],repeat=row['repeat_peak'],**{a:str(Path(row[a]).relative_to(R)) for a in ('A','B','A2','B2')}))
    index.append(f"| {key} | {names[n%14]} | {t:g} | {alt} | {links('A')} · {links('B')} | {links('A2')} · {links('B2')} | {row['first_peak']} / {row['repeat_peak']} |")
(R/'Comparison.md').write_text('\n'.join(index)+'\n')
html='''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc · 211 原图对照</title><style>
*{box-sizing:border-box}body{color:#edf3fc;background:#0e1822;font:15px system-ui;margin:0 auto;max-width:1480px;padding:16px}
header,nav,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}
h1{font-size:20px;margin:0 auto 0 0}button,select,a{font:inherit;background:#203849;color:#f7feff;padding:7px 11px;border:0;border-radius:6px;text-decoration:none;cursor:pointer}
main{position:relative;overflow:auto;background:#020812}section{position:relative;margin:auto}img{width:100%;display:block}#candidate{position:absolute;inset:0;clip-path:inset(0 0 0 var(--x))}#rule{position:absolute;top:0;bottom:0;left:var(--x);width:2px;background:white;pointer-events:none}input[type=range]{flex:1;accent-color:#59dfc9;min-width:95px}small{color:#86ccc6}#err{color:#ffd398}
</style>
<header><h1>SkyArc　原生画质对照</h1><small>BUILD 210　/　211 研究版　·　2853 × 2007</small></header>
<nav><button id="prev">上一张</button><select id="shot" aria-label="图号"></select><button id="next">下一张</button><label><input type="checkbox" id="again">复拍</label><label><input type="checkbox" id="zoom">原尺寸</label><span id="meta"></span></nav>
<footer><a id="left" target="_blank">A 原图</a><input id="slider" type="range" value="50" min="0" max="100" aria-label="对照分割线"><a id="right" target="_blank">B 原图</a></footer>
<div id="err"></div><main><section id="pair"><img id="base" alt="A"><img id="candidate" alt="B"><i id="rule"></i></section></main>
<footer>左侧为冻结基线，右侧为地形与海面判定组合。拖动滑杆比较，方向键换图。<a href="Comparison.md">原图索引</a></footer>
<script>
const data=__DATA__,get=id=>document.getElementById(id),sel=get('shot');
data.forEach((r,i)=>sel.add(new Option(r.label,i)));
let serial=0;
function paint(){
const k=++serial,r=data[sel.selectedIndex],t=get('again').checked,a=r[t?'A2':'A'],b=r[t?'B2':'B'];
get('meta').textContent=r.t+' 秒 · 海拔 '+r.alt+' m · 峰差 '+(t?r.repeat:r.peak);
get('pair').style.visibility='hidden';get('err').textContent='正在读取两张原图…';
get('left').href=a;get('right').href=b;get('base').src=a;get('candidate').src=b;
Promise.all([get('base').decode(),get('candidate').decode()]).then(()=>{if(k===serial){get('pair').style.visibility='visible';get('err').textContent=''}}).catch(()=>{if(k===serial)get('err').textContent='当前查看器无法读取同目录图片。请用浏览器从存储盘打开本页，或用 Comparison.md 中的原图链接。'});
}
get('zoom').onchange=()=>get('pair').style.width=get('zoom').checked?'2853px':'100%';
get('again').onchange=sel.onchange=paint;
function move(d){sel.selectedIndex=(sel.selectedIndex+56+d)%56;paint()}
get('prev').onclick=()=>move(-1);get('next').onclick=()=>move(1);
document.onkeydown=e=>{if(['INPUT','SELECT'].includes(e.target.tagName))return;if(e.key==='ArrowLeft')move(-1);if(e.key==='ArrowRight')move(1)};
get('slider').oninput=()=>get('pair').style.setProperty('--x',get('slider').value+'%');
get('slider').oninput();paint();
</script></html>'''
(R/'Compare.html').write_text(html.replace('__DATA__',json.dumps(entries,ensure_ascii=False)))
