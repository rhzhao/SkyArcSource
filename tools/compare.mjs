// Build an offline, measured-only comparison. No server or chart library.
import {readFileSync,writeFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('../docs/',import.meta.url)))
const dir='v0.3.2/'
const read=name=>JSON.parse(readFileSync(dir+name+'.json','utf8'))
const data=[read('before'),read('calibration')]
const views=[
  ['海岛机场','43-airport-before','44-airport-after','顺着滑行线看分段机库门、采光带、工作间和塔台。'],
  ['港湾新城','45-city-before','46-city-after','查看前景楼顶的绿化、通风设备和街口的斑马线。'],
  ['云杉溪谷','47-hills-before','48-hills-after','看岩层如何沿山坡露出，在缓坡逐渐过渡到低矮灌木。']
]
const panels=views.map(([title,a,b,caption])=>{
  const paths=[a,b].map(id=>dir+'screens/'+id+'.png')
  const names=[a.slice(0,2)+' 更新前',b.slice(0,2)+' 更新后']
  return `<section><h2>${title}</h2><p>${caption}</p>
  <div class="photos">
    <div class="pair">${paths.map((path,i)=>'<img loading="lazy" src="'+path+'" alt="'+title+' '+names[i]+'">').join('')}<i></i>
      <div class="tags">${names.map(n=>'<b>'+n+'</b>').join('')}</div>
      <input class="wipe" aria-label="${title}分界" type="range" min="0" max="100" value="50"></div>
    <div class="links">${paths.map((path,i)=>'<a href="'+path+'">'+names[i]+' 原图 ↗</a>').join('')}</div>
  </div></section>`
}).join('')
function show([before,after]){
  const el=id=>document.getElementById(id),w=790,x0=46,y0=17,h=224
  const x=v=>x0+(v-60)/440*w, degree=d=>(d>0?'+':'')+d.toFixed(1)+'°'
  const label=(x,y,t,align='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+align+'">'+t+'</text>'
  function draw(){
    const stick=Number(el('stick').value),j=+el('point').value
    const direction=stick<4?-1:1
    const at=r=>r.degrees[stick]
    const rows=[before,after].map(d=>d.rows.filter(r=>r.height===+el('height').value))
    const [prev,current]=rows.map(d=>at(d[j]))
    const peak=Math.max(20,Math.ceil(Math.max(...rows.flat().map(r=>Math.abs(at(r))))/20)*20)
    const y=a=>y0+h*(direction===1?1-a/peak:-a/peak)
    el('old').textContent=degree(prev)
    el('new').textContent=degree(current)
    el('difference').textContent=degree(current-prev)
    el('speed').textContent=rows[1][j].tas+' m/s'
    el('eas').textContent='等效空速 '+rows[1][j].eas.toFixed(1)+' m/s'
    let svg=''
    for(let k=0;k<=4;k++){
      const v=direction*k*peak/4
      svg+='<path d="M46 '+y(v)+'h790" stroke="#dce1df"/>'+label(36,y(v)+5,v+'°','end')
    }
    for(const v of [60,120,200,275,360,450,500])svg+=label(x(v),y0+h+26,v)
    const focus=x(rows[0][j].tas)
    svg+='<path d="M'+focus+' 12v234" stroke="#263c4f" stroke-dasharray="3 5"/>'
    for(let i=0;i<2;i++){
      const color=['#a56738','#00776a'][i]
      const coords=rows[i].map(r=>[x(r.tas),y(at(r))])
      svg+='<polyline points="'+coords.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="3.5" stroke-linejoin="round" '+(i?'':'stroke-dasharray="8 6"')+'/>'
      svg+=coords.map(([cx,cy],k)=>'<circle cx="'+cx+'" cy="'+cy+'" r="'+(j===k?6:3.3)+'" fill="'+color+'" stroke="white" stroke-width="1.4"/>').join('')
    }
    el('chart').innerHTML=svg
    el('rows').innerHTML=rows[1].map((r,k)=>'<tr'+(k===j?' class="active"':'')+'><td>'+r.tas+'</td><td>'+degree(at(rows[0][k]))+'</td><td>'+degree(at(r))+'</td><td>'+degree(at(r)-at(rows[0][k]))+'</td></tr>').join('')
    el('chart').onclick=event=>{
      const box=el('chart').getBoundingClientRect()
      const xx=(event.clientX-box.left)*870/box.width
      let nearest=0
      rows[1].forEach((r,k)=>{if(Math.abs(x(r.tas)-xx)<Math.abs(x(rows[1][nearest].tas)-xx))nearest=k})
      el('point').value=nearest;draw()
    }
  }
  for(const id of ['stick','height','point'])el(id).oninput=draw
  for(const range of document.querySelectorAll('.wipe'))range.oninput=()=>range.parentElement.style.setProperty('--split',range.value+'%')
  draw()
}
const options=data[1].sticks.map((f,i)=>'<option value="'+i+'"'+(i===8?' selected':'')+'>'+(f>0?'拉杆 ':f<0?'推杆 ':'回中 ')+Math.abs(f)*100+'%</option>').join('')
writeFileSync('Compare.html',`<!doctype html><html lang="zh-Hans">
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc · 俯仰与地景对照</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#1b3341;background:#f2f4f0;font:16px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1040px;margin:auto;padding:36px 5vw 68px}header,.links,.pick,.measure,.speed,.tags{display:flex;align-items:center;justify-content:space-between;gap:12px}header{font-size:12px;font-weight:700;letter-spacing:2px;border-bottom:1px solid #bbc8c8;padding-bottom:17px}
h1{font-size:clamp(28px,4.5vw,45px);margin:30px 0 0;letter-spacing:-.04em}h2{font-size:26px;margin:38px 0 0}p{margin:6px 0 20px;color:#526573}
.card{background:white;padding:clamp(15px,3vw,32px);border:1px solid #d7deda;border-radius:16px}
label,small,.links,.tags,summary{font-size:14px;font-weight:500}label{flex:1}select{font:inherit;color:inherit;background:#f7f9f6;border:1px solid #cad4d1;border-radius:8px;margin-top:5px;display:block;padding:9px;width:100%}
.measure{margin:23px 0 15px;border-top:1px solid #e1e5e0;padding-top:16px}.measure div{flex:1}.measure span{display:block;font-size:clamp(20px,4vw,36px);font-weight:600;letter-spacing:-.03em}.measure div:first-child{color:#a56738}.measure div:nth-child(2),a,summary{color:#00776a}
svg{display:block;overflow:visible;width:100%;cursor:crosshair}text{font-size:15px;fill:#506374}
.speed{padding-top:8px}.speed b{font-size:17px}input{accent-color:#00776a;margin:10px 0;width:100%}small{color:#5c6b71}summary{cursor:pointer;margin-top:15px}table{width:100%;border-collapse:collapse;text-align:right;font-size:14px;margin-top:10px}td,th{padding:5px;border-bottom:1px solid #eef1f2}.active{background:#dff3eb}
.pair{--split:50%;aspect-ratio:5/3;position:relative;overflow:hidden;border-radius:12px;background:#d6dfdc}
.pair img,.wipe,.tags{position:absolute;inset:0;width:100%;height:100%;margin:0}.pair img+img{clip-path:inset(0 0 0 var(--split))}
.tags{height:fit-content;padding:12px;pointer-events:none}.tags b{background:#0c233bc9;color:white;padding:3px 10px;border-radius:5px;font-size:13px}.pair i{position:absolute;left:var(--split);height:100%;width:2px;background:#fff;box-shadow:0 0 3px #0c233b70}.pair i:after{content:"‹  ›";font:bold 21px/38px system-ui;position:absolute;width:38px;text-align:center;background:white;border-radius:50%;left:-18px;top:46%}.wipe{opacity:0;cursor:ew-resize}.pair:focus-within{outline:3px solid #008372}.links{padding-top:8px}a{text-decoration:none}a:hover{text-decoration:underline}footer{font-size:14px;color:#526573;margin-top:36px}
@media(max-width:560px){main{padding:18px 14px 40px}body{font-size:14px}label,small,summary,.links,table{font-size:12px}text{font-size:22px}.pick,.measure{gap:7px}.tags{padding:6px}.speed{flex-wrap:wrap;gap:3px}header{font-size:10px}.measure div{white-space:nowrap}}
</style>
<main><header><span>SKYARC &nbsp; / &nbsp; SA-07</span><span>WEB &nbsp; 0.3.2</span></header>
<h1>同样拉杆一秒，机头抬高多少？</h1>
<p>选择高度和杆量，再拖动空速或点选曲线。图中每一点都来自游戏回放，连线用于辅助阅读。</p>
<div class="card"><div class="pick">
<label>初始高度<select id="height"><option value="500">500 m</option><option selected value="1940">1,940 m</option><option value="7800">7,800 m</option></select></label>
<label>固定杆量<select id="stick">${options}</select></label></div>
<div class="measure" aria-live="polite"><div>旧版 0.3.1<span id="old"></span></div><div>新版 0.3.2<span id="new"></span></div><div>角度差<span id="difference"></span></div></div>
<svg id="chart" viewBox="0 0 870 280" role="img" aria-label="不同初始真空速下，杆量引起的一秒俯仰角变化"></svg>
<div class="speed"><b>初始真空速 <span id="speed"></span></b><small id="eas"></small></div>
<input id="point" type="range" min="0" max="15" value="9" aria-label="初始真空速档位">
<small>每组从水平姿态开始，保持相同油门，模拟 120 步。角度扣除了同条件下回中一秒的自然变化。键盘有渐进输入，按住 S 一秒和直接满杆的结果会不同。</small>
<details><summary>查看全部 16 档空速的数值</summary><table><thead><tr><th>空速 m/s</th><th>旧版</th><th>新版</th><th>角度差</th></tr></thead><tbody id="rows"></tbody></table></details></div>
<h1>低空看地面</h1><p>拖动分界线对照同一视角。左侧为旧版，右侧为新版。截图使用相同的正午光照和 1440 × 864 分辨率。</p>
${panels}
<footer>SA-07 为虚构机体。曲线反映游戏操纵响应，包含飞行辅助。<a href="v0.3.2/calibration.json">原始回放数据 ↗</a>　<a href="../dist/index.html">打开游戏 ↗</a></footer></main>
<script>(${show.toString()})(${JSON.stringify(data)})</script></html>`)
