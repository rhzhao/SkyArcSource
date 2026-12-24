from pathlib import Path
from PIL import Image
from io import BytesIO
import json,base64,re,html
root=Path('reports/world138')
data=json.loads((root/'atlas/atlas_data.json').read_text())['eras']
stories=(root/'atlas/history.md').read_text().split('## 四、')[0].split('\n### ')[1:]
names=['河岸双社','七港结盟','西原开垦','港铁联运','环岛成网']
abstracts=[
'两岸第一次合力，是为了治水。北岸种稻粟，南岸打鱼造舟，每年春分隔河交换谷物和干鱼。约第 210 年的洪水冲走了低处的房屋。两岸合筑石堤，架起第一座木桥，渡口的季市由此长成溯城。',
'船比山路更早把人连起来。第 340 年，内海七港结盟，在北门峡收船税。南边的商队用滚木拖船越过地峡，东边的驮队沿山谷把茶、陶器和丝送到港口。西山翠池边出现了铜矿营地。',
'第 650 年，河谷田地已经养不活城市。饥荒迫使人们绕过雪山，向西南的丰原、七泽迁去。稻米由西南运出，东岸运来丝茶，山中运下铜铁。第 840 年，湖心的中洲成为免税交易港。'.replace('湖心','内海中央'),
'东部峡谷的水力带动工坊。西部粮商与东部港口为过境税争执了二十年，最终在中洲商定用港税修铁路。运粮线沿西岸走，矿运线穿东谷，南颈的拖船道被铁路取代。',
'北门大桥把环岛道路接成一圈，南颈的旧转运线开成船闸运河。赤潮和山地灾害之后，矿区逐渐退回水源保护地。最早的两岸石堤和桥址留在了城市中心，连成一座河流遗址公园。']
def story(s):
 out=[]
 for l in s.splitlines()[1:]:
  l=l.strip()
  if not l or l.startswith(('>','---')):continue
  tag='h4' if l.startswith('####') else 'p'
  text=re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',html.escape(l.lstrip('#- ')).replace(chr(96),''))
  out.append(f'<{tag}>{text}</{tag}>')
 return ''.join(out)
for small in (True,False):
 buttons=[];pics=[];slides=[]
 for i,e in enumerate(data):
  num=e['id']
  path=root/'atlas'/f'{num}.png'
  im=Image.open(path).convert('RGB')
  buf=BytesIO()
  if small:im.thumbnail((1250,1100),Image.Resampling.LANCZOS)
  im.save(buf,'WEBP',quality=79 if small else 91)
  src=base64.b64encode(buf.getvalue()).decode()
  buttons.append(f'<button class="era" aria-pressed="{str(i==0).lower()}"><b>{num}</b>{names[i]}</button>')
  pics.append(f'<img draggable="false" alt="{num} {e["title"]}全境规划图" src="data:image/webp;base64,{src}"'+(' hidden' if i else '')+'>')
  detail='' if small else '<details><summary>读这一纪的完整故事</summary>'+story(stories[i])+'</details>'
  slides.append(('<section hidden>' if i else '<section>')+f'<h3>{num}　{e["years"]}　·　{e["title"].split(" · ")[-1]}</h3><p>{abstracts[i]}</p>{detail}</section>')
 page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>苍环洲 · 1500 年</title><style>
 *{box-sizing:border-box}body{margin:0;color:var(--foreground,inherit);font:15px/1.65 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif}main{max-width:1050px;margin:auto}nav{display:flex;gap:5px;margin:0 0 10px}button{font:inherit;color:inherit;cursor:pointer;border:1px solid var(--border,#899a9b75);border-radius:8px;background:transparent;min-height:38px}button:focus-visible,summary:focus-visible{outline:3px solid #41b4bd}.era{font-size:14px;flex:1;padding:6px 0;white-space:nowrap}.era b{font:600 12px ui-monospace,monospace;display:inline-block;margin-right:6px;opacity:.73}button[aria-pressed=true]{background:#155a61;border-color:#155a61;color:white}h3{margin:8px 0 3px;font-size:16px}p{margin:0 0 10px}figure{margin:0;aspect-ratio:3849/3173;overflow:hidden;position:relative;border-radius:9px;background:#101b2e;cursor:zoom-in;touch-action:pan-y}img{display:block;width:100%;transform-origin:0 0;user-select:none;-webkit-user-drag:none} [hidden]{display:none!important}.tools{display:flex;align-items:center;gap:5px;margin:8px 0;flex-wrap:wrap}.tools small{margin-right:auto;opacity:.76}.tools button{min-width:39px;padding:3px 10px;font-size:14px}summary{cursor:pointer;font-weight:600;padding:10px 0}h4{margin-bottom:4px}footer{font-size:12px;opacity:.75;border-top:1px solid var(--border,#899a9b75);padding-top:8px} @media(max-width:580px){.era b{display:block;margin:0 auto 4px}.era{font-size:12px}.tools small{font-size:11px}.tools button{padding:3px 5px;min-width:32px}h3{font-size:14px}}
 </style><main><nav aria-label="选择年代">BUTTONS</nav><figure>PICS</figure>
 <div class="tools"><small>点图放大，拖动查看。切换年代保留位置。</small><button id="minus" aria-label="缩小">−</button><button id="plus" aria-label="放大">＋</button><button id="home">全图</button></div>
 <article aria-live="polite">SLIDES</article><footer>苍环洲 · Neon 独立推演　/　底图取自游戏。年代、地名、物产和工程均为虚构设想。</footer></main>
 <script>
 const items=s=>Array.from(document.querySelectorAll(s)), tabs=items('.era'), maps=items('img'), notes=items('section'), frame=document.querySelector('figure');
 let z=1,x=0,y=0,i=0,start;
 function draw(){
 x=Math.max(1-z,Math.min(0,x));y=Math.max(1-z,Math.min(0,y));
 maps[i].style.transform='translate('+x*100+'%,'+y*100+'%) scale('+z+')';
 frame.style.cursor=z===1?'zoom-in':'grab';frame.style.touchAction=z===1?'pan-y':'none'}
 tabs.forEach((t,k)=>t.onclick=()=>{i=k;tabs.forEach((b,j)=>{b.setAttribute('aria-pressed',j===k);maps[j].hidden=notes[j].hidden=j!==k});draw()});
 function zoom(to,u=.5,v=.5){to=Math.min(8,Math.max(1,to));x=u-(u-x)*to/z;y=v-(v-y)*to/z;z=to;draw()}
 document.getElementById('home').onclick=()=>zoom(1);document.getElementById('plus').onclick=()=>zoom(z*1.6);document.getElementById('minus').onclick=()=>zoom(z/1.6);
 frame.onpointerdown=e=>{if(!e.isPrimary)return;frame.setPointerCapture(e.pointerId);start=[e.clientX,e.clientY,x,y]};
 frame.onpointermove=e=>{if(start&&e.isPrimary&&z>1){x=start[2]+(e.clientX-start[0])/frame.clientWidth;y=start[3]+(e.clientY-start[1])/frame.clientHeight;draw()}};
 frame.onpointerup=e=>{if(!start||!e.isPrimary)return;const r=frame.getBoundingClientRect();if(Math.hypot(e.clientX-start[0],e.clientY-start[1])<5)zoom(z>=6?1:z*2.5,(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height);start=null};frame.onpointercancel=()=>start=null;
 </script></html>""".replace("BUTTONS",''.join(buttons)).replace('PICS',''.join(pics)).replace('SLIDES',''.join(slides))
 if not small:page=page.replace('<main>', '<main><h2>苍环洲 · 一千五百年</h2>')
 (Path('.local/r138/inline.html') if small else root/'index.html').write_text(page)
 print(len(page))
