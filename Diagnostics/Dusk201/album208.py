import base64, hashlib, json, pathlib,os,sys
from pathlib import Path
from PIL import Image
D=Path(os.environ['D']);R=Path('/Volumes/SkyArcStorage/Deliveries/0.10.24')
def encode(p):
    with Image.open(p) as im: im.verify()
    return 'data:image/png;base64,'+base64.b64encode(p.read_bytes()).decode('ascii')
def save(out,heading,subtitle,groups,names,labels,default=0):
    models=[]
    for i,(n,g) in enumerate(zip(names,groups),1):
        assert len(g)==2 and all(str(i).zfill(2) in p.name for p in g)
        models.append(dict(label=n,urls=[encode(p) for p in g]))
    html="""<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SkyArc · TITLE</title><style>
*{box-sizing:border-box}body{margin:0;background:#0d141d;color:#edf2f3;font:16px/1.55 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif}
main{max-width:1200px;margin:auto;padding:clamp(12px,3vw,30px)}h1{font-size:clamp(22px,4vw,32px);margin:4px 0}p{margin:6px 0 14px;color:#b2c1ce}small{font:600 12px ui-monospace,monospace;letter-spacing:1px;color:#56d7bb}
nav,footer{display:flex;flex-wrap:wrap;align-items:center;gap:6px}button{font:inherit;font-size:14px;color:inherit;border:1px solid #344657;padding:7px 11px;background:#182637;border-radius:7px;cursor:pointer}
button[aria-pressed=true]{color:#0a2020;border-color:#7ae4c5;background:#7ae4c5}
figure{margin:14px 0;position:relative;overflow:hidden;background:#141a23;border-radius:10px;isolation:isolate;touch-action:pan-y;cursor:ew-resize}
figure img{width:100%;height:auto;display:block;user-select:none;pointer-events:none}#a{position:absolute;inset:0;clip-path:inset(0 calc(100% - var(--split)) 0 0)}
#rule{position:absolute;top:0;bottom:0;left:var(--split);width:2px;background:rgba(255,255,255,.94);box-shadow:0 0 3px #123}
#rule:after{content:"◀ ▶";font-size:11px;position:absolute;left:-23px;top:48%;padding:9px 0;text-align:center;width:48px;background:#0d141dd9;color:white;border:1px solid white;border-radius:20px}
b{position:absolute;top:8px;left:8px;padding:3px 8px;background:#09121dda;border-radius:5px;font-size:13px}b.right{left:auto;right:8px}input{flex:1;min-width:80px;accent-color:#7ae4c5}a{color:#82ddce}footer{justify-content:space-between}
@media(max-width:560px){button{font-size:12px;padding:7px}p,footer{font-size:13px}}
</style></head><body><main><small>SKYARC &nbsp; / &nbsp; 0.10.24 &nbsp; · &nbsp; 208</small>
<h1>TITLE</h1><p>SUB</p><nav id="tabs"></nav>
<figure id="stage" style="--split:50%"><img id="b" alt="新版"><img id="a" alt="基线"><i id="rule"></i><b id="before">BEFORE</b><b id="after" class="right">AFTER</b></figure>
<footer><button id="old">只看左图</button><input type="range" aria-label="对照分界线" id="slider" min="0" max="100" value="50"><button id="both">对照</button><button id="next">只看右图</button></footer>
<p id="note" aria-live="polite"></p><footer><a id="saveA" download>保存左图原件</a><a id="saveB" download>保存右图原件</a></footer></main>
<script>
const items=ITEMS,by=id=>document.getElementById(id),stage=by('stage'),tabs=by('tabs'),slider=by('slider');
let i=0;
function split(n){n=Math.round(Math.max(0,Math.min(100,n))); slider.value=n;stage.style.setProperty('--split',n+'%');by('before').hidden=n<22;by('after').hidden=n>78;by('rule').hidden=n===0||n===100}
function show(j){i=(j+items.length)%items.length; const row=items[i];Array.from(tabs.children).forEach((el,k)=>el.setAttribute('aria-pressed',k===i));
for (const [k,key] of ['a','b'].entries()){by(key).src=row.urls[k];const a=by('save'+key.toUpperCase());a.href=row.urls[k];a.download=row.label.split(' ')[0]+'-'+(k?'AFTER':'BEFORE')+'.png'}
by('note').textContent=row.label+'　拖动分界线，或用方向键切换画面。原始 PNG 已嵌入本页。'}
items.forEach((r,k)=>{const e=document.createElement('button');e.textContent=r.label;e.onclick=()=>show(k);tabs.appendChild(e)});
by('old').onclick=()=>split(100);by('next').onclick=()=>split(0);by('both').onclick=()=>split(50);slider.oninput=()=>split(+slider.value);
function point(e){const r=stage.getBoundingClientRect();split(100*(e.clientX-r.left)/r.width)}
stage.onpointerdown=e=>{stage.setPointerCapture(e.pointerId);point(e)};stage.onpointermove=e=>{if(stage.hasPointerCapture(e.pointerId))point(e)};
document.onkeydown=e=>{if(e.target===slider)return;if(e.key==='ArrowRight')show(i+1);if(e.key==='ArrowLeft')show(i-1)};show(DEFAULT);
</script></body></html>"""
    for a,b in [('TITLE',heading),('SUB',subtitle),('BEFORE',labels[0]),('AFTER',labels[1]),('DEFAULT',str(default)),('ITEMS',json.dumps(models,ensure_ascii=False,separators=(',',':')))]:html=html.replace(a,b)
    p=R/out;p.write_text(html)
    assert p.read_text().count('data:image/png;base64,')==2*len(groups)
    import subprocess
    js=html.split('<script>')[1].split('</script>')[0]
    subprocess.run(['node','--check'],input=js.encode(),check=True)
    print(out,p.stat().st_size)
if sys.argv[1]=='airport':
    save('Comparison.html','着陆时的飞机投影','同一机位与飞机姿态，Mac 离屏渲染，手机光追预算。先看 L02 右下侧标线和长影，再看 L01 前轮和机腹。',
    [[D/f'L{b}'/f'L{i:02}.png' for b in [200,208]] for i in range(1,9)], ['L01 黄昏跑道','L02 黄昏俯视','L03 白天','L04 滑行道','L05 草地','L06 夜间','L07 暮光','L08 离地 5 米'], ['Build 200','Build 208'],1)
elif sys.argv[1]=='tires':
    save('Touchdown.html','前轮与跑道接触','iPhone Duo 实测，黄昏均衡档。左侧为首次集成，右侧已按实际前轮挂点修正。T08 为前轮受压较大时，T14 已滑停。',
    [[D/f'phone{b}'/'runway'/f'T{i:02}.png' for b in [204,207]] for i in range(1,15)], [f'T{i:02}' for i in range(1,15)],['Build 204','Build 207'],7)
