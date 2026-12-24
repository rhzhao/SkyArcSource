import {sliderCommand} from './power.js'
import {clamp} from './physics.js'

// agy FlightInputController.sampleInputs, adapted to the fixed 120 Hz clock.
// Browser stick Y and touch Y are positive down. Do not negate them a second time.
const axis=x=>clamp(x,-1,1)
const dz=(x=0,d=.08)=>Math.sign(x)*Math.max(0,(Math.abs(x)-d)/(1-d))
const pressed=(keys,a,b)=>keys.has(a)||keys.has(b)
const button=(pad,i)=>!!pad?.buttons[i]?.pressed
export const defaults={airTemp:0,raw:0,profile:0,stick:0,hand:0,gain:1,reverse:0,show:0,gi:0,trace:0,quality:2,monitor:0,livery:0}
export function preferences(touch=false){
  const options={...defaults,quality:touch?0:defaults.quality}
  try{
    const saved=JSON.parse(localStorage.getItem('skyarc.prefs.v2'))
    for(const k in options)if(Number.isInteger(saved?.[k])&&saved[k]>=0&&saved[k]<=(['raw','profile','hand','reverse','stick','monitor'].includes(k)?1:2))options[k]=saved[k]
  }catch{}
  return options
}
export class Controls{
  tilt=new Tilt()
  keys=new Set()
  touch={pitch:0,roll:0,yaw:0,brake:false}
  out={}
  constructor(options){this.opts=options;this.clear()}
  clear(){
    this.keys.clear();this.tilt.reset()
    this.touch.pitch=this.touch.roll=this.touch.yaw=this.x=this.y=this.z=0
    this.touch.brake=false
    this.pad=null
    this.lastButtons=0
    this.release?.()
  }
  // The rising edges are sampled once per animation frame, before physics substeps.
  poll(pad,action){
    this.pad=pad
    let buttons=0
    for(const i of [0,3,4,5,10])if(button(pad,i)){
      buttons|=1<<i
      if(!(this.lastButtons&(1<<i)))action(i)
    }
    this.lastButtons=buttons
  }
  sample(h,orbit){
    const {keys:k,opts:o,touch:t,pad:p,out}=this, agy=!o.profile
    const x=+pressed(k,'ArrowRight',agy?'KeyD':'ArrowRight')-pressed(k,'ArrowLeft',agy?'KeyA':'ArrowLeft')
    const y=+pressed(k,'ArrowDown',agy?'KeyS':'ArrowDown')-pressed(k,'ArrowUp',agy?'KeyW':'ArrowUp')
    const z=+k.has('KeyE')-k.has('KeyQ')
    const response=agy?Math.min(1,h*8.5):1
    this.x+=(x-this.x)*response;this.y+=(y-this.y)*response;this.z+=(z-this.z)*response
    out.roll=axis(this.x+t.roll+this.tilt.roll+dz(p?.axes[0]))
    out.pitch=axis(this.y+this.tilt.pitch+(o.reverse?-t.pitch:t.pitch)+dz(p?.axes[1]))
    const rx=dz(p?.axes[2]),ry=dz(p?.axes[3])
    if(orbit&&p){
      orbit.angle-=rx*1.8*h
      orbit.elevation=clamp(orbit.elevation-ry*1.4*h,-.35,1.35)
    }
    out.yaw=axis(this.z+t.yaw+(orbit?0:rx))
    const plus=pressed(k,'ShiftLeft','ShiftRight')||k.has('Equal')
    const minus=pressed(k,'ControlLeft','ControlRight')||k.has('Minus')
    const rt=p?.buttons[7]?.value||0,lt=p?.buttons[6]?.value||0
    out.throttleRate=(agy?(+plus-minus)*.45:(+k.has('KeyW')-k.has('KeyS'))*.41)+.55*((rt>.05?rt:0)-(lt>.05?lt:0))
    out.airbrake=k.has('KeyX')||button(p,2)||(!agy&&k.has('KeyB'))||t.brake
    out.wheelBrake=k.has('KeyB')||(agy&&k.has('Space'))||button(p,1)||t.brake
    return out
  }
}
export function stickDelta(x,y,w,h,gain,free,output){
  const k=[.65,1,1.45][gain]
  output.roll=axis(x*k/(w*(free?.14:.32)))
  output.pitch=axis(y*k/(h*(free?.14:.32)))
}
export function connectTouch(controls,f){
  const get=id=>document.getElementById(id)
  const stick=get('stick'),area=get('touchArea'),lever=get('touchPower'),brake=get('touchBrake')
  const {touch:t,opts:o}=controls
  let sid=null,pid=null,bid=null,cx=0,cy=0,bounds
  function up(e){
    const id=e?.pointerId
    if(!e||id===sid){
      t.pitch=t.roll=0
      sid=null;stick.style.transform=stick.firstElementChild.style.transform=''
      stick.classList.remove('held')
    }
    if(!e||id===pid)pid=null
    if(!e||id===bid){bid=null;t.brake=false;brake.classList.remove('held')}
  }
  function move(e){
    if(e.pointerId===sid){
      stickDelta(e.clientX-cx,e.clientY-cy,o.stick?bounds.width:innerWidth,o.stick?bounds.height:innerHeight,o.gain,!o.stick,t)
      const a=.32*bounds.width/Math.max(1,Math.hypot(t.pitch,t.roll))
      stick.firstElementChild.style.transform='translate('+t.roll*a+'px,'+t.pitch*a+'px)'
    }else if(e.pointerId===pid){
      const r=lever.getBoundingClientRect()
      f.setThrottle(sliderCommand((r.bottom-e.clientY)/r.height))
    }
  }
  function down(e){
    if(e.button!==0)return
    const target=e.currentTarget
    if(target===lever&&pid===null)pid=e.pointerId
    else if(target===brake&&bid===null){bid=e.pointerId;t.brake=true;brake.classList.add('held')}
    else if(target===area&&sid===null){
      bounds=stick.getBoundingClientRect()
      cx=bounds.x+bounds.width*.5;cy=bounds.y+bounds.height*.5
      if(!o.stick){
        stick.style.transform='translate('+(e.clientX-cx)+'px,'+(e.clientY-cy)+'px)'
        cx=e.clientX;cy=e.clientY
      }
      sid=e.pointerId;stick.classList.add('held')
    }else return
    e.preventDefault();target.setPointerCapture(e.pointerId)
    move(e)
  }
  for(const node of [lever,area,brake]){
    node.onpointerdown=down;node.onpointermove=move
    node.onlostpointercapture=node.onpointercancel=node.onpointerup=up
  }
  const held=new Map()
  for(const id of ['yawLeft','yawRight']){
    const button=get(id)
    button.onpointerdown=e=>{
      e.preventDefault();button.setPointerCapture(e.pointerId)
      held.set(e.pointerId,id==='yawLeft'?-1:1)
      button.classList.add('held');t.yaw=[...held.values()].at(-1)
    }
    button.onlostpointercapture=button.onpointerup=button.onpointercancel=e=>{
      if(!held.delete(e.pointerId))return
      button.classList.remove('held');t.yaw=[...held.values()].at(-1)||0
    }
  }
  controls.release=()=>{
    up();held.clear()
    get('yawLeft').classList.remove('held')
    get('yawRight').classList.remove('held')
  }
}

// Optional, local motion input. A fresh neutral attitude is taken when the
// player resumes or rotates the screen. No permission prompt on game load.
export class Tilt {
  roll=0;pitch=0;enabled=false;reference=null
  reset(){
    this.reference=null;this.roll=this.pitch=0
  }
  move=(event)=>{
    const {beta,gamma}=event
    if(!this.enabled||!Number.isFinite(beta)||!Number.isFinite(gamma))return
    const angle=globalThis.screen?.orientation?.angle??globalThis.orientation??0
    if(this.reference?.angle!==angle)this.reference={beta,gamma,angle}
    const x=(gamma-this.reference.gamma)*Math.PI/180
    const y=((beta-this.reference.beta+540)%360-180)*Math.PI/180
    const a=angle*Math.PI/180
    this.roll=dz(axis((x*Math.cos(a)+y*Math.sin(a))/.55),.04)
    this.pitch=dz(axis((y*Math.cos(a)-x*Math.sin(a))/.55),.04)
  }
  async enable(on){
    if(on){
      if(!globalThis.isSecureContext||!globalThis.DeviceOrientationEvent)return false
      const ask=DeviceOrientationEvent.requestPermission
      if(ask&&await ask.call(DeviceOrientationEvent)!=='granted')return false
      window.addEventListener('deviceorientation',this.move)
    }else window.removeEventListener('deviceorientation',this.move)
    this.enabled=on
    this.reset()
    return true
  }
}
