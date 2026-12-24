import * as T from 'three'
import {Lighting,skies} from './lighting.js'
import {mapView} from './map.js'
import {Plane} from './model.js'
import {World,floor} from './world.js'
import {Flight,routes,dt,clamp,gates} from './physics.js'
import {Scenery} from './scenery.js'
import {AircraftShadow,CityShadow} from './shadow.js'
import {Cockpit} from './cockpit.js'
import {el,icon,EngineSound} from './interface.js'

const canvas=el('scene')
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance'})
const scene=new T.Scene(),camera=new T.PerspectiveCamera(43,1,.38,42000)
const light=new Lighting(),world=new World(scene,light),plane=new Plane(scene,light),f=new Flight(floor)
const shadow=new AircraftShadow(plane,light)
const scenery=new Scenery(scene,light),audio=new EngineSound()
const cityShadow=new CityShadow(scenery,light)
const orbit={angle:0,elevation:0,distance:1}
const keys=new Set(),touch={pitch:0,roll:0},input={},mouse=new Map()
const vec=new T.Vector3(),focus=new T.Vector3()
const coarse=matchMedia('(pointer:coarse)').matches
const track=[]
let intro=0,previewAngle=0,previewEl=0
let cockpit,menu=true,dialog='',route=0,cam=0,drag=false,quality=0,weather=1,skyTime=0
let last=0,carry=0,frames=0,windowTime=0,uiTime=0,scale=1,adapt=1,toastID
let didGear=-1,headingID=-1,lastFocus=null
const cloudOptions=['晴朗','疏云','多云']
const clock=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(Math.floor(t%60)).padStart(2,'0')
const text=(id,val)=>{const o=el(id);if(o.textContent!==String(val))o.textContent=val}
function toast(message){
  text('toast',message);el('toast').classList.add('show');clearTimeout(toastID)
  toastID=setTimeout(()=>el('toast').classList.remove('show'),1850)
}
function resize(){
  camera.aspect=innerWidth/innerHeight
  const ratio=quality===1?.86:quality===2?Math.min(devicePixelRatio*1.3,2):Math.max(1,Math.min(1.67,devicePixelRatio*1.24))
  const pixels=quality===2?5000000:quality===1?1220000:coarse?1710000:2960000
  scale=Math.min(ratio,Math.sqrt(pixels/(innerWidth*innerHeight)))*(quality===0?adapt:1)
  world.low=quality===1||quality===0&&(coarse||adapt<.9)
  renderer.setPixelRatio(scale);renderer.setSize(innerWidth,innerHeight,false)
}
function changeSky(i=light.index,w=weather){
  light.set(i);weather=w
  light.u.uClouds.value=[0,.86,1][weather]
  text('lighting',skies[i].name);text('cloudiness',cloudOptions[w])
}
function clearInput(){
  keys.clear()
  touch.roll=touch.pitch=0
  el('stick').firstElementChild.style.transform=''
  mouse.clear();drag=false
}
function resetView(){
  orbit.angle=orbit.elevation=0;orbit.distance=1
}
function select(i){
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
  el('scrim').hidden=true;dialog=''
  clearInput();carry=0;last=performance.now()
  if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true})
}
function state(hangar){
  intro=!hangar&&menu&&!matchMedia('(prefers-reduced-motion: reduce)').matches?1:0
  previewAngle=routes[route].angle+orbit.angle;previewEl=orbit.elevation
  menu=hangar;cam=0
  document.body.dataset.state=menu?'hangar':'flight'
  document.body.classList.remove('cockpit')
  headingID=didGear=-1
  close();resetView();f.reset(route);track.length=0
  document.activeElement?.blur()
  if(!menu){
    updateHud()
    if(route===2)toast('保持油门即可辅助起飞')
    else if(route===3)toast('依次飞过 8 个光环')
    else toast(coarse?'左侧摇杆控制方向 · 右侧滑动调节油门':'方向键操控 · W / S 调油门 · C 切换视角')
  }else el('toast').classList.remove('show')
}
function toggleCam(){
  if(menu||dialog)return
  intro=0;cam=(cam+1)%3;resetView()
  document.body.classList.toggle('cockpit',cam===1)
  if(cam===1)cockpit??=new Cockpit()
  toast(['跟随视角','座舱视角','环绕视角'][cam])
}
function setGear(mode){
  if(!f.setGear(mode))toast('接地时无法收轮')
  else toast(({up:'正在收轮',down:'正在放轮',auto:'自动起落架'})[mode])
}
function openDialog(type){
  if(!dialog)lastFocus=document.activeElement
  dialog=type
  clearInput()
  el('scrim').hidden=false
  el('close').hidden=type==='finish'
  el('toast').classList.remove('show')
  el('dialog').scrollTop=0
  const dialogContent=el('content')
  const btn=(id,label,primary=false)=>'<button id="'+id+'" class="'+(primary?'primary':'sub')+'">'+label+'</button>'
  const row=(label,...shortcuts)=>'<div class="helpRow"><b>'+label+'</b><span>'+shortcuts.map(t=>'<kbd>'+t+'</kbd>').join(' ')+'</span></div>'
  const options=(label,key,values,index)=>'<label>'+label+'</label><div class="options">'+values.map((v,i)=>'<button class="'+(index===i?'active':'')+'" data-setting="'+key+'" data-value="'+i+'">'+v+'</button>').join('')+'</div>'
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
    dialogContent.innerHTML='<p>轻推摇杆低头，下拉抬头。松开后自动回正，油门保持在设定位置。</p>'+
      (coarse?'<p>左手拖动摇杆，右手上下滑动油门。轻点相机切换视角，双指缩放外部视角。</p>':
      row('低头 / 抬头','↑','↓')+row('左倾 / 右倾','←','→')+row('增加 / 减少油门','W','S')+row('满推 / 怠速 / 制动','=','−','B')+
      row('收轮 / 放轮 / 自动','U','J','A')+row('左转 / 右转','Q','E')+row('视角 / 地图 / 暂停','C','G','Esc'))+
      '<p>外部视角下可拖动旋转、滚轮缩放。选择海岛机场可从跑道起飞。返航时在跑道上方放轮，平稳接地。</p>'+btn('ok','知道了',true)
    el('ok').onclick=close
  }else if(type==='settings'){
    text('dTitle','飞行设置')
    dialogContent.innerHTML=options('时段','light',skies.map(s=>s.name),light.index)+options('云量','weather',cloudOptions,weather)+
      options('渲染质量','quality',['自动','流畅','精细'],quality)+'<p>自动模式会根据帧耗时调整渲染分辨率和远景细节。</p>'+btn('ok','完成',true)
    dialogContent.querySelectorAll('[data-setting]').forEach(b=>b.onclick=()=>{
      const i=Number(b.dataset.value)
      if(b.dataset.setting==='light')changeSky(i)
      if(b.dataset.setting==='weather')changeSky(light.index,i)
      if(b.dataset.setting==='quality'){quality=i;adapt=1;resize()}
      for(const o of b.parentElement.children)o.classList.toggle('active',b===o)
    })
    el('ok').onclick=close
  }else{
    const finished=type==='finish'
    text('dTitle',finished?f.ended:'飞行暂停')
    let score=''
    if(f.ended==='挑战完成'){
      try{
        const best=Math.min(Number(localStorage.getItem('skyarc.best'))||Infinity,f.time)
        localStorage.setItem('skyarc.best',String(best));score=' · 最佳 '+best.toFixed(2)+' 秒'
      }catch{}
    }
    dialogContent.innerHTML='<p>'+routes[route].name+'　·　'+(route===3?f.gate+' / 8 环　·　'+f.time.toFixed(2)+' 秒'+score:clock(f.time))+'</p>'+
       (finished?'':btn('resume','继续飞行',true))+btn('retry','重新开始',finished)+btn('pick','返回选景')
    if(!finished)el('resume').onclick=close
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
el('prev').onclick=()=>select(route-1);el('next').onclick=()=>select(route+1)
el('sound').onclick=()=>{try{audio.toggle()}catch{toast('当前设备无法开启音频')}}
el('map').onclick=()=>openDialog('map');el('cam').onclick=toggleCam;el('pause').onclick=()=>openDialog('pause')
el('sun').onclick=()=>changeSky((light.index+1)%3);el('sky').onclick=()=>changeSky(light.index,(weather+1)%3)
el('full').onclick=full;el('help').onclick=()=>openDialog('help');el('settings').onclick=()=>openDialog('settings')
el('play').onclick=()=>state(false)
el('close').onclick=close
el('scrim').onclick=e=>{if(e.target===el('scrim')&&dialog!=='finish')close()}
el('power').oninput=e=>f.throttle=Number(e.target.value)/100
const gears=[...document.querySelectorAll('[data-gear]')]
gears.forEach(b=>b.onclick=()=>setGear(b.dataset.gear))
window.addEventListener('keydown',e=>{
  if(e.metaKey||e.altKey||e.ctrlKey)return
  const k=e.code
  if(dialog){
    if(k==='Tab'){
      e.preventDefault()
      const a=[...el('dialog').querySelectorAll('button:not([hidden])')]
      a[(a.indexOf(document.activeElement)+(e.shiftKey?-1:1)+a.length)%a.length].focus()
    }
    if(e.repeat)return
    if(k==='KeyG'&&dialog==='map'){close();return}
    if(k==='Escape')dialog==='finish'?state(true):close()
    if(k==='Space'&&dialog==='pause'){e.preventDefault();close()}
    return
  }
  if(k.startsWith('Arrow')||k==='Space')e.preventDefault()
  if(e.repeat)return
  keys.add(k)
  if(k==='KeyH')openDialog('help')
  if(k==='KeyM')el('sound').click()
  if(k==='KeyF')full()
  if(k==='KeyT')el('sun').click()
  if(k==='KeyY')el('sky').click()
  if(menu){
    if(k==='ArrowLeft'||k==='ArrowRight')select(route+(k==='ArrowLeft'?-1:1))
    if(k==='Space'||k==='Enter'&&document.activeElement===document.body)state(false)
  }else{
    if(k==='Escape'||k==='Space'||k==='KeyP')openDialog('pause')
    if(k==='KeyG')openDialog('map')
    if(k==='KeyC')toggleCam()
    if(k==='KeyU')setGear('up')
    if(k==='KeyJ')setGear('down')
    if(k==='KeyA')setGear('auto')
    if(k==='Minus')f.throttle=0
    if(k==='Equal')f.throttle=1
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
window.addEventListener('resize',resize)
function pad(id,move,end=()=>{}){
  const control=el(id)
  let pid=null
  control.onpointerdown=e=>{
    if(pid!==null)return
    control.setPointerCapture(pid=e.pointerId);move(e,control.getBoundingClientRect())
  }
  control.onpointermove=e=>{if(e.pointerId===pid)move(e,control.getBoundingClientRect())}
  control.onlostpointercapture=()=>{pid=null;end()}
}
pad('stick',(e,r)=>{
  let x=e.clientX-r.x-r.width/2,y=e.clientY-r.y-r.height/2
  const radius=r.width*.32,k=radius/Math.max(radius,Math.hypot(x,y))
  touch.roll=x*k/radius;touch.pitch=y*k/radius
  el('stick').firstElementChild.style.transform='translate('+x*k+'px,'+y*k+'px)'
},()=>{touch.pitch=touch.roll=0;el('stick').firstElementChild.style.transform=''})
pad('touchPower',(e,r)=>f.throttle=clamp((r.bottom-e.clientY)/r.height))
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
    orbit.angle-=(e.clientX-old.x)*.007
    orbit.elevation=clamp(orbit.elevation+(e.clientY-old.y)*.005,f.ground?-.06:-.51,1.06)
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
  const v=Math.round(f.speed*3.6),h=Math.round(f.p.y),power=Math.round(f.throttle*100)
  speed.textContent=v;height.textContent=h
  speed.previousElementSibling.previousElementSibling.style.backgroundPositionY=(v*1.2%12)+'px'
  height.previousElementSibling.previousElementSibling.style.backgroundPositionY=(h*.6%12)+'px'
  text('thrust',power+'%');el('power').value=power
  el('touchPower').firstElementChild.style.height=power+'%'
  el('touchPower').lastElementChild.style.bottom=clamp(power,5,95)+'%'
  text('gearValue',f.gear<=.001?'已收起':f.gear>=.999?'已放下':f.gearCmd?'放轮中':'收轮中')
  if(didGear!==f.gearMode){
    for(const b of gears){b.classList.toggle('active',f.gearMode===b.dataset.gear);b.setAttribute('aria-pressed',String(f.gearMode===b.dataset.gear))}
    didGear=f.gearMode
  }
  text('timer',clock(f.time)+(route===3?' · '+f.gate+'/8':''));text('agl',Math.round(f.agl));text('vs',Math.round(f.v.y))
  text('alerts',Math.max(Math.abs(f.p.x),Math.abs(f.p.z))>13400?'接近航区边界，请转向':f.ground?'跑道滑行':f.agl<61&&f.v.y<0?'注意离地高度':f.speed<63?'速度过低':'')
}
function follow(delta){
  const ar=camera.aspect,portrait=ar<.9
  const zooming=menu?Math.min(ar/1.6,1.14):Math.min(ar/1.15,1)
  const t=f.ground?.197:.109
  if(!drag&&cam===0&&!menu){
    orbit.angle*=Math.exp(-delta*3);orbit.elevation*=Math.exp(-delta*3)
  }
  if(menu){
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
    const theta=-f.heading+orbit.angle+(cam===2?.93:0)+previewAngle*ease
    const elv=clamp((cam===2?.215:.269)-f.pitch*.72+orbit.elevation+ease*(t+previewEl-.269),-.85,1.43)
    const d=((cam===2?24:38)*orbit.distance/Math.max(zooming,.482))*(1-ease)+ease*23.6/(portrait?Math.min(ar*.86,.73):Math.min(ar/1.6,1.14))
    vec.set(Math.sin(theta)*Math.cos(elv),Math.sin(elv),Math.cos(theta)*Math.cos(elv))
    camera.position.copy(f.p).addScaledVector(vec,d)
    camera.position.y=Math.max(floor(camera.position.x,camera.position.z)+1.65,camera.position.y)
    focus.copy(f.p);focus.y+=cam===2?0:d*(.088*(1-ease)-ease*(portrait?.084:.026))
    camera.up.set(0,1,0);camera.lookAt(focus)
    if(cam===0)camera.rotateZ(-f.bank*.26)
  }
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
  const delta=Math.max(0,Math.min(.125,elapsed))
  if(!dialog){
    skyTime+=delta;intro=Math.max(0,intro-delta/1.33)
    if(!menu){
      input.pitch=touch.pitch+keys.has('ArrowDown')-keys.has('ArrowUp')
      input.roll=touch.roll+keys.has('ArrowRight')-keys.has('ArrowLeft')
      input.yaw=Number(keys.has('KeyE'))-keys.has('KeyQ')
      input.power=Number(keys.has('KeyW'))-keys.has('KeyS')
      input.brake=keys.has('KeyB')
      carry+=delta
      while(carry>=dt){f.step(input);carry-=dt}
    }
  }
  plane.root.visible=menu||cam!==1;plane.pose(f,menu||intro>0,menu?1:intro*intro*(3-2*intro))
  follow(dialog?0:delta)
  light.u.uPlane.value.copy(f.p);light.u.uTime.value=skyTime
  world.update(camera.position);scenery.update(f,world.low)
  if(!menu){
    if(now-uiTime>45){updateHud();uiTime=now}
    const point=track[track.length-1]
    if(!point||Math.hypot(point[0]-f.p.x,point[1]-f.p.z)>65){
      track.push([f.p.x,f.p.z]);if(track.length>550)track.shift()
    }
    objective()
    if(f.ended&&!dialog)openDialog('finish')
  }
  if(scenery.city.visible)cityShadow.update(renderer,scene)
  shadow.update(renderer,scene,plane.root.visible&&!world.low)
  renderer.render(scene,camera)
  if(!menu&&cam===1)cockpit.paint(renderer,f,camera.aspect)
  if(audio.ctx)audio.sync(f,!menu&&!dialog)
  if(!menu&&!dialog&&quality===0&&elapsed>0){
    windowTime+=elapsed;frames++
    if(windowTime>2.1){
      const fps=frames/windowTime,old=adapt
      adapt=clamp(adapt+(fps<41?-.1:fps>56?.05:0),.62,1)
      if(old!==adapt)resize()
      frames=0;windowTime=0
    }
  }
}
resize();select(0);render(performance.now())
el('loading').remove()
document.body.dataset.ready='1'
