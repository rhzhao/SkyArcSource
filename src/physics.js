// Web port of agy's generic AeroAtmosphere, AeroRigidBody and AeroSurface.
// Metres, seconds, +Y up, -Z nose. Fictional, assisted sport-jet model.
import {Vector3 as V, Quaternion, Euler} from 'three'
export const dt=1/120
export const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x))
const g=9.80665, mass=7650, inertia=new V(90000,118000,49500)
const zero=new V(),forward=new V(0,0,-1)
export function atmosphere(altitude, out={}) {
  const h=clamp(altitude,0,25000), t=288.15-.0065*Math.min(11000,h)
  const p=101325*(t/288.15)**(g/(287.05287*.0065))*Math.exp(-g*Math.max(0,h-11000)/(287.05287*t))
  out.rho=p/(287.05287*t)
  out.sound=Math.sqrt(1.4*287.05287*t)
  return out
}
export function liftCoefficient(alpha) {
  const t=clamp((Math.abs(alpha)-.279)/.1395), stall=t*t*(3-2*t)
  const u=4.68*alpha/1.38
  return (1-stall)*1.38*u/(1+u**6)**(1/6)+stall*1.0764*Math.sin(2*alpha)
}
const panels=[]
for(const side of [-1,1]){
  for(const [x,z,area,vertical] of [[1.82,-.85,13,false],[4.65,.24,9,false],[2.48,4.68,4,false],[2.35,4.3,3.8,true]]) {
    const normal=vertical?new V(1,0,0):new V(0,1,0)
    panels.push({r:new V(side*x,vertical?1.47:0,z),n:normal,span:new V().crossVectors(forward,normal),area,vertical})
  }
}
// The integration order matches aero_body_integrate_symplectic_euler.
export class Body {
  p=new V(); v=new V(); w=new V(); q=new Quaternion()
  force=new V(); moment=new V(); gyro=new V(); aux=new V(); dq=new Quaternion()
  pushAt(f,r){
    this.force.add(f)
    this.moment.add(this.aux.crossVectors(r,f))
  }
  integrate(h) {
    const {p,v,q,w,dq,force,moment,gyro}=this
    v.addScaledVector(force.applyQuaternion(q),h/mass)
    v.y-=g*h
    p.addScaledVector(v,h)
    gyro.crossVectors(w,this.aux.copy(w).multiply(inertia))
    w.addScaledVector(moment.sub(gyro).divide(inertia),h)
    dq.set(w.x,w.y,w.z,0).premultiply(q)
    q.set(q.x+dq.x*h*.5,q.y+dq.y*h*.5,q.z+dq.z*h*.5,q.w+dq.w*h*.5).normalize()
  }
}
export const routes=[
  {name:'雪岭海湾',type:'自由飞行',title:'ALPINE FJORD',at:[1420,1940,2260],speed:153,yaw:0,light:0,angle:.83},
  {name:'港湾新城',type:'城市巡航',title:'PORT AZURE',at:[525,560,-960],speed:128,yaw:-.52,light:1,angle:-.43},
  {name:'海岛机场',type:'跑道起飞',title:'ISLAND FIELD',at:[1160,26,7610],speed:0,yaw:0,light:2,angle:.96},
  {name:'峡湾竞速',type:'穿环计时',title:'FJORD RUN',at:[180,510,4220],speed:135,yaw:0,light:1,angle:.62},
  {name:'云杉溪谷',type:'林海低飞',title:'SPRUCE VALLEY',at:[4250,564,4750],speed:112,yaw:0,light:1,angle:.73}
]
export const gates=[[180,510,3450],[180,510,2550],[65,545,1640],[-135,570,670],[-260,575,-280],[-190,540,-1210],[30,530,-2220],[200,560,-3250]]
export const runway=(x,z)=>Math.abs(x-1160)<=59 && Math.abs(z-6200)<=1630

export class Flight extends Body {
  atm={}; wind=new V(); air=new V(); local=new V(); flow=new V(); per=new V()
  element=new V(); turn=new V(); inverse=new Quaternion(); angles=new Euler(0,0,0,'YXZ')
  constructor(readFloor,route=0){
    super()
    this.floor=readFloor
    this.reset(route)
  }
  reset(route=this.route) {
    const {at,speed,yaw}=routes[route]
    this.route=route
    this.p.fromArray(at)
    this.q.setFromEuler(this.angles.set(0,yaw,0))
    this.v.copy(forward).applyQuaternion(this.q).multiplyScalar(speed)
    this.w.set(0,0,0)
    this.speed=speed
    this.time=0; this.gate=0; this.ended=''; this.ground=!speed;this.tookOff=!!speed
    this.gear=+this.ground; this.gearMode='auto'; this.gearCmd=this.ground
    this.throttle=this.power=speed?this.trimPower():.86
    this.agl=this.p.y-this.floor(this.p.x,this.p.z)
    this.lastGateDistance=Infinity
    this.leftLift=this.rightLift=this.dragForce=0
    this.sas=true;this.airbrake=this.wheelBrake=false;this.stickPitch=this.stickRoll=0
    this.mach=0; this.bank=0; this.pitch=0; this.heading=-yaw;this.load=1
  }
  trimPower(){
    const {rho}=atmosphere(this.p.y,this.atm),dp=.5*rho*this.speed**2
    const cl=mass*g/(52*dp)
    return clamp(dp*(59.6*.023+52*cl*cl/.88/Math.PI/5.4)/37000)
  }
  setGear(mode) {
    if(mode==='up' && (this.ground||this.agl<4))return false
    this.gearMode=mode
    if(mode!=='auto')this.gearCmd=mode==='down'
    return true
  }
  // Local airflow contains omega x r. Compute a force and a moment for every panel.
  aero(alphaTrim,brake){
    const {air,flow,per,local,element,w,atm,mach}=this
    const drag=.023+.019*Math.exp(-(((mach-1.04)/.14)**2))+.029*this.gear+.074*brake
    this.leftLift=this.rightLift=this.dragForce=0
    for(const {r,n,area,span,vertical} of panels){
      local.crossVectors(w,r).add(air)
      const speed=local.length()
      if(speed<.2)continue
      flow.copy(local).addScaledVector(span,-local.dot(span))
      const alpha=Math.atan2(-flow.dot(n),-flow.z)
      const cl=liftCoefficient(alpha+(vertical?0:alphaTrim))
      const t=clamp((Math.abs(alpha)-.279)/.1395)
      const cd=drag+cl*cl/(Math.PI*.88*5.4)+1.15*Math.sin(alpha)**2*t*t*(3-2*t)
      const scale=.5*atm.rho*speed*speed*area
      per.crossVectors(span,flow).normalize()
      element.copy(per).multiplyScalar(cl*scale).addScaledVector(local,-cd*scale/speed)
      if(r.x<0)this.leftLift+=element.y
      else this.rightLift+=element.y
      this.dragForce+=element.z
      this.pushAt(element,r)
    }
  }
  step(input={},h=dt) {
    if(this.ended)return
    const {q,p,v,w,force,moment,air,turn,atm}=this
    const pitch=clamp(input.pitch||0,-1,1),roll=clamp(input.roll||0,-1,1),yaw=clamp(input.yaw||0,-1,1)
    this.time+=h
    this.throttle=clamp(this.throttle+(input.throttleRate??(input.power||0)*.41)*h)
    this.airbrake=!!(input.airbrake??input.brake)
    this.wheelBrake=!!(input.wheelBrake??input.brake)
    this.stickPitch=pitch;this.stickRoll=roll
    this.power+=(this.throttle-this.power)*(1-Math.exp(-h*2.55))
    if(this.gearMode==='auto'){
      if(this.agl>85)this.gearCmd=false
      if(this.agl<65&&(this.speed<116||runway(p.x,p.z)))this.gearCmd=true
    }
    this.gear=clamp(this.gear+(this.gearCmd?1:-1)*h/1.18)
    atmosphere(p.y,atm)
    this.inverse.copy(q).conjugate()
    air.copy(v).sub(this.wind).applyQuaternion(this.inverse)
    const speed=air.length()
    this.mach=speed/atm.sound
    force.set(0,0,-37000*this.power);moment.set(0,0,0)
    const dynamic=.5*atm.rho*speed*speed
    // SkyArc assistance: automatic trim and an angular-rate servo make a keyboard usable.
    const bankCos=Math.max(.46,Math.cos(this.bank))
    const cl=mass*g/(52*Math.max(dynamic,1100)*bankCos)
    const trim=clamp(cl/4.68,0,.192)
    this.aero(trim,+this.airbrake)
    const liftCap=clamp((speed-47)/32)
    if(this.ground){
      turn.set(0,-clamp(speed/32)*(.22*roll+.12*yaw),0)
      if(speed>77 && pitch>-.25 && ((this.sas&&this.power>.32)||pitch>.4)){
        this.ground=false;this.tookOff=true
        v.y=2.4
      }
    }
    if(!this.ground){
      const launch=this.sas&&this.route===2&&this.tookOff&&this.agl<150&&this.time<35&&this.v.y>=0
      const pitchTarget=launch?.15:0
      const pitchRate=clamp(.46*pitch+(.42+.83*(1-Math.abs(pitch)))*(pitchTarget-this.pitch),-.57,.57)
      const rollRate=clamp(-1.63*roll+.94*this.bank,-1.39,1.39)
      const yawRate=-g*Math.tan(this.bank)/Math.max(75,speed)-.15*yaw
      turn.set(pitchRate*Math.cos(this.bank)-yawRate*Math.sin(this.bank),
        pitchRate*Math.sin(this.bank)+yawRate*Math.cos(this.bank),
        rollRate-yawRate*Math.sin(this.pitch))
      // Manual mode commands body rates; releasing the stick leaves the bank in place.
      if(!this.sas)turn.set(.46*pitch,-.15*yaw,-1.63*roll)
      turn.multiplyScalar(.45+.55*liftCap)
      if(speed<70)turn.x-=.17*(1-liftCap)
    }
    // Apply a bounded corrective torque in body space. Remaining aerodynamic moments still feed back.
    turn.x=clamp(turn.x,-.56,.56); turn.y=clamp(turn.y,-.41,.41)
    moment.multiplyScalar(.07).add(turn.sub(w).multiply(inertia).multiplyScalar(8.5))
    this.load=force.y/(mass*g)
    this.integrate(h)
    const a=this.angles.setFromQuaternion(q,'YXZ')
    const bank=clamp(-a.z,-1.18,1.18)
    this.pitch=this.ground?0:clamp(a.x,-.76,.88)
    this.bank=this.ground?0:bank
    this.heading=-a.y
    q.setFromEuler(a.set(this.pitch,a.y,-this.bank))
    this.agl=p.y-this.floor(p.x,p.z)
    if(this.ground){
      const direction=air.copy(forward).applyQuaternion(q)
      const rate=Math.max(0,v.dot(direction)-h*((this.wheelBrake?9:0)+.31))
      v.copy(direction).multiplyScalar(rate)
      if(!runway(p.x,p.z))this.ended='驶离跑道'
      p.y=26; this.agl=2
    }else if(this.agl<=2&&v.y<=0 || this.agl<=.6) {
      if(runway(p.x,p.z)&&this.gear>.96&&v.y>-10&&Math.abs(this.bank)<.21&&speed<132){
        this.ground=true;this.throttle=0;p.y=26;v.y=0;this.ended='平稳着陆'
      }else this.ended=this.floor(p.x,p.z)<.1?'接触水面':'触及地面'
    }
    this.speed=v.length()
    if(Math.max(Math.abs(p.x),Math.abs(p.z))>15400)this.ended='已飞出航区'
    if(this.route===3&&!this.ended){
      const [x,y,z]=gates[this.gate]
      if(p.z<=z){
        if(Math.hypot(p.x-x,p.y-y)<128){
          if(++this.gate===gates.length)this.ended='挑战完成'
        }else this.ended='错过光环'
      }
    }
  }
}
