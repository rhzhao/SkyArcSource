import {CloudPass} from './cloudPass.js'
import {FramePacing,renderScale} from './pacing.js'
import {flightPanel} from './flightPanel.js'
import {sceneNear} from './precision.js'
import {Optics} from './optics.js'
import {lookouts,compose} from './lookouts.js'
import {Chase} from './chase.js'
import {Atmospherics} from './vapour.js'
import {Controls,connectTouch,preferences} from './controls.js'
import * as T from 'three'
import {Lighting,skies} from './lighting.js'
import {mapView,streetChart} from './map.js'
import {Plane,planeStyles} from './model.js'
import {World,floor} from './world.js'
import {Flight,routes,clamp,gates} from './physics.js'
import {Scenery} from './scenery.js'
import {AircraftShadow,CityShadow} from './shadow.js'
import {Cockpit} from './cockpit.js'
import {el,icon,EngineSound} from './interface.js'

const canvas=el('scene')
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance'})
const scene=new T.Scene(),camera=new T.PerspectiveCamera(43,1,.38,42000)
const light=new Lighting(),world=new World(scene,light),plane=new Plane(scene,light),f=new Flight(floor)
const cloudPass=new CloudPass(scene,world.volume)
const shadow=new AircraftShadow(plane,light)
const airFX=new Atmospherics(scene,light,plane.root),chase=new Chase()
let orbitStart=0
const scenery=new Scenery(scene,light),audio=new EngineSound()
const cityShadow=new CityShadow(scenery,light),optics=new Optics(light)
const observer={p:camera.position,route:-1,ended:'观景'}
let sight=-1,origin=0,oldSky=0
const orbit={angle:0,elevation:0,distance:1}
const coarse=matchMedia('(pointer:coarse)').matches
const touchDevice=coarse||navigator.maxTouchPoints>0
const pacing=new FramePacing()
const meter=document.createElement('div')
meter.id='perfMeter'
document.body.append(meter)
const prefs=preferences(touchDevice),controls=new Controls(prefs),keys=controls.keys,mouse=new Map()
plane.setStyle(prefs.livery)
streetChart(scenery.city.userData.roadSegments)
connectTouch(controls,f)
const systems=flightPanel(f,toast)
const airOffsets=[0,-15,20]
f.setTemperature(airOffsets[prefs.airTemp])
f.assisted=!prefs.raw
const isAgy=()=>!prefs.profile

const touchUI=()=>prefs.show===1||prefs.show===0&&(touchDevice||innerWidth<=760)
function layout(){
  const body=document.body
  body.classList.toggle('virtual',touchUI())
  body.classList.toggle('lefty',!!prefs.hand)
  body.classList.toggle('floating',!prefs.stick)
  el('map').setAttribute('aria-label','区域地图 '+(isAgy()?'Tab':'G'))
}
function stickHint(){
  return (prefs.hand?'左侧摇杆 · 右侧油门':'左侧油门 · 右侧摇杆')+(prefs.reverse?' · 上推抬头':' · 下拉抬头')
}
const vec=new T.Vector3(),focus=new T.Vector3()
let gamepads=navigator.getGamepads?.bind(navigator)
try{gamepads?.()}catch{gamepads=null}
const track=[]
let intro=0,previewAngle=0,previewEl=0
let cockpit,menu=true,dialog='',route=0,cam=0,drag=false,quality=prefs.quality,weather=1,skyTime=0
let last=0,carry=0,uiTime=0,toastID
let didGear=-1,headingID=-1,lastFocus=null
const cloudOptions=['晴朗','疏云','多云']
const clock=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(Math.floor(t%60)).padStart(2,'0')
const text=(id,val)=>{const o=el(id);if(o.textContent!==String(val))o.textContent=val}
function toast(message){
  text('toast',message);el('toast').classList.add('show');clearTimeout(toastID)
  toastID=setTimeout(()=>el('toast').classList.remove('show'),1850)
}
function resize(){
  layout()
  camera.aspect=innerWidth/innerHeight
  const scale=renderScale(quality,touchDevice,devicePixelRatio,innerWidth,innerHeight,pacing.factor)
  world.low=quality===1||quality===0&&(touchDevice||pacing.factor<.9)
  renderer.info.autoReset=!prefs.monitor
  meter.hidden=!prefs.monitor
  light.u.uLow.value=+world.low
  light.u.uGI.value=+(prefs.gi===2||prefs.gi===0&&!world.low)
  document.body.dataset.gi=String(light.u.uGI.value)
  light.u.uTrace.value=+(prefs.trace===2||prefs.trace===0&&!world.low)
  document.body.dataset.trace=String(light.u.uTrace.value)
  if(renderer.getPixelRatio()!==scale||canvas.width!==Math.floor(innerWidth*scale)||canvas.height!==Math.floor(innerHeight*scale))
    renderer.setDrawingBufferSize(innerWidth,innerHeight,scale)
}
function changeSky(i=light.index,w=weather){
  light.set(i);weather=w
  light.u.uClouds.value=[0,.86,1][weather]
  text('lighting',skies[i].name);text('cloudiness',cloudOptions[w])
}
function clearInput(){
  controls.clear()
  mouse.clear();drag=false
}
function resetView(){
  orbit.angle=orbit.elevation=0;orbit.distance=1
}
function markSight(active){
  el('sights').setAttribute('aria-pressed',String(active))
  el('sights').lastElementChild.textContent=active?'返回选景':'地景巡览'
  text('total',' / '+(active?lookouts:routes).length)
}
function lookout(i){
  sight=(i+lookouts.length)%lookouts.length
  const spot=lookouts[sight]
  resetView();markSight(true);changeSky(spot.light)
  text('mode','地景巡览');text('num',String(sight+1).padStart(2,'0'))
  text('title',spot.name);text('elevation',spot.eye[1].toLocaleString('en-US')+' m')
}
function choose(delta){
  if(sight>=0)lookout(sight+delta)
  else select(route+delta)
}
function toggleSights(){
  if(sight>=0){select(origin);changeSky(oldSky)}
  else{origin=route;oldSky=light.index;lookout(0)}
}
function select(i){
  sight=-1;markSight(false)
  route=(i+routes.length)%routes.length
  f.reset(route)
  const r=routes[route]
  resetView();changeSky(r.light)
  text('mode',r.type);text('num',String(route+1).padStart(2,'0'));text('place',r.name)
  text('title',r.name)
  text('elevation',r.at[1].toLocaleString('en-US')+' m')
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches)el('title').animate([{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:290})
}
function close(){
  pacing.restart();meter.textContent=''
  el('scrim').hidden=true;dialog=''
  clearInput();carry=0;last=performance.now()
  if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true})
}
function resetAircraft(){
  f.reset(route)
  if(!isAgy()){
    if(route!==7)f.setGear('auto')
    if(f.ground)f.throttle=.86
  }
  chase.reset(f.q);airFX.reset();cloudPass.reset();world.pass.clear()
  orbitStart=-f.heading
}
function state(hangar){
  systems.show(false)
  if(sight>=0)select(lookouts[sight].route)
  intro=!hangar&&menu&&!matchMedia('(prefers-reduced-motion: reduce)').matches?1:0
  previewAngle=routes[route].angle+orbit.angle;previewEl=orbit.elevation
  menu=hangar;cam=0
  if(menu&&controls.tilt.enabled)controls.tilt.enable(false)
  if(menu)plane.vectors.visible=false
  document.body.dataset.state=menu?'hangar':'flight'
  document.body.classList.remove('cockpit')
  headingID=didGear=-1
  close();resetView();resetAircraft();track.length=0
  document.activeElement?.blur()
  if(!menu){
    updateHud()
    if(route===12){
      // Side view keeps the leading arc, wing and tail in frame together.
      cam=2;intro=0;orbitStart+=.28
      toast(weather?'海上加力试飞 · 拖动环绕观察 · C 切换视角':'晴朗干燥 · 切换至疏云或多云观察凝结')
    }
    else if(route===2)toast(isAgy()?(touchUI()?'油门推至顶部 · '+(prefs.reverse?'上推抬头':'下拉抬头'):'按住 Shift 加油 · Z 加力 · S 抬头'):'保持油门 · 下方向键抬头')
    else if(route===3)toast('依次飞过 8 个光环')
    else if(route===15){
      cam=2;intro=0;orbit.distance=2.02;orbit.elevation=.111;orbitStart+=.26
      toast('贴海逐浪 · 海面上方 20 米内出现水花 · 拖动环绕观察')
    }
    else if(route===14)toast('机场海湾线 · 棕榈岛、斜拉桥与白帆港')
    else if(route===13)toast('海湾大桥 · 飞越双塔和山腰街区')
    else if(route===1)toast('港湾新城 · 沿河弯道和环城公路')
    else if(route===11)toast('镜湾风场 · 沿风机间的开阔水道巡航')
    else if(route===5)toast('加力试飞 · 观察翼身凝结云 · Z 切回常规')
    else if(route===6)toast('向前穿云 · 环绕视角可观察尾涡')
    else if(route===8)toast('沿海湾低飞 · 拖动画面观察水面')
    else if(route===9)toast('翡翠湖 · 环绕视角可俯瞰木屋与岛屿')
    else if(route===10)toast('冰川蓝湖 · 穿越雪山峡谷')
    else if(route===7)toast(touchUI()?'轻拉摇杆 · 接地后收油并刹车':'轻拉抬头 · 接地后收油并按空格刹车')
    else toast(touchUI()?stickHint():isAgy()?'W / S 俯仰 · A / D 滚转 · Q / E 偏航':'方向键操控 · W / S 调油门 · C 切换视角')
  }else el('toast').classList.remove('show')
}
function toggleCam(){
  if(menu||dialog)return
  intro=0;cam=(cam+(isAgy()?2:1))%3;resetView()
  document.body.classList.toggle('cockpit',cam===1)
  if(cam===2)orbitStart=-f.heading
  if(cam===0)chase.reset(f.q)
  if(cam===1){cockpit??=new Cockpit();cockpit.last=-1}
  toast(['跟随视角','座舱视角','环绕视角'][cam])
}
function setGear(mode){
  if(!f.setGear(mode))toast('接地时无法收轮')
  else toast(({up:'正在收轮',down:'正在放轮',auto:'自动起落架'})[mode])
}
function toggleGear(){setGear(f.gearCmd?'up':'down')}
function toggleAssist(){
  f.sas=!f.sas;toast(f.sas?'agy 增稳已开启':'agy 手动操纵')
}
function toggleVectors(){plane.vectors.visible=!plane.vectors.visible;toast(plane.vectors.visible?'显示气动力方向':'隐藏气动力方向')}
function toggleBoost(){
  f.toggleAfterburn()
  updateHud()
  toast(f.throttle>1?'加力 · 120%':'常规满推 · 100%')
}
function padAction(button){
  if(button===10)toggleBoost()
  if(button===0)toggleGear()
  if(button===3)toggleCam()
  if(button===4)toggleAssist()
  if(button===5)toggleVectors()
}
function openDialog(type){
  systems.show(false)
  if(!dialog)lastFocus=document.activeElement
  dialog=type
  clearInput()
  // Freeze the display at the same step as the simulation, even if the
  // last throttled HUD refresh fell just before a whole-second tick.
  if(!menu)updateHud()
  el('scrim').hidden=false
  el('close').hidden=type==='finish'
  el('toast').classList.remove('show')
  el('dialog').scrollTop=0
  const dialogContent=el('content')
  const btn=(id,label,primary=false)=>'<button id="'+id+'" class="'+(primary?'primary':'sub')+'">'+label+'</button>'
  const row=(label,...shortcuts)=>'<div class="helpRow"><b>'+label+'</b><span>'+shortcuts.map(t=>'<kbd>'+t+'</kbd>').join(' ')+'</span></div>'
  const options=(label,key,values,index)=>'<div><label>'+label+'</label><div class="options">'+values.map((v,i)=>'<button class="'+(index===i?'active':'')+'" data-setting="'+key+'" data-value="'+i+'">'+v+'</button>').join('')+'</div></div>'
  el('dialog').classList.toggle('mapView',type==='map')
  if(type==='map'){
    const dx=1160-f.p.x,dz=6200-f.p.z
    const bearing=Math.round(Math.atan2(dx,-dz)*180/Math.PI+360)%360
    text('dTitle','区域地图')
    dialogContent.innerHTML='<canvas id="area" aria-label="区域地图，北向上"></canvas><div class="legend"><b>海岛机场</b><span>'+ (Math.hypot(dx,dz)/1000).toFixed(1)+' km　方位 '+String(bearing).padStart(3,'0')+'°</span></div>'+btn('ok','继续飞行',true)
    mapView(el('area'),f,track)
    el('ok').onclick=close
  }else if(type==='help'){
    text('dTitle','操作指南')
    dialogContent.innerHTML=(touchUI()?'<p>'+stickHint()+'。'+(prefs.stick?'在圆盘内拖动。':'触碰摇杆侧空白处，起点即为中心。')+'松开后摇杆回中，油门保持。暂停后可更换布局。</p>':'')+
      (isAgy()?row('低头 / 抬头','W ↑','S ↓')+row('左倾 / 右倾','A ←','D →')+row('增加 / 减少油门','Shift 或 =','Ctrl 或 −')+
      row('减速板 / 轮刹','X','B 或空格')+row('起落架 / 增稳 / 力向量','G','F','V')+row('装油 / 收轮 / 放轮','U','K','J')+row('视角 / 地图 / 暂停','C','Tab','Esc')+row('跑道 / 巡航 / 低空','1','2','3'):
      row('俯仰 / 滚转','↑ ↓','← →')+row('增加 / 减少油门','W','S')+row('满推 / 怠速 / 制动','=','−','B')+row('收轮 / 放轮 / 自动','U','J','A')+row('视角 / 地图 / 暂停','C','G','Esc'))+
      row('选景页 · 海湾巡览','B')+row('飞行数据 / 自动油门','I','T')+row('飞行时段 / 云量','N','Y')+'<p>点左上角燃油查看实时数据和装油预设。自动油门保持当前校准空速或马赫数，手动调油即接管。重试采用选中的装油量。</p>'+row('海湾大桥 / 滨海航线','4')+row('掠海凝结 / 高空破音','5','6')+row('加力 120% / 常规 100%','Z')+'<p>按住加油键越过 100% 卡点，或把触屏油门推入橙色区。松开保持当前档位。手柄可按下左摇杆切换。</p>'+row('翡翠群岛 / 冰川蓝湖','0','L')+row('镜湾风场 / 选景页巡览','O','P')+row('左舵 / 右舵','Q','E')+row('破音 / 穿云 / 进近 / 掠海','6','7','8','9')+
      '<p>默认支持三轴连续 360°。轻推微调，深拉或深推可加快俯仰。持续满舵可转满一圈。可在高空用环绕视角观察，注意预留高度。</p>'+btn('ok','知道了',true)
    el('ok').onclick=close
  }else if(type==='settings'){
    text('dTitle','飞行设置')
    const pick=(title,name,items)=>options(title,name,items,prefs[name])
    const tabs=['画面','操纵','触屏摇杆']
    const pages=[
      ()=>options('时段','light',skies.map(s=>s.name),light.index)+options('云量','weather',cloudOptions,weather)+
        pick('气温偏差 · ISA','airTemp',['标准','冷 −15 °C','热 +20 °C'])+
        pick('机身涂装','livery',planeStyles)+pick('渲染质量','quality',['自动','流畅','极致'])+pick('全局光照','gi',['自动','关闭','开启'])+pick('局部光追反射','trace',['自动','关闭','开启'])+pick('性能监测','monitor',['关闭','开启'])+'<p>手机建议自动画质，目标 60 FPS。性能监测显示帧率、P95 帧间隔、分辨率、绘制次数和三角形数。</p><p>全局光照模拟地面与建筑的间接反光。光追反射沿光线查找楼群和地形。自动模式在流畅画质下关闭这两项。</p>',
      ()=>pick('操纵预设','profile',['agy · RaptorAero','SkyArc 经典'])+pick('飞行响应','raw',['默认 · 连续旋转','agy · 原始解算'])+'<p>原始解算保留 agy 的原始响应。默认模式在持续大杆量时辅助转圈，高速回中时抑制抖动。</p>'+
        (isAgy()?row('低头 / 抬头','W','S')+row('左倾 / 右倾','A','D')+row('加油 / 减油','Shift','Ctrl')+row('起落架 / 增稳','G','F')+row('减速板 / 轮刹','X','空格')+row('视角 / 地图','C','Tab')+row('加力 / 常规满推','Z'):
        row('俯仰 / 滚转','↑ ↓','← →')+row('加油 / 减油','W','S')+row('视角 / 地图','C','G'))+
        '<p>切换预设会重置摇杆布局与方向，可在「触屏摇杆」中单独调整。</p>',
      ()=>pick('显示触控','show',['自动','常开','关闭'])+pick('飞行摇杆','stick',['浮动','固定'])+pick('摇杆位置','hand',['右手','左手'])+pick('灵敏度','gain',['柔和','标准','灵敏'])+pick('俯仰方向','reverse',['下拉抬头','上推抬头'])+
        (coarse||navigator.maxTouchPoints?options('倾斜操纵','tilt',['关闭','启用'],+controls.tilt.enabled):'')
    ]
    dialogContent.innerHTML='<div class="tabs">'+tabs.map((label,i)=>'<button data-tab="'+i+'">'+label+'</button>').join('')+'</div><div id="panel"></div>'+btn('ok',menu?'完成':'继续飞行',true)
    function tab(i){
      el('panel').innerHTML=pages[i]()
      for(const b of dialogContent.querySelectorAll('[data-tab]'))b.classList.toggle('active',+b.dataset.tab===i)
      for(const b of dialogContent.querySelectorAll('[data-setting]'))b.onclick=async()=>{
        const v=+b.dataset.value,name=b.dataset.setting
        if(name==='tilt'){
          let ok=false
          try{ok=await controls.tilt.enable(!!v)}catch{}
          const label=b.parentElement.previousElementSibling
          label.textContent=ok?(v?'恢复飞行时校准水平姿势':'倾斜操纵'):window.isSecureContext?'无传感器权限，可用摇杆':'倾斜操纵需 HTTPS'
          if(!ok)return
        }else if(name==='light')changeSky(v)
        else if(name==='weather')changeSky(light.index,v)
        else {
          if(name==='profile'&&prefs.profile!==v)Object.assign(prefs,{stick:v,hand:v,gain:1,reverse:0})
          prefs[name]=v
          if(name==='airTemp')f.setTemperature(airOffsets[v])
          if(name==='raw'){f.assisted=!v;f.resetAssist()}
          if(name==='livery')plane.setStyle(v)
          if(name==='quality'){quality=v;pacing.reset()}
          if(name==='quality'||name==='trace'||name==='gi'||name==='monitor')resize()
          else layout()
          try{localStorage.setItem('skyarc.prefs.v2',JSON.stringify(prefs))}catch{}
        }
        if(name==='profile')tab(i)
        else for(const o of b.parentElement.children)o.classList.toggle('active',b===o)
      }
    }
    for(const b of dialogContent.querySelectorAll('[data-tab]'))b.onclick=()=>tab(+b.dataset.tab)
    tab(0);el('ok').onclick=close
  }else{
    const finished=type==='finish'
    text('dTitle',finished?f.ended:'飞行暂停')
    let score=f.touchdown?' · 接地垂速 '+f.touchdown.vs.toFixed(1)+' m/s':''
    if(f.ended==='挑战完成'){
      try{
        const best=Math.min(Number(localStorage.getItem('skyarc.best'))||Infinity,f.time)
        localStorage.setItem('skyarc.best',String(best));score=' · 最佳 '+best.toFixed(2)+' 秒'
      }catch{}
    }
    dialogContent.innerHTML='<p>'+routes[route].name+'　·　'+(route===3?f.gate+' / 8 环　·　'+f.time.toFixed(2)+' 秒'+score:clock(f.time)+score)+'</p>'+
       (finished?'':btn('resume','继续飞行',true)+btn('options','画面与操纵设置')+btn('assist',f.sas?'关闭增稳':'开启增稳'))+btn('retry','重新开始',finished)+btn('pick','返回选景')
    if(!finished){
      el('resume').onclick=close
      el('options').onclick=()=>openDialog('settings')
      el('assist').onclick=()=>{close();toggleAssist()}
    }
    el('retry').onclick=()=>state(false);el('pick').onclick=()=>state(true)
  }
  el('dialog').querySelector('.primary')?.focus({preventScroll:true})
}
function full(){
  const p=document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen?.()
  p?.catch(()=>toast('此浏览器暂不支持全屏'))
}
document.onfullscreenchange=()=>icon(el('full'),document.fullscreenElement?'collapse':'expand',document.fullscreenElement?'退出全屏':'全屏')
el('full').hidden=!document.fullscreenEnabled
el('prev').onclick=()=>choose(-1);el('next').onclick=()=>choose(1);el('sights').onclick=toggleSights
el('sound').onclick=()=>{try{audio.toggle()}catch{toast('当前设备无法开启音频')}}
el('map').onclick=()=>openDialog('map');el('cam').onclick=toggleCam;el('pause').onclick=()=>openDialog('pause')
el('sun').onclick=()=>changeSky((light.index+1)%3);el('sky').onclick=()=>changeSky(light.index,(weather+1)%3)
el('full').onclick=full;el('help').onclick=()=>openDialog('help');el('settings').onclick=()=>openDialog('settings')
el('play').onclick=()=>state(false)
el('close').onclick=close
el('scrim').onclick=e=>{if(e.target===el('scrim')&&dialog!=='finish')close()}
el('boost').onclick=toggleBoost
el('power').oninput=e=>f.setThrottle(Number(e.target.value)/100)
const gears=[...document.querySelectorAll('[data-gear]')]
gears.forEach(b=>b.onclick=()=>setGear(b.dataset.gear))
window.addEventListener('keydown',e=>{
  const k=e.code
  if(e.metaKey||e.altKey)return
  if(e.ctrlKey&&(menu||dialog||!isAgy()))return
  if(e.ctrlKey&&['KeyW','KeyS','KeyA','KeyD','KeyF','KeyG','KeyQ','KeyE','Equal','Minus'].includes(k))e.preventDefault()
  if(dialog){
    if(k==='Tab'&&dialog==='map'&&isAgy()){e.preventDefault();if(!e.repeat)close();return}
    if(k==='Tab'){
      e.preventDefault()
      const a=[...el('dialog').querySelectorAll('button:not([hidden])')]
      a[(a.indexOf(document.activeElement)+(e.shiftKey?-1:1)+a.length)%a.length].focus()
    }
    if(e.repeat)return
    if(k==='KeyG'&&!isAgy()&&dialog==='map'){close();return}
    if(k==='Escape')dialog==='finish'?state(true):close()
    if(k==='Space'&&dialog==='pause'){e.preventDefault();close()}
    return
  }
  if(k.startsWith('Arrow')||k==='Space'||!menu&&isAgy()&&k==='Tab')e.preventDefault()
  if(e.repeat)return
  keys.add(k)
  if(k==='Digit4'){select(13);state(false);return}
  if(k==='Digit5'){select(12);state(false);return}
  if(k==='KeyO'){select(11);state(false);return}
  if(k==='Digit0'||k==='KeyL'){select(k==='Digit0'?9:10);state(false);return}
  if(['Digit6','Digit7','Digit8','Digit9'].includes(k)){select(Number(k.at(-1))-1);state(false);return}
  if(k==='KeyH')openDialog('help')
  if(k==='KeyM')el('sound').click()
  if(k==='KeyF'&&(menu||!isAgy()))full()
  if(k==='KeyT'&&menu||k==='KeyN'&&!menu)el('sun').click()
  if(k==='KeyY')el('sky').click()
  if(menu){
    if(k==='KeyN'){if(sight<0){origin=route;oldSky=light.index}lookout(43)}
    if(k==='KeyB'){if(sight<0){origin=route;oldSky=light.index}lookout(35)}
    if(k==='ArrowLeft'||k==='ArrowRight')choose(k==='ArrowLeft'?-1:1)
    if(k==='KeyP'||k==='Escape'&&sight>=0)toggleSights()
    if(k==='Space'||k==='Enter'&&document.activeElement===document.body)state(false)
  }else{
    if(k==='Escape'||(!isAgy()&&k==='Space')||k==='KeyP')openDialog('pause')
    if(k==='KeyZ')toggleBoost()
    if(k==='KeyC')toggleCam()
    if(k==='KeyI')systems.togglePanel()
    if(k==='KeyT')systems.toggle()
    if(k==='KeyU'&&isAgy())systems.fuel((f.fuelPreset+1)%3)
    if(k==='KeyK'||k==='KeyU'&&!isAgy())setGear('up')
    if(k==='KeyJ')setGear('down')
    if(isAgy()){
      if(k==='Tab'){e.preventDefault();openDialog('map')}
      if(k==='KeyG')toggleGear()
      if(k==='KeyF')toggleAssist()
      if(k==='KeyV')toggleVectors()
      if(['Digit1','Digit2','Digit3'].includes(k)){select([2,0,4][Number(k.at(-1))-1]);state(false)}
    }else{
      if(k==='KeyG')openDialog('map')
      if(k==='KeyA')setGear('auto')
      if(k==='Minus')f.setThrottle(0)
      if(k==='Equal')f.setThrottle(1)
    }
    if(k==='KeyR')state(false)
  }
})
window.addEventListener('keyup',e=>keys.delete(e.code))
function focusLost(){
  clearInput()
  if(!menu&&!dialog)openDialog('pause')
  audio.sync(f,false)
}
window.addEventListener('blur',focusLost)
document.addEventListener('visibilitychange',()=>{if(document.hidden)focusLost()})
window.addEventListener('resize',()=>{clearInput();resize()})
const pinch=()=>{const [a,b]=mouse.values();return Math.hypot(a.x-b.x,a.y-b.y)}
canvas.onpointerdown=e=>{
  if(cam===1)return
  canvas.setPointerCapture(e.pointerId);mouse.set(e.pointerId,{x:e.clientX,y:e.clientY});drag=true
  document.querySelector('.hint').style.opacity=0
}
canvas.onpointermove=e=>{
  const old=mouse.get(e.pointerId)
  if(!old)return
  const len=mouse.size===2?pinch():0
  mouse.set(e.pointerId,{x:e.clientX,y:e.clientY})
  if(len>0){
    orbit.distance=clamp(orbit.distance*len/Math.max(1,pinch()),.72,2.2)
  }else{
    orbit.angle-=(e.clientX-old.x)*(isAgy()?.0065:.007)
    orbit.elevation=clamp(orbit.elevation+(e.clientY-old.y)*(isAgy()?.0065:.005),f.ground?-.06:isAgy()?-.35:-.51,isAgy()?1.35:1.06)
  }
}
canvas.onlostpointercapture=e=>{mouse.delete(e.pointerId);drag=mouse.size>0}
canvas.onwheel=e=>{e.preventDefault();if(cam!==1)orbit.distance=clamp(orbit.distance*Math.exp(e.deltaY*.001),.72,2.2)}
canvas.ondblclick=resetView

const tickMarks=Array.from({length:27},()=>{
  const tick=document.createElement('span')
  el('scale').appendChild(tick)
  return tick
})
function headingUpdate(){
  const hdg=(f.heading*180/Math.PI+360)%360,heading=Math.round(hdg)%360
  if(headingID===heading)return
  headingID=heading
  text('heading',String(heading).padStart(3,'0')+'°')
  let i=0
  for(const tick of tickMarks){
    const a=Math.round(hdg/5)*5-65+(i++)*5,n=(a+360)%360
    tick.style.left=(50+(a-hdg)*.96)+'%'
    tick.textContent=n%30===0?({0:'N',90:'E',180:'S',270:'W'})[n]||n:''
    tick.classList.toggle('long',n%30===0)
  }
}
const speed=el('speed').querySelector('strong'),height=el('height').querySelector('strong')
function updateHud(){
  headingUpdate()
  systems.paint()
  const v=Math.round(f.speed*3.6),h=Math.round(f.p.y),power=Math.round(f.throttle*100)
  speed.textContent=v;height.textContent=h
  speed.previousElementSibling.previousElementSibling.style.backgroundPositionY=(v*1.2%12)+'px'
  height.previousElementSibling.previousElementSibling.style.backgroundPositionY=(h*.6%12)+'px'
  text('thrust',power+'%');el('power').value=power
  const boost=f.throttle>1&&!f.flameout
  el('boost').setAttribute('aria-pressed',String(boost))
  el('boost').style.setProperty('--burn',Math.round(100*f.afterburn)+'%')
  el('boost').title=boost?'点击退回 100% · Z':'点击加力至 120% · Z'
  document.body.classList.toggle('burning',boost)
  el('touchPower').firstElementChild.style.height=power/1.2+'%'
  el('touchPower').lastElementChild.style.bottom=clamp(power/1.2,4,96)+'%'
  text('gearValue',f.gear<=.001?'已收起':f.gear>=.999?'已放下':f.gearCmd?'放轮中':'收轮中')
  if(didGear!==f.gearMode){
    for(const b of gears){b.classList.toggle('active',f.gearMode===b.dataset.gear);b.setAttribute('aria-pressed',String(f.gearMode===b.dataset.gear))}
    didGear=f.gearMode
  }
  text('timer',clock(f.time)+(route===3?' · '+f.gate+'/8':''));text('agl',Math.round(f.agl));text('vs',Math.round(f.v.y))
  text('touchBrake',f.ground?'刹车':'减速')
  text('mach','M '+f.mach.toFixed(2))
  text('gforce',f.load.toFixed(1)+' G')
  text('flowState',airFX.label)
  const arc=Math.floor(Math.abs(f.axisArc))
  const showArc=!f.ground&&arc>=15&&f.time-f.axisTime<1.25
  const mode=showArc?f.axisName+' '+arc+'°':''
  const braking=f.airbrake&&!f.ground?'减速板':f.wheelBrake&&f.ground?'轮刹':''
  text('flightMode',[f.sas?'':'手动',mode,braking,!f.ground&&f.groundFactor<.92?'地效':''].filter(Boolean).join(' · '))
  text('alerts',f.flameout?(f.fuelKg<.1?'燃油耗尽 · 滑翔':'供油中断 · 滑翔'):Math.max(Math.abs(f.p.x),Math.abs(f.p.z))>13400?'接近航区边界，请转向':f.ground?(f.touchdown?'已接地 · 收油刹车':f.speed>78?'轻拉抬头':'跑道滑行'):f.agl<61&&f.v.y<0?'注意离地高度':f.speed<63?'速度过低':'')
}
function follow(delta){
  const ar=camera.aspect,portrait=ar<.9
  const zooming=menu?Math.min(ar/1.6,1.14):Math.min(ar/1.15,1)
  const t=f.ground?.197:route>=9?.236:.109
  if(!drag&&cam===0&&!menu){
    orbit.angle*=Math.exp(-delta*3);orbit.elevation*=Math.exp(-delta*3)
  }
  if(sight>=0)compose(camera,orbit,floor,lookouts[sight],skyTime)
  else if(menu){
    const theta=routes[route].angle+orbit.angle-f.heading+Math.sin(skyTime*.128)*.037
    const elv=t+orbit.elevation+.008*Math.cos(skyTime*.173)
    camera.fov=43
    const d=23.6*orbit.distance/(portrait?Math.min(ar*.86,.73):zooming)
    vec.set(Math.sin(theta)*Math.cos(elv),Math.sin(elv),Math.cos(theta)*Math.cos(elv))
    camera.position.copy(f.p).addScaledVector(vec,d)
    focus.copy(f.p);focus.y+=portrait?-d*.084:-d*.026
    camera.up.set(0,1,0);camera.lookAt(focus)
  }else if(cam===1){
    camera.fov=68
    camera.position.copy(f.p).add(vec.set(0,1.49,-3.38).applyQuaternion(f.q))
    camera.quaternion.copy(f.q)
  }else{
    const ease=intro*intro*(3-2*intro)
    camera.fov=cam===2?45:57-14*ease
    const theta=orbit.angle+(cam===2?orbitStart+.93:0)+previewAngle*ease
    const elv=clamp((cam===2?.215:.269)+orbit.elevation+ease*(t+previewEl-.269),-.85,1.43)
    const d=((cam===2?24+6*Math.sin(f.pitch)**2:38)*orbit.distance/Math.max(zooming,.482))*(1-ease)+ease*23.6/(portrait?Math.min(ar*.86,.73):Math.min(ar/1.6,1.14))
    vec.set(Math.sin(theta)*Math.cos(elv),Math.sin(elv),Math.cos(theta)*Math.cos(elv))
    camera.up.set(0,1,0)
    if(cam===0){
      const rot=chase.follow(f.q,delta)
      vec.applyQuaternion(rot);camera.up.applyQuaternion(rot)
    }
    camera.position.copy(f.p).addScaledVector(vec,d)
    camera.position.y=Math.max(floor(camera.position.x,camera.position.z)+1.65,camera.position.y)
    focus.copy(f.p).addScaledVector(camera.up,cam===2?0:d*(.088*(1-ease)-ease*(portrait?.084:.026)))
    if(route===15&&cam===2&&f.p.y<32){
      const shift=Math.min(1,(32-f.p.y)/12)*Math.min(1,orbit.distance/2)*(portrait?.44:1)
      focus.addScaledVector(vec.copy(f.v).normalize(),-9*shift)
      focus.y-=3*shift
    }
    camera.lookAt(focus)
  }
  const eye=camera.position,showExterior=sight<0&&(menu||cam!==1)
  camera.near=sceneNear(eye.y-floor(eye.x,eye.z),showExterior?eye.distanceTo(f.p):Infinity)
  camera.updateProjectionMatrix();camera.updateMatrixWorld()
}
function objective(){
  const o=el('target')
  if(route!==3||f.gate>=gates.length){o.style.display='none';return}
  vec.fromArray(gates[f.gate])
  const distance=Math.round(f.p.distanceTo(vec))
  vec.y+=157;vec.project(camera)
  o.style.display=vec.z>1?'none':'block'
  o.style.left=clamp((1+vec.x)*.5,.075,.925)*100+'%';o.style.top=clamp((1-vec.y)*.5,.16,.82)*100+'%'
  o.lastElementChild.textContent=(f.gate+1)+' / 8　'+distance+' m'
}
function render(now){
  requestAnimationFrame(render)
  if(document.hidden){last=now;return}
  const elapsed=last?(now-last)/1000:0
  if(dialog&&dialog!=='settings'&&elapsed>0&&elapsed<.185)return
  if((menu||dialog)&&elapsed>0&&elapsed<.031)return
  last=now
  if(prefs.monitor)renderer.info.reset()
  const delta=Math.max(0,Math.min(.125,elapsed))
  if(!dialog){
    skyTime+=delta;intro=Math.max(0,intro-delta/1.33)
    if(!menu){
      const pads=gamepads?.()
      controls.poll(pads?.[0]||pads?.[1],padAction)
      carry=f.frame(controls,cam===2?orbit:null,delta,carry)
    }
  }
  plane.root.visible=sight<0&&(menu||cam!==1);plane.pose(f,menu||intro>0,menu?1:intro*intro*(3-2*intro))
  follow(dialog?0:delta)
  if(sight>=0)light.u.uPlane.value.set(0,-500,0)
  else light.u.uPlane.value.copy(f.p)
  light.u.uTime.value=skyTime
  world.pass.tick(skyTime,menu?null:f)
  const subject=sight>=0?observer:f
  world.update(camera.position,subject.p,camera);scenery.update(subject,world.low,camera.position)
  airFX.update(f,dialog?0:delta,world.low,world.cloudContact,weather,!menu&&intro<.18,cam===1)
  if(!menu){
    if(now-uiTime>45){updateHud();uiTime=now}
    const point=track[track.length-1]
    if(!point||Math.hypot(point[0]-f.p.x,point[1]-f.p.z)>65){
      track.push([f.p.x,f.p.z]);if(track.length>550)track.shift()
    }
    objective()
    if(f.ended&&!dialog)openDialog('finish')
  }
  cityShadow.update(renderer,scene)
  shadow.update(renderer,scene,plane.root.visible&&!world.low)
  cloudPass.quad.visible=false
  world.volume.trail.read(airFX.wake)
  world.reflect(renderer,scene,camera)
  cloudPass.draw(renderer,camera,world.volume,skyTime,weather,light.index)
  optics.draw(renderer,scene,camera,world.low)
  airFX.refract(renderer,camera)
  if(!menu&&cam===1)cockpit.paint(renderer,f,camera.aspect,light,touchUI())
  if(audio.ctx)audio.sync(f,!menu&&!dialog)
  if(!menu&&!dialog&&(quality===0||prefs.monitor)){
    const old=pacing.factor
    if(pacing.sample(elapsed,quality===0)){
      if(prefs.monitor){
        const {calls,triangles}=renderer.info.render
        meter.textContent=Math.round(pacing.fps)+' FPS · P95 '+pacing.p95.toFixed(1)+' ms\n'+canvas.width+'×'+canvas.height+' · '+calls+' draws · '+Math.round(triangles/1000)+'k △'
      }
      if(old!==pacing.factor)resize()
    }
  }
}
resize();select(0)
const entry=new URLSearchParams(location.search).get('bay')
if(entry==='cloud')select(6)
else if(entry==='surf')select(15)
else if(entry==='fly')select(14)
else if(entry&&Number.isInteger(+entry)&&+entry>=36&&+entry<=lookouts.length){
  origin=route;oldSky=light.index;lookout(+entry-1)
}
render(performance.now())
el('loading').remove()
document.body.dataset.ready='1'
