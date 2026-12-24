"""Publish the two numbered series from atlas_review without touching image pixels."""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import shutil
import struct

ROOT = Path(__file__).resolve().parents[3]
ZONES = ((5,'东岸 · 办公与住宅'), (10,'湖滨 · 酒店及游艇码头'), (13,'湖西 · 体育公园'),
         (15,'南湖 · 游乐园'), (16,'岛上高尔夫'), (18,'南半岛 · 练习球场'), (21,'购物中心'),
         (26,'南岸 · 剧院与街坊'), (31,'老城 · 沿街与河口'), (33,'七孔石桥'),
         (36,'旧厂改造与办公街坊'), (38,'西港与货场'), (40,'北环铁路'),
         (41,'西渡大桥'), (42,'南岸跨河桥'), (43,'南岸总览'), (44,'东岸总览'),
         (45,'南岸临河街坊'), (46,'老城广场'), (47,'南半岛球场'), (48,'隧道口'),
         (50,'穹顶神殿'), (52,'城堡与城门'), (55,'西港站与库棚'), (58,'球场与体育馆'),
         (59,'高尔夫会所'), (60,'酒店 · 城侧入口'), (62,'剧院 · 广场与后场'), (64,'商场 · 后勤与入口'),
         (65,'球场住宅'), (66,'老厂房'), (67,'铁路 · 地面与高架交接'), (69,'石桥 · 桥头'),
         (73,'老城 · 连续街墙'), (74,'酒店 · 城侧立面'), (75,'神殿 · 斜视'), (76,'球道 · 低空'),
         (78,'酒店 · 临湖立面'), (79,'球场 · 回程步道'), (80,'网球场 · 侧面'),
         (82,'老城 · 窗洞斜视'), (84,'酒店 · 落客雨棚'), (86,'老城 · 店面与阁楼'),
         (88,'酒店 · 主入口与转角'))
MODES = {'prev7':'原图层', 'city':'重建日景', 'claycity':'灰模', 'sun':'落日', 'nit':'夜景',
         'stage127':'127 旧档', 'study':'150 新作'}
SERIES = [('street',88,list(MODES)[:5]), ('sample',48,list(MODES)[5:])]


def publish(root, out):
    (out/'images').mkdir(parents=True, exist_ok=True)
    manifest = []
    series = []
    pairs = list(csv.reader((root/'reference/pairs.csv').read_text(encoding='utf-8-sig').splitlines()))[1:]
    assert len(pairs)==12
    for key,count,modes in SERIES:
        views = (root/modes[0]/'views.txt').read_text().splitlines()
        target = (Path(__file__).with_name('review150.txt') if key=='street' else root/'reference/views.txt')
        assert views==target.read_text().splitlines() and len(views)==count
        for mode in modes:
            assert views==(root/mode/'views.txt').read_text().splitlines()
            (out/'images'/mode).mkdir(exist_ok=True)
        items = []
        for i,line in enumerate(views,1):
            name,*xyz = line.split()
            assert name==f'{i:02}' and len(xyz)==5
            if key=='street':
                title=next(t for n,t in ZONES if i<=n)
            else:
                pair = pairs[(i-1)//4]
                assert pair[0]==f'{(i-1)//4*4+1:02}–{(i-1)//4*4+4:02}'
                title=f'{pair[1]}  /  {pair[2]}'
            items.append([name,title,xyz])
            for mode in modes:
                src = root/mode/(name+'.png')
                rel = Path('images')/mode/src.name
                data = src.read_bytes()
                assert data[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',data[16:24])==(1024,640)
                shutil.copyfile(src,out/rel)
                assert data==(out/rel).read_bytes()
                manifest.append([key,name,title,MODES[mode],*xyz,str(rel),hashlib.sha256(data).hexdigest()])
        series.append(dict(key=key,modes=modes,items=items))
    with (out/'manifest.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.writer(f)
        w.writerow('系列 编号 对象 图层 X Y Z 方位 仰角 路径 SHA256'.split())
        w.writerows(manifest)
    for f in ('pairs.csv','README.md'):
        shutil.copyfile(root/'reference'/f,out/('127-'+f))
    assert len(manifest)==len({r[-2] for r in manifest})==536
    (out/'index.html').write_text(PAGE.replace('@@DATA@@',json.dumps([series,MODES],ensure_ascii=False)))
    print(out/'index.html',len(manifest))


PAGE = """<!doctype html>
<html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<title>SkyArc 150 · 街区重建图录</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:24px clamp(14px,4vw,64px);max-width:1350px;background:#121717;color:#e6e8e3;font:14px/1.6 -apple-system,BlinkMacSystemFont,sans-serif}
header,nav,.bar,.tools,footer,.inline{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header,.bar,footer{justify-content:space-between}header{border-bottom:1px solid #384541;padding-bottom:16px}
.brand{font:600 15px ui-monospace,monospace;letter-spacing:.17em;color:#acebce}
h1{font-size:clamp(19px,2vw,26px);font-weight:560;margin:0;letter-spacing:.025em}h1 b{font:italic 28px Georgia;color:#a1c5b5;margin-right:14px}
button,select{appearance:none;background:#232d2b;border:1px solid #384843;color:#c6d3cc;border-radius:7px;font:inherit;padding:7px 12px;cursor:pointer}
button:hover,select:hover{border-color:#acc1b9}button[aria-pressed=true]{background:#a9ebca;color:#142823;border-color:#a9ebca}
select{max-width:min(365px,73vw);text-overflow:ellipsis} .bar{padding:16px 0} .tools{padding:12px 0}
figure{position:relative;aspect-ratio:8/5;background:#0b1111;margin:0;overflow:hidden;isolation:isolate;border-radius:6px;--split:50%}
figure img{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#left{clip-path:inset(0 calc(100% - var(--split)) 0 0)}
.tag{position:absolute;bottom:14px;background:#0a1316c9;color:white;border-radius:5px;padding:4px 9px;font-size:12px}
#l{left:14px}#r{right:14px}#rule{position:absolute;width:2px;left:var(--split);top:0;bottom:0;background:#f4fffd;box-shadow:0 0 9px #0007}
#rule:after{content:'‹  ›';white-space:pre;position:absolute;top:50%;background:#f4fffd;border-radius:30px;color:#182b27;font:bold 20px/36px sans-serif;text-align:center;width:36px;transform:translate(-50%,-50%)}
#slider{cursor:ew-resize;position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;touch-action:pan-y}
figure:focus-within{outline:2px solid #acebce} .single #rule,.single #left,.single #l,.single #slider{display:none}
footer,p,#coord{color:#9dafac;font-size:13px}#coord{margin-left:auto;font:12px ui-monospace,monospace}
a{color:#acebce;text-underline-offset:4px}footer{border-top:1px solid #384541;padding-top:14px}p{max-width:92ch;margin:2px 0 16px}
@media(max-width:780px){body{padding-top:14px}#coord{width:100%}.tools{gap:5px}button,select{padding:6px 9px}select{max-width:61vw}h1{width:100%}}
</style>
<header><div class=brand>SKYARC　/　150</div><nav><button id=street>街区 · 88 机位</button><button id=sample>单体 · 48 机位</button></nav></header>
<div class=bar><h1><b id=num></b><span id=title></span></h1>
<div class=inline><button id=prev aria-label=上一机位>←</button><select id=list aria-label=选择机位></select><button id=next aria-label=下一机位>→</button></div></div>
<figure id=frame><img id=right alt=右侧原图><img id=left alt=左侧原图><div class=tag id=l></div><div class=tag id=r></div><div id=rule></div><input aria-label=对比位置 id=slider type=range min=0 max=100 value=50></figure>
<div class=tools><nav id=actions></nav><span id=coord></span></div><p id=caption></p>
<footer><div class=inline><a id=before target=_blank></a>　<a id=after target=_blank></a></div>
<div><a href=manifest.csv>机位与原图清单</a>　<a href=127-pairs.csv>单体配对表</a>　<a href=127-README.md>提取说明</a></div></footer>
<script>
const [sets,names]=@@DATA@@, $=id=>document.getElementById(id);
let s=0, indices=[0,0], mode=0;
function show(){
 const series=sets[s], [id,caption,xyz]=series.items[indices[s]],[a,b]=series.modes;
 const path=key=>'images/'+key+'/'+id+'.png';
 $('num').textContent=id; $('title').textContent=caption; $('list').selectedIndex=indices[s];
 $('coord').textContent='XYZ  '+xyz.slice(0,3).join(' / ')+' m   ·   '+xyz[3]+'° / '+xyz[4]+'°   ·   FOV 60°';
 $('frame').classList.toggle('single',mode!==0);
 const right=mode?series.modes[mode-1]:b;
 $('left').src=path(a); $('right').src=path(right);
 $('l').textContent=id+' · '+names[a]; $('r').textContent=id+' · '+names[right];
 for(const [anchor,key] of [['before',a],['after',right===a?b:right]]){
   $(anchor).href=path(key); $(anchor).textContent=id+' '+names[key]+' 原图 ↗';
 }
 Array.from($('actions').children).forEach((btn,i)=>btn.setAttribute('aria-pressed',mode===i));
 $('caption').textContent=s?'单体按近似用途或尺度配对。旧档仅保留原壳和可提取的立面，未还原运行时补件。新旧建筑仅平移，同机位拍摄，尺寸和朝向不变。孤立后的共墙可能没有开窗。':'拖动分界线比较原有 148 图层和重建后的 150 图层，两侧使用同一渲染器。灰模仅对替换区去色。方向键切换机位，点击原图可按像素查看细节。';
}
function selectSet(index){
 s=index; mode=0; $('actions').replaceChildren(); $('list').replaceChildren();
 sets.forEach((a,i)=>$(a.key).setAttribute('aria-pressed',s===i));
 for(const [id,t] of sets[s].items) $('list').add(new Option(id+'　'+t));
 ['左右对照',...sets[s].modes.map(k=>names[k])].forEach((label,i)=>{
   let btn=document.createElement('button');btn.textContent=label;
   btn.onclick=()=>{mode=i; show()};$('actions').append(btn);
 });show();
}
function go(d){let n=sets[s].items.length;indices[s]=(indices[s]+n+d)%n;show()}
$('slider').oninput=e=>$('frame').style.setProperty('--split',e.target.value+'%');
$('list').onchange=e=>{indices[s]=e.target.selectedIndex; show()};
$('prev').onclick=()=>go(-1);$('next').onclick=()=>go(1);
$('street').onclick=()=>selectSet(0);$('sample').onclick=()=>selectSet(1);
document.onkeydown=e=>{if(['INPUT','SELECT'].includes(e.target.tagName))return;
 if(e.key==='ArrowRight')go(1); if(e.key==='ArrowLeft')go(-1)};
selectSet(0);
</script></html>"""

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    publish(args.root,args.output)
