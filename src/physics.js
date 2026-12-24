import {pilotCommand,moveThrottle,throttleLimit,leverPosition} from './power.js'
import {waterLevel} from './lakebeds.js'
import {PitchResponse,smooth} from './response.js'
import {Vector3,Quaternion} from 'three'
import {solver} from './solver.js'
export const dt=1/120
export const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x))
// Use the Swift preset's exact 4,500 kg, not the rounded display label.
export const fuelPresets=[.25,4500/8200,1]
export const routes=[
  {name:'雪岭海湾',type:'自由飞行',at:[1420,1940,2260],speed:275,yaw:0,light:0,angle:.83,throttle:.314},
  {name:'港湾新城',type:'城市巡航',at:[525,560,-960],speed:165,yaw:-.52,light:1,angle:-.43,throttle:.33},
  {name:'海岛机场',type:'跑道起飞',at:[1160,25.84,7610],speed:0,yaw:0,light:2,angle:.96,throttle:0},
  {name:'峡湾竞速',type:'穿环计时',at:[180,510,4220],speed:153,yaw:0,light:1,angle:.62,throttle:.31},
  {name:'云杉溪谷',type:'林海低飞',at:[4250,625,4750],speed:165,yaw:.165,light:1,angle:.73,throttle:.54},
  {name:'云海破音',type:'跨音速试飞',at:[-240,3630,6840],speed:291,yaw:0,light:0,angle:1.05,throttle:1.2},
  {name:'穿云长廊',type:'云层穿越',at:[-500,2170,-4290],speed:214,yaw:0,light:1,angle:.94,throttle:.52},
  {name:'海岛进近',type:'着陆练习',at:[1160,44,7940],speed:104,yaw:0,light:1,angle:.86,throttle:.12},
  {name:'镜湾掠海',type:'海面低飞',at:[-270,49,9030],speed:267,yaw:-.038,light:0,angle:.6,throttle:.165},
  {name:'翡翠群岛',type:'高湖巡航',at:[-8500,1002,4820],speed:180,yaw:-1.36,light:1,angle:.54,throttle:.32},
  {name:'冰川蓝湖',type:'雪山巡航',at:[9630,1545,-6780],speed:164,yaw:.735,light:0,angle:-.415,throttle:.37},
  {name:'镜湾风场',type:'海岛巡航',at:[-1048,168,9460],speed:152,yaw:0,light:1,angle:.74,throttle:.27},
  {name:'掠海凝结',type:'海上试飞',at:[-460,116,10900],speed:298,yaw:0,light:1,angle:1.21,throttle:1.2},
  {name:'海湾大桥',type:'滨海航线',at:[70,320,-1450],speed:153,yaw:-.55,light:0,angle:.78,throttle:.30},
  {name:'机场海湾线',type:'跨海巡航',at:[1580,415,6920],speed:194,yaw:-.135,light:1,angle:.33,throttle:.275},
  {name:'贴海逐浪',type:'低空掠海',at:[137,8.6,9380],speed:242,yaw:0,light:1,angle:.72,throttle:.38}
]
export const gates=[[180,510,3450],[180,510,2550],[65,545,1640],[-135,570,670],[-260,575,-280],[-190,540,-1210],[30,530,-2220],[200,560,-3250]]
export const runway=(x,z)=>Math.abs(x-1160)<=59 && Math.abs(z-6200)<=1630
const probes=[[0,-.74,0],[0,-.12,-10.1],[0,-.39,6.9],[-7.86,-.2,1.84],[7.86,-.2,1.84],[0,1.77,-3.4],[-3.15,3.28,5.8],[3.15,3.28,5.8]]
const deg=180/Math.PI
export class Flight {
  p=new Vector3();v=new Vector3();w=new Vector3();q=new Quaternion()
  inverse=new Quaternion();dq=new Quaternion();tmp=new Vector3()
  pitchControl=new PitchResponse()
  previous=new Quaternion();turn=new Vector3()
  compression=new Float32Array(3)
  fuelPreset=1
  temperature=0
  assisted=true
  tanks=new Float32Array(4)
  cg=new Vector3()
  inertia=new Vector3()
  constructor(readFloor,route=0){
    this.floor=readFloor
    const {api,state}=solver(readFloor)
    this.api=api;this.state=state
    this.reset(route)
  }
  reset(route=this.route){
    const {at,speed,yaw,throttle}=routes[route]
    this.route=route;this.time=0;this.gate=0;this.ended=''
    this.throttle=throttle;this.notch=0;this.notchDir=0;this.ground=!speed;this.tookOff=!!speed
    this.sas=true;this.resetAssist();this.pitchControl.update(0,0,0,0)
    this.axisName="";this.axisArc=0;this.axisTime=-1
    this.gearCmd=this.ground||route===7;this.gearMode=this.gearCmd?'down':'up'
    this.airbrake=this.wheelBrake=false;this.touchdown=null;this.rollout=0;this.inAir=0
    this.heading=-yaw;this.bank=this.pitch=0
    this.api.launch(...at,-yaw*deg,speed,+this.ground,fuelPresets[this.fuelPreset],this.temperature)
    if(route===7){
      const a=this.state
      a[4]=-2.6;a[9]=Math.sin(.019);a[12]=Math.cos(.019)
      a[13]=1;a[14]=.155
      this.api.setBody()
    }
    this.read()
  }
  setTemperature(offset){
    if(!Number.isFinite(offset)||offset < -15||offset > 20)return false
    this.temperature=offset
    this.api.setTemperature(offset)
    return true
  }
  setFuel(preset){
    if(!Number.isInteger(preset)||preset<0||preset>=fuelPresets.length)return false
    this.fuelPreset=preset
    this.api.fuelLoad(fuelPresets[preset])
    // No extra tick or position reset. The next RK4 step refreshes the
    // forces and G limit. Mass/CG and tank gauges change immediately.
    this.readFuel()
    return true
  }
  setAuto(enabled){
    if(enabled&&(this.ground||this.flameout||this.starved||this.ended))return false
    this.api.speedHold(+enabled)
    this.auto=Boolean(this.state[63])
    this.casTarget=this.state[64];this.machTarget=this.state[65]
    this.notch=0
    return true
  }
  setThrottle(value){
    if(this.auto)this.setAuto(false)
    this.throttle=clamp(value,0,throttleLimit)
    this.notch=0
  }
  toggleAfterburn(){
    if(this.auto)this.setAuto(false)
    this.throttle=this.throttle>1?1:throttleLimit
    this.notch=0
  }
  setGear(mode){
    if(mode==='up'&&(this.ground||this.agl<4))return false
    this.gearMode=mode
    if(mode!=='auto')this.gearCmd=mode==='down'
    return true
  }
  // Set an initial condition for replay, independent of primitive struct layout.
  setPose(){
    const a=this.state
    this.resetAssist()
    this.p.toArray(a);this.v.toArray(a,3);this.w.toArray(a,6);this.q.normalize().toArray(a,9)
    a[13]=this.gear
    this.api.setBody()
    this.agl=this.p.y-this.floor(this.p.x,this.p.z)
  }
  readFuel(){
    const a=this.state
    this.fuelKg=a[54];this.capacity=a[55];this.mass=a[56]
    this.fuelFraction=this.fuelKg/this.capacity
    this.starved=!!a[60]
    for(let k=0;k<4;k++)this.tanks[k]=a[66+k]
    this.cg.fromArray(a,70);this.inertia.fromArray(a,73)
  }
  get holdMach(){return this.machTarget>=.90||this.mach>=.92}
  get holdLabel(){return this.holdMach?'M '+this.machTarget.toFixed(2):Math.round(this.casTarget)+' KT'}
  read(){
    const a=this.state
    this.p.fromArray(a);this.v.fromArray(a,3);this.w.fromArray(a,6)
    this.q.fromArray(a,9).normalize()
    this.inverse.copy(this.q).conjugate()
    this.gear=a[13];this.spool=a[14];this.afterburn=this.reheat=a[15];this.power=.8*a[14]+.2*a[15]
    this.mach=a[16];this.load=a[17];this.aoa=a[18];this.slip=a[19]
    this.dragForce=a[20];this.leftLift=a[21];this.rightLift=a[22]
    this.stickPitch=a[23];this.stickRoll=a[24];this.pedal=a[25];this.brakeRatio=a[26]
    this.compression[0]=a[28];this.compression[1]=a[29];this.compression[2]=a[30]
    this.cas=a[43];this.eas=a[44];this.groundFactor=a[45];this.limitG=a[46]
    this.pla=a[47];this.n1=a[48];this.n2=a[49];this.egt=a[50]
    this.netThrust=a[35];this.grossThrust=a[51];this.ramDrag=a[52];this.flow=a[53]
    this.specificPower=a[57];this.thrustWeight=a[58];this.flameout=!!a[59]
    this.density=a[61];this.qBar=a[62]
    this.auto=!!a[63];this.casTarget=a[64];this.machTarget=a[65]
    this.readFuel()
    this.speed=this.v.length()
    this.agl=this.p.y-this.floor(this.p.x,this.p.z)
    // Euler angles are readouts only. Never feed them back into the integrator.
    const {x,y,z,w}=this.q
    const fx=-2*(x*z+y*w),fy=2*(x*w-y*z),fz=2*(x*x+y*y)-1
    this.pitch=Math.asin(clamp(fy,-1,1))
    if(fx*fx+fz*fz>1e-8){
      this.heading=Math.atan2(fx,-fz)
      this.bank=Math.atan2(-2*(x*y+z*w),1-2*(x*x+z*z))
    }
  }
  resetAssist(){
    this.turn.setScalar(0);this.pitchHeld=this.pedalHeld=0
    this.pitchSign=this.pedalSign=0
    this.extraG=0
  }
  // Add curvature only at the outer travel. Rotate the solved velocity
  // and attitude together: same airspeed, angle of attack and sideslip.
  // Keep the solver's angular velocities separate so its damping does
  // not try to fight a second set of controls.
  extendTurn(targetX,yaw,h,liftOff){
    const a=this.state,turn=this.turn
    this.extraG=0
    if(!this.assisted||!liftOff||a[27]){this.resetAssist();return 0}
    const pedal=smooth(.78,1,Math.abs(yaw))
    if(!targetX&&!pedal&&turn.lengthSq()===0){this.pitchHeld=this.pedalHeld=0;return 0}
    // A brief pull or pedal tap stays close to the simulation. Blend in
    // continuous-rotation assistance only on a sustained outer-stick hold.
    if(this.pitchSign!==Math.sign(targetX))this.pitchHeld=0
    if(this.pedalSign!==Math.sign(yaw)||!pedal)this.pedalHeld=0
    this.pitchSign=Math.sign(targetX);this.pedalSign=Math.sign(yaw)
    this.pitchHeld=targetX?Math.min(2,this.pitchHeld+h):0
    this.pedalHeld=pedal?Math.min(2,this.pedalHeld+h):0
    const response=1-Math.exp(-h*8)
    const weight=clamp(this.limitG/9)
    targetX*=weight*smooth(.18,1.52,this.pitchHeld)
    const targetY=-pedal*yaw*.84*weight*smooth(.18,1.52,this.pedalHeld)
    // Bound diagonal gestures as a vector instead of clipping either axis.
    const magnitude=Math.max(1,Math.hypot(targetX,targetY))
    turn.x+=(targetX/magnitude-turn.x)*response
    turn.y+=(targetY/magnitude-turn.y)*response
    if(!targetX&&Math.abs(turn.x)<.0001)turn.x=0
    if(!pedal&&Math.abs(turn.y)<.0001)turn.y=0
    const t=turn.length(),half=.5*h*liftOff*t
    if(t===0)return 0
    const k=Math.sin(half)/t
    const q=this.q.fromArray(a,9).normalize()
    const correction=this.dq.set(turn.x*k,turn.y*k,0,Math.cos(half))
    this.tmp.fromArray(a,3).applyQuaternion(this.inverse.copy(q).conjugate())
    q.multiply(correction).normalize().toArray(a,9)
    // Body-normal acceleration added by the game rotation is not a
    // measured airframe load. Keep its readout separate from the C data.
    // correction.z is zero. Compute only the Y component of Δv in body space.
    this.extraG=2*correction.x*(correction.y*this.tmp.x
      -correction.x*this.tmp.y-correction.w*this.tmp.z)/(9.80665*h)
    this.tmp.applyQuaternion(q).toArray(a,3)
    this.api.setMotion()
    return liftOff
  }
  // Actual incremental rotation in body space, independent of compass wrap.
  recordRotation(pitch,roll,yaw){
    const d=this.dq.copy(this.previous).conjugate().multiply(this.q)
    const x=Math.abs(d.x),y=Math.abs(d.y),z=Math.abs(d.z)
    const name=x>=y&&x>=z?'俯仰':y>=z?'偏航':'滚转'
    const amount=name==='俯仰'?d.x:name==='偏航'?-d.y:-d.z
    const stick=name==='俯仰'?pitch:name==='偏航'?yaw:roll
    const coasting=name===this.axisName&&this.time-this.axisTime<.1&&Math.abs(amount)>.0005
    if(this.ground||Math.abs(stick)<.02&&!coasting)return
    if(this.axisName!==name||this.time-this.axisTime>.48)this.axisArc=0
    this.axisName=name;this.axisTime=this.time
    this.axisArc+=2*Math.atan2(amount,d.w)*deg
  }
  // Sample hardware once in main, but advance axis smoothing, the throttle
  // notch and stick hold at the same 120 Hz as the flight solver.
  frame(controls,orbit,elapsed,carry=0){
    if(!(elapsed>0)||this.ended)return carry
    carry+=Math.min(elapsed,.05)
    while(carry+1e-10>=dt){
      this.step(controls.sample(dt,orbit))
      carry-=dt
      if(this.ended)return 0
    }
    return Math.max(0,carry)
  }
  step(input={},h=dt){
    if(this.ended)return
    const pitch=clamp(input.pitch||0,-1,1),roll=clamp(input.roll||0,-1,1),yaw=clamp(input.yaw||0,-1,1)
    this.time+=h
    const rate=input.throttleRate??((input.power||0)*.45)
    if(rate&&this.auto)this.setAuto(false)
    moveThrottle(this,rate,h)
    this.airbrake=!!(input.airbrake??input.brake)
    this.wheelBrake=!!(input.wheelBrake??input.brake)
    if(this.gearMode==='auto'){
      if(this.agl>85)this.gearCmd=false
      if(this.agl<65&&(this.speed<135||runway(this.p.x,this.p.z)))this.gearCmd=true
    }
    const wasGround=this.ground,vy=this.v.y
    this.previous.copy(this.q)
    // Preserve original runway rotation and flare, even during gear movement.
    const near=8+52*this.gear
    const airborne=wasGround||!this.assisted?0:smooth(near,near+24,this.agl)
    // This game's ambient wind is zero. The solver and rendering share TAS.
    this.pitchControl.update(pitch,this.speed,pitch&&airborne?this.api.density(this.p.y):0,airborne,this.sas)
    this.api.step(this.pitchControl.command,roll,yaw,pilotCommand(this.throttle),+this.airbrake,+this.wheelBrake,+this.gearCmd,+this.sas,h,+this.assisted)
    const scale=this.extendTurn(this.pitchControl.extra,yaw,h,airborne)
    this.read()
    this.ground=!!this.state[27]
    if(this.auto){
      this.throttle=leverPosition(this.pla)
      if(this.ground||this.starved||this.flameout)this.setAuto(false)
    }
    this.w.addScaledVector(this.turn,scale)
    this.recordRotation(pitch,roll,yaw)
    const {x,y,z}=this.p
    if(!Number.isFinite(x+y+z+this.speed+this.q.w)){this.ended='飞行状态异常';return}
    if(Math.max(Math.abs(x),Math.abs(z))>15400){this.ended='已飞出航区';return}
    if(this.agl<12){
      for(const xyz of probes){
        const pt=this.tmp.fromArray(xyz).applyQuaternion(this.q).add(this.p)
        const h0=this.floor(pt.x,pt.z)
        if(pt.y<=h0){this.ended=h0<=waterLevel(pt.x,pt.z)+.001?'接触水面':runway(x,z)?'机身触地':'触及地面';return}
      }
    }
    if(this.ground){
      if(!runway(x,z)){this.ended=this.floor(x,z)<=waterLevel(x,z)+.001?'接触水面':this.tookOff?'触及地面':'驶离跑道';return}
      if(!wasGround&&this.tookOff){
        if(this.gear<.96||Math.abs(this.bank)>.22||vy< -7.6){
          this.ended='重着陆';return
        }
        if(!this.touchdown||this.inAir>.5)this.touchdown={vs:vy,time:this.time,speed:this.speed}
      }
      this.inAir=0
      if(this.touchdown){
        this.rollout+=h
        if(this.speed<1.5&&this.rollout>1)this.ended='平稳着陆'
      }
    }else{
      this.inAir+=h
      if(this.agl>3)this.tookOff=true
      if(this.inAir>.5){this.touchdown=null;this.rollout=0}
    }
    if(this.route===3){
      const [gx,gy,gz]=gates[this.gate]
      if(z<=gz){
        if(Math.hypot(x-gx,y-gy)<128){
          if(++this.gate===gates.length)this.ended='挑战完成'
        }else this.ended='错过光环'
      }
    }
  }
}
