#!/usr/bin/env python3
"""Make a static, offline gallery. Numbers come from shots.csv, never from directory order."""
import csv
from html import escape
from pathlib import Path

root=Path(__file__).resolve().parents[1]
def rows(name):
    with (root/name).open() as f:
        return list(csv.DictReader(f))

def build():
    delta={r['id']:r for r in rows('checks/phone.csv')}
    legs={(r['run'], r['id']):r for r in rows('legs.csv')}
    city=[r for r in rows('summary.csv') if r['group']=='城市八段' and r['period']=='合计' and r['run'].startswith('full172')]
    runs=[r['run'] for r in city]
    assert runs==['full172','full172b']
    shots=rows('shots.csv')
    assert len(shots)==56
    periods=['白天','黄昏','落日','夜间']
    items=[]
    for num,s in enumerate(shots,1):
        k=f'{num:02}'
        assert s['id']==k and s['path']==f'images/{k}.png'
        assert (root/s['path']).is_file()
        stage=periods[(num-1)//14]
        name=escape(s['scene'])
        title=f'{k}　{stage} · {name}'
        measurements=[legs[run,k] for run in runs]
        assert all(r['period']==stage and r['scene']==s['scene'] for r in measurements)
        a=delta[k]
        diff=f'变化 {int(a["pixels"]):,} 像素，RGB 平均绝对差 {float(a["mean"]):.6f} / 255' if int(a['pixels']) else 'RGB 逐像素一致'
        stats=''.join(f"""<tr><th scope="row">第{n}轮</th><td>{float(r['fps']):.1f}</td><td>{r['worst_1s']}</td><td>{float(r['p95']):.1f}</td><td>{float(r['longest']):.1f}</td></tr>""" for r,n in zip(measurements,'一二'))
        items.append(f"""<article id="shot-{k}" data-period="{stage}" data-index="{1+(num-1)%14}" >
<h2>{title}</h2><div class="compare"><a href="{s['path']}" aria-label="打开 {title} 原图"><img loading="lazy" decoding="async" width="2853" height="2007" src="{s['path']}" alt="{title}"></a><button type="button" class="switch" aria-pressed="false" data-path="{s['path']}">对照 169</button></div>
<div class="info"><span>高度 {float(s['y']):.0f} m</span> · <span>{float(s['speed']):.0f} m/s</span> · <span>M {float(s['mach']):.3f}</span> · 第 {float(s['t']):g} 秒</div>
<table><thead><tr><th>整段上屏</th><th>平均 FPS</th><th>最低一秒</th><th>P95 ms</th><th>最长 ms</th></tr></thead><tbody>{stats}</tbody></table>
<p>相对 169　{diff}</p>
<footer><a href="{s['path']}" download="{k}.png">下载 {k}.png</a><a href="../duo166/proof169/images/{k}.png">查看 169 同号原图</a></footer>
</article>""")
    options=''.join(f'<option value="{i}">{escape(s["scene"])}</option>' for i,s in enumerate(shots[:14],1))
    content="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc · Build 172 真机飞行图册</title>
<style>
:root{color-scheme:dark;--ink:#ecf4fc;--muted:#b4c3d4;--border:#2c3d4d;--sky:#8ddff6}
*{box-sizing:border-box}body{margin:0;background:#0a131d;color:var(--ink);font:15px/1.65 system-ui,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main,nav{max-width:1360px;padding:0 clamp(12px,3vw,48px);margin:auto}header{padding:36px 0 8px}
header small{font:600 12px ui-monospace,monospace;letter-spacing:1.8px;color:var(--sky)}
h1{font-size:clamp(24px,4vw,38px);margin:6px 0}p{margin:6px 0;color:var(--muted)}header p{max-width:84ch}
a{color:var(--sky);text-underline-offset:.24em}a:hover{color:white}
nav{position:sticky;top:0;display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding-block:14px;background:#0a131df5;z-index:1;border-bottom:1px solid var(--border)}
select,button{max-width:100%;font:inherit;font-size:14px;background:#172838;border:1px solid #354d62;color:var(--ink);padding:7px 10px;border-radius:7px}
button{cursor:pointer}button:disabled{opacity:.65}button:hover{background:#28475d}#count{color:var(--sky);margin-left:auto}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,470px),1fr));gap:24px;padding-bottom:60px}
article{min-width:0;border-bottom:1px solid var(--border);scroll-margin-top:130px}
h2{margin:18px 0 10px;font-size:18px}img{display:block;max-width:100%;height:auto;background:#112130;border-radius:6px}
.compare{position:relative}.switch{position:absolute;right:10px;bottom:10px;background:#0a131de6;padding:5px 10px;font-size:13px}.switch[aria-pressed="true"]{background:#9be4f7;color:#0c2130}
table{width:100%;font-size:clamp(12px,2.6vw,14px);border-collapse:collapse;white-space:nowrap}
td,th{padding:4px 0;text-align:right;border-bottom:1px solid var(--border)}th{font-weight:500;color:var(--muted)}th:first-child{text-align:left}
.info,article p,footer{font-size:13px;color:var(--muted)}.info{margin-top:12px}.info span{white-space:nowrap}
footer{display:flex;justify-content:space-between;margin:12px 0 16px}header a{margin-right:16px}
</style>
<main><header><small>SKYARC　 /　APPLE A1　 /　BUILD 172</small>
<h1>飞越 Kovik · 四时段实拍</h1>
<p>iPhone Duo 展开横屏，均衡档，硬件光追与 MetalFX 开启。原图为 2853 × 2007 的游戏画面，取自界面叠加前。点击原图可放大。</p>
<p>右下角可在 172 和 169 间切换。下载链接始终指向标注的版本。每张图对应一次固定机位拍摄。下表来自两轮独立长测，统计该航段的实际上屏间隔。14、28、42、56 为 200 至 400 m/s 全段，冲击云最明显的部分仅占其中一小段。</p>
<p><a href="README.md">报告</a><a href="summary.csv">分组计时</a><a href="legs.csv">分段计时</a><a href="shots.csv">机位和校验值</a><a href="checks/phone.csv">像素核对</a></p>
</header></main>
<nav aria-label="筛选原图"><select id="period" aria-label="时段"><option value="">全部时段</option><option>白天</option><option>黄昏</option><option>落日</option><option>夜间</option></select>
<select id="stage" aria-label="航段"><option value="">全部航段</option>"""+options+"""</select>
<button id="focus">只看跨音速</button><button id="all">重置</button><span id="count" aria-live="polite">56 / 56</span></nav>
<main><section>"""+''.join(items)+"""</section></main>
<script>
const get=id=>document.getElementById(id)
const period=get('period'), stage=get('stage'), cards=[...document.querySelectorAll('article')]
function filter(){
 let n=0
 for(const card of cards){
  card.hidden=!!((period.value && card.dataset.period!==period.value)||(stage.value && card.dataset.index!==stage.value))
  if(!card.hidden)n++
 }
 get('count').textContent=n+' / '+cards.length
 window.scrollTo(0,0)
}
for(const btn of document.querySelectorAll('.switch')){
 btn.onclick=()=>{
   const pressed=btn.getAttribute('aria-pressed')==='true'
   const path=(pressed?'':'../duo166/proof169/')+btn.dataset.path
   const container=btn.parentElement
   btn.disabled=true
   const next=new Image()
   next.onload=()=>{
     container.querySelector('img').src=path
     const anchor=container.querySelector('a')
     anchor.href=path
     anchor.setAttribute('aria-label','查看 '+(pressed?'172':'169')+' 的 '+btn.dataset.path)
     btn.setAttribute('aria-pressed',String(!pressed))
     btn.innerText=pressed?'对照 169':'当前 169 · 返回 172'
     btn.disabled=false
   }
   next.onerror=()=>{btn.disabled=false;btn.innerText='原图不可用'}
   next.src=path
 }
}
period.onchange=stage.onchange=filter
get('focus').onclick=()=>{period.value='';stage.value='14';filter()}
get('all').onclick=()=>{period.value='';stage.value='';filter()}
</script></html>"""
    (root/'index.html').write_text(content)

if __name__=='__main__':build()
