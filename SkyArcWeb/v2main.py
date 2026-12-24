from pathlib import Path
import json
dep=Path(Path('.build/depdir').read_text().strip())
for name in ['package.json','package-lock.json']:
 p=Path('.build')/name
 data=(dep/name).read_text()
 p.write_text(data.replace('"0.1.0"','"0.2.0"',2 if 'lock' in name else 1))
 p.replace(name)
p=Path('src/shell.html')
s=p.read_text().replace(' / 04',' / 05').replace('<div id="stick"><div></div></div>','''<div id="touchArea"><div id="stick"><div></div></div></div>
  <button id="touchBrake" aria-label="按住减速或刹车">减速</button>
  <div id="flightMode"></div>''')
p.write_text(s)
p=Path('src/main.js')
s=p.read_text()
def swap(a,b,insert):
 global s
 i=s.index(a);j=s.index(b,i)
 s=s[:i]+insert+s[j:]
s="""import {Controls,connectTouch,preferences} from './controls.js'
"""+s
s=s.replace("const keys=new Set(),touch={pitch:0,roll:0},input={},mouse=new Map()",'''const prefs=preferences(),controls=new Controls(prefs),keys=controls.keys,mouse=new Map()
connectTouch(controls,f)
const isAgy=()=>!prefs.profile
const touchUI=()=>prefs.show===1||prefs.show===0&&(coarse||navigator.maxTouchPoints>0||innerWidth<=760)
function layout(){
  const body=document.body
  body.classList.toggle('virtual',touchUI())
  body.classList.toggle('lefty',!!prefs.hand)
  body.classList.toggle('floating',!prefs.stick)
  el('map').setAttribute('aria-label','区域地图 '+(isAgy()?'Tab':'G'))
}
function stickHint(){
  return (prefs.hand?'左侧摇杆 · 右侧油门':'左侧油门 · 右侧摇杆')+(prefs.reverse?' · 上推抬头':' · 下拉抬头')
}''')
s=s.replace('quality=0,weather','quality=prefs.quality,weather').replace('  camera.aspect=innerWidth','  layout()\n  camera.aspect=innerWidth')
s=s.replace('  renderer.setPixelRatio','''  light.u.uTrace.value=+(prefs.trace===2||prefs.trace===0&&!world.low)
  document.body.dataset.trace=String(light.u.uTrace.value)
  renderer.setPixelRatio''')
swap('  keys.clear()', '  mouse.clear()', '  controls.clear()\n')
s=s.replace("function state(hangar){","""function resetAircraft(){
  f.reset(route)
  if(isAgy()){
    f.setGear(f.ground?'down':'up')
    if(f.ground)f.throttle=f.power=0
  }
}
function state(hangar){""")
s=s.replace('close();resetView();f.reset(route);track.length=0','close();resetView();resetAircraft();track.length=0')
s=s.replace("toast('保持油门即可辅助起飞')","toast(isAgy()?(touchUI()?'油门推至顶部 · 下拉抬头':'按住 Shift 增加油门 · S 抬头'):'保持油门即可辅助起飞')")
s=s.replace("toast(coarse?'左侧摇杆控制方向 · 右侧滑动调节油门':'方向键操控 · W / S 调油门 · C 切换视角')","toast(touchUI()?stickHint():isAgy()?'W / S 俯仰 · A / D 滚转 · Shift / Ctrl 调油门':'方向键操控 · W / S 调油门 · C 切换视角')")
s=s.replace('cam=(cam+1)%3','cam=(cam+(isAgy()?2:1))%3')
s=s.replace('function openDialog(type){', '''function toggleGear(){setGear(f.gearCmd?'up':'down')}
function toggleAssist(){f.sas=!f.sas;toast(f.sas?'增稳已开启':'手动模式 · 松杆保留倾角')}
function toggleVectors(){plane.vectors.visible=!plane.vectors.visible;toast(plane.vectors.visible?'显示气动力方向':'隐藏气动力方向')}
function padAction(button){
  if(button===0)toggleGear()
  if(button===3)toggleCam()
  if(button===4)toggleAssist()
  if(button===5)toggleVectors()
}
function openDialog(type){''')
swap("""    dialogContent.innerHTML='<p>轻推""","""  }else{
    const finished=""","""    dialogContent.innerHTML=(touchUI()?'<p>'+stickHint()+'。'+(prefs.stick?'在圆盘内拖动。':'触碰摇杆侧空白处，起点即为中心。')+'松开后摇杆回中，油门保持。暂停后可更换布局。</p>':'')+
      (isAgy()?row('低头 / 抬头','W ↑','S ↓')+row('左倾 / 右倾','A ←','D →')+row('增加 / 减少油门','Shift 或 =','Ctrl 或 −')+
      row('减速板 / 轮刹','X','B 或空格')+row('起落架 / 增稳 / 力向量','G','F','V')+row('视角 / 地图 / 暂停','C','Tab','Esc')+row('跑道 / 巡航 / 低空','1','2','3'):
      row('俯仰 / 滚转','↑ ↓','← →')+row('增加 / 减少油门','W','S')+row('满推 / 怠速 / 制动','=','−','B')+row('收轮 / 放轮 / 自动','U','J','A')+row('视角 / 地图 / 暂停','C','G','Esc'))+
      row('左转 / 右转','Q','E')+
      '<p>外部视角可拖动旋转，滚轮或双指缩放。选择海岛机场从跑道起飞。标准手柄用左杆操纵、右杆转向，扳机调油门。</p>'+btn('ok','知道了',true)
    el('ok').onclick=close
  }else if(type==='settings'){
    text('dTitle','飞行设置')
    const pick=(title,name,items)=>options(title,name,items,prefs[name])
    const tabs=['画面','操纵','触屏摇杆']
    const pages=[
      ()=>options('时段','light',skies.map(s=>s.name),light.index)+options('云量','weather',cloudOptions,weather)+
        pick('渲染质量','quality',['自动','流畅','精细'])+pick('局部光追反射','trace',['自动','关闭','开启'])+'<p>在水面和舱盖追踪地形反射。自动模式会根据设备和帧耗时调节反射、分辨率和远景。</p>',
      ()=>pick('操纵预设','profile',['agy · RaptorAero','SkyArc 经典'])+
        (isAgy()?row('低头 / 抬头','W','S')+row('左倾 / 右倾','A','D')+row('加油 / 减油','Shift','Ctrl')+row('起落架 / 增稳','G','F')+row('减速板 / 轮刹','X','空格')+row('视角 / 地图','C','Tab'):
        row('俯仰 / 滚转','↑ ↓','← →')+row('加油 / 减油','W','S')+row('视角 / 地图','C','G'))+
        '<p>切换预设会重置摇杆布局与方向，可在「触屏摇杆」中单独调整。</p>',
      ()=>pick('显示触控','show',['自动','常开','关闭'])+pick('飞行摇杆','stick',['浮动','固定'])+pick('摇杆位置','hand',['右手','左手'])+pick('灵敏度','gain',['柔和','标准','灵敏'])+pick('俯仰方向','reverse',['下拉抬头','上推抬头'])
    ]
    dialogContent.innerHTML='<div class="tabs">'+tabs.map((label,i)=>'<button data-tab="'+i+'">'+label+'</button>').join('')+'</div><div id="panel"></div>'+btn('ok',menu?'完成':'继续飞行',true)
    function tab(i){
      el('panel').innerHTML=pages[i]()
      for(const b of dialogContent.querySelectorAll('[data-tab]'))b.classList.toggle('active',+b.dataset.tab===i)
      for(const b of dialogContent.querySelectorAll('[data-setting]'))b.onclick=()=>{
        const v=+b.dataset.value,name=b.dataset.setting
        if(name==='light')changeSky(v)
        else if(name==='weather')changeSky(light.index,v)
        else {
          if(name==='profile'&&prefs.profile!==v)Object.assign(prefs,{stick:v,hand:v,gain:1,reverse:0})
          prefs[name]=v
          if(name==='quality'){quality=v;adapt=1}
          if(name==='quality'||name==='trace')resize()
          else layout()
          try{localStorage.setItem('skyarc.prefs.v2',JSON.stringify(prefs))}catch{}
        }
        if(name==='profile')tab(i)
        else for(const o of b.parentElement.children)o.classList.toggle('active',b===o)
      }
    }
    for(const b of dialogContent.querySelectorAll('[data-tab]'))b.onclick=()=>tab(+b.dataset.tab)
    tab(0);el('ok').onclick=close
""")
s=s.replace("btn('resume','继续飞行',true)","btn('resume','继续飞行',true)+btn('options','画面与操纵设置')+btn('assist',f.sas?'关闭增稳':'开启增稳')").replace("if(!finished)el('resume').onclick=close","""if(!finished){
      el('resume').onclick=close
      el('options').onclick=()=>openDialog('settings')
      el('assist').onclick=()=>{close();toggleAssist()}
    }""")
s=s.replace('  if(e.metaKey||e.altKey||e.ctrlKey)return\n  const k=e.code',"""  const k=e.code
  if(e.metaKey||e.altKey)return
  if(e.ctrlKey&&(menu||dialog||!isAgy()))return
  if(e.ctrlKey&&['KeyW','KeyS','KeyA','KeyD','KeyF','KeyG','KeyQ','KeyE','Equal','Minus'].includes(k))e.preventDefault()""")
s=s.replace("    if(k==='Tab'){","""    if(k==='Tab'&&dialog==='map'&&isAgy()){e.preventDefault();close();return}
    if(k==='Tab'){""")
s=s.replace("if(k==='KeyF')full()","if(k==='KeyF'&&(menu||!isAgy()))full()")
swap("    if(k==='Escape'||k==='Space'", "    if(k==='KeyR')", """    if(k==='Escape'||(!isAgy()&&k==='Space')||k==='KeyP')openDialog('pause')
    if(k==='KeyC')toggleCam()
    if(k==='KeyU')setGear('up')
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
      if(k==='Minus')f.throttle=0
      if(k==='Equal')f.throttle=1
    }
""")
swap("window.addEventListener('resize',resize)", "const pinch=", """window.addEventListener('resize',()=>{clearInput();resize()})
""")
s=s.replace("  text('alerts',","""  text('touchBrake',f.ground?'刹车':'减速')
  text('flightMode',(!f.sas?'手动  ':'')+(f.airbrake&&!f.ground?'减速板':f.wheelBrake&&f.ground?'轮刹':''))
  text('alerts',""")
swap('      input.pitch=touch.pitch','    }\n  }\n  plane.root',"""      const pads=navigator.getGamepads?.()
      controls.poll(pads?.[0]||pads?.[1],padAction)
      carry+=delta
      while(carry>=dt){f.step(controls.sample(dt,cam===2?orbit:null));carry-=dt}
""")
s=s.replace('cockpit.paint(renderer,f,camera.aspect)','cockpit.paint(renderer,f,camera.aspect,light,touchUI())')
p.write_text(s)
