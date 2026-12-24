from pathlib import Path
import os
s=(Path(os.environ['B'])/'index.html').read_text()
s=s.replace('<meta name="color-scheme" content="light">','')
s=s.replace('</style>',""" 
:root{--paper:var(--background);--sheet:var(--card);--ink:var(--foreground);--dim:color-mix(in srgb,var(--foreground) 76%,transparent);--sub:var(--secondary);--line:var(--border);--brand:color-mix(in srgb,var(--chart-2) 68%,var(--foreground));--good:color-mix(in srgb,var(--success) 70%,var(--foreground));--bad:color-mix(in srgb,var(--destructive) 78%,var(--foreground));--a:var(--chart-1);--b:var(--success);--red:var(--destructive);--mono:var(--font-mono)}
body{background:transparent;color:var(--foreground);font:14px/1.62 var(--font-sans);font-variant-numeric:tabular-nums}
.wrap{width:100%;max-width:100%;margin:0}
header{position:relative;background:transparent;border:0}
.bar{display:flex;flex-wrap:nowrap;gap:8px;min-height:38px;padding:0 0 6px;margin:0;border-bottom:1px solid var(--line)}
.brand{display:none}
nav{display:flex;flex:1;justify-content:space-between;gap:0;margin:0}
nav a{padding:7px 0;font-size:14px}
#search{width:33px;height:33px}
#app{padding:12px 0 0;min-height:0;max-height:700px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--border) transparent}
#app:focus{outline:none}
.hd{padding:0 0 14px}.lead{font-size:14px}.hd h1{font-size:24px;margin:0 0 4px}
.eyebrow:before,.hd .eyebrow{display:none}
h2{font-size:20px}h3{font-size:17px}footer{display:none}
.panel,.note,.records figure{padding:16px;border-radius:var(--radius);background:var(--card);color:var(--foreground)}
.panel p,section p,.bodycopy,.step,.note.warn,.pill,.tag,tbody tr:hover{color:var(--foreground)}
.step,.tag,tbody tr:hover{background:var(--secondary);border-radius:var(--radius)}
.note.warn,.pill{background:var(--warning-surface);color:var(--foreground)}
.note{background:var(--secondary)}
.gap{margin-top:14px}.section{margin-top:24px}
.step:last-child,.tabs [aria-pressed=true],.tabs .sel,.tabs a.sel,.jump{background:var(--primary);color:var(--primary-foreground)}
.step:last-child .good,.step:last-child .small{color:inherit}
.panel p,.role p{font-size:14px}
.strip{display:grid;padding:13px 0;grid-template-columns:repeat(3,minmax(0,1fr))}
.strip>a,.strip>a:first-child{padding:0 10px;display:block;border-top:0}.strip>a:first-child{padding-left:0}
.strip .big{font-size:25px;margin:4px 0}.strip small{font-size:12px}
.tabs button,.tabs a,.btn,.tools select,select,input[type=search]{padding:6px 9px;min-height:35px}
.tabs{gap:5px}.step{padding:13px 5px}.tablebox{width:100%}
.film{grid-template-columns:repeat(5,minmax(0,1fr));gap:7px}.film figcaption{font-size:12px}
.film .number{display:block}
.jump{font-size:13px}
.cover{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;align-items:center}
.cover button{width:100%}.cover img{width:100%;height:158px;object-fit:cover;border-radius:var(--radius)}
.cover h2{font-size:21px;line-height:1.35;margin:0 0 6px}
.cover p{font-size:13px;margin:0 0 10px;color:var(--dim)}
.cover a{font-weight:650}
dialog{background:var(--card);color:var(--foreground);max-height:90%}
canvas.chart{background:var(--card)}
@media(max-width:560px){.strip{display:block;padding:0}.strip>a,.strip>a:first-child{border-left:0;display:grid;padding:10px 0;grid-template-columns:1fr auto;align-items:center;gap:0}.strip>a{border-top:1px solid var(--line)}.strip .big{font-size:20px;margin:0 0 5px}.cover{display:block}.cover img{height:144px}.cover p{margin-bottom:2px}.cover h2{font-size:18px;margin-top:3px}.cover{padding:0 0 5px}.strip small{grid-column:1/-1}.film{grid-template-columns:repeat(2,minmax(0,1fr))}.row,.tools,.tabs{gap:6px}}
</style>""")
a=s.index('<div class="hero">')
b=s.index('<div class="strip">',a)
s=s[:a]+"""<div class="cover"><button data-photo="1" aria-label="图 01 黄昏海城全景"><img src="${photo(1).src}" alt="图 01 黄昏海城全景"></button><div><h2>老城持续飞行更快，进场仍有慢帧</h2><p>iPhone Duo　·　图 01 黄昏<br>保留原版硬件光追 A，太阳查表已搁置。</p><a href="#flight">比较实飞数据 →</a></div></div>
"""+s[b:]
s=s.replace("let [p,id,z]=location.hash.slice(1).split('/');","let [p,id,z]=(window.currentLocation||'home').split('/');")
s=s.replace("window.scrollTo(0,0);init()", "app.scrollTop=0;init()")
s=s.replace("location.hash='team/'+e.target.value","go('team/'+e.target.value)").replace("location.hash='flight/log/'+e.target.value","go('flight/log/'+e.target.value)").replace("location.hash='sources/archive'", "go('sources/archive')")
s=s.replace("document.addEventListener('click',e=>{","""function go(key){window.currentLocation=key;render()}
document.addEventListener('click',e=>{
 const jumpTo=e.target.closest('a[href^="#"]');if(jumpTo){e.preventDefault();go(jumpTo.getAttribute('href').substring(1));return}""")
s=s.replace("ctx.scale(2,2);","ctx.scale(2,2);").replace("ctx.fillStyle='#506870'", "ctx.fillStyle=getComputedStyle(document.body).color").replace("ctx.fillStyle='#526772'","ctx.fillStyle=getComputedStyle(document.body).color")
s=s.replace("ctx.strokeStyle='#206888'","ctx.strokeStyle=getComputedStyle(document.body).color").replace("ctx.strokeStyle='#08695f'","ctx.strokeStyle=getComputedStyle(document.body).color").replace("ctx.fillStyle='#08695f'","ctx.fillStyle=getComputedStyle(document.body).color")
s=s.replace('<main id="app"','<main aria-label="飞行复盘正文" id="app"')
Path('inline.html').write_text(s)

