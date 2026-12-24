import {Vector3,Quaternion} from 'three'
import {solver} from './solver.js'
export const dt=1/120
export const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x))
export const routes=[
  {name:'雪岭海湾',type:'自由飞行',at:[1420,1940,2260],speed:275,yaw:0,light:0,angle:.83,throttle:.19},
  {name:'港湾新城',type:'城市巡航',at:[525,560,-960],speed:165,yaw:-.52,light:1,angle:-.43,throttle:.33},
  {name:'海岛机场',type:'跑道起飞',at:[1160,25.84,7610],speed:0,yaw:0,light:2,angle:.96,throttle:0},
  {name:'峡湾竞速',type:'穿环计时',at:[180,510,4220],speed:153,yaw:0,light:1,angle:.62,throttle:.31},
  {name:'云杉溪谷',type:'林海低飞',at:[4250,625,4750],speed:165,yaw:.165,light:1,angle:.73,throttle:.54},
  {name:'云海破音',type:'跨音速试飞',at:[-240,3630,6840],speed:291,yaw:0,light:0,angle:1.05,throttle:1},
  {name:'穿云长廊',type:'云层穿越',at:[-500,2170,-4290],speed:214,yaw:0,light:1,angle:.94,throttle:.52},
  {name:'海岛进近',type:'着陆练习',at:[1160,44,7940],speed:104,yaw:0,light:1,angle:.86,throttle:.12},
  {name:'镜湾掠海',type:'海面低飞',at:[-270,49,9030],speed:267,yaw:-.038,light:0,angle:.6,throttle:.165}
]
export const gates=[[180,510,3450],[180,510,2550],[65,545,1640],[-135,570,670],[-260,575,-280],[-190,540,-1210],[30,530,-2220],[200,560,-3250]]
export const runway=(x,z)=>Math.abs(x-1160)<=59 && Math.abs(z-6200)<=1630
const probes=[[0,-.74,0],[0,-.12,-10.1],[0,-.39,6.9],[-7.86,-.2,1.84],[7.86,-.2,1.84],[0,1.77,-3.4],[-3.15,3.28,5.8],[3.15,3.28,5.8]]
const deg=180/Math.PI
export class Flight {
  p=new Vector3();v=new Vector3();w=new Vector3();q=new Quaternion()
  inverse=new Quaternion();dq=new Quaternion();tmp=new Vector3()
  compression=new Float32Array(3)
  constructor(readFloor,route=0){
    this.floor=readFloor
    const {api,state}=solver(readFloor)
    this.api=api;this.state=state
    this.reset(route)
  }
  reset(route=this.route){
    const {at,speed,yaw,throttle}=routes[route]
    this.route=route;this.time=0;this.gate=0;this.ended=''
    this.throttle=throttle;this.ground=!speed;this.tookOff=!!speed
    this.sas=true;this.acro=false;this.activeAcro=false
    this.axisName="";this.axisArc=0;this.axisTime=-1
    this.gearCmd=this.ground||route===7;this.gearMode=this.gearCmd?'down':'up'
    this.airbrake=this.wheelBrake=false;this.touchdown=null;this.rollout=0;this.inAir=0
    this.heading=-yaw;this.bank=this.pitch=0
    this.api.reset(...at,-yaw*deg,speed/this.api.soundSpeed(at[1]),+this.ground)
    if(route===7){
      const a=this.state
      a[4]=-2.6;a[9]=Math.sin(.019);a[12]=Math.cos(.019)
      a[13]=1;a[14]=.155
      this.api.setBody()
    }
    this.read()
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
    this.p.toArray(a);this.v.toArray(a,3);this.w.toArray(a,6);this.q.normalize().toArray(a,9)
    a[13]=this.gear
    this.api.setBody()
    this.agl=this.p.y-this.floor(this.p.x,this.p.z)
  }
  read(){
    const a=this.state
    this.p.fromArray(a);this.v.fromArray(a,3);this.w.fromArray(a,6)
    this.q.fromArray(a,9).normalize()
    this.inverse.copy(this.q).conjugate()
    this.gear=a[13];this.spool=a[14];this.reheat=a[15];this.power=.8*a[14]+.2*a[15]
    this.mach=a[16];this.load=a[17];this.aoa=a[18];this.slip=a[19]
    this.dragForce=a[20];this.leftLift=a[21];this.rightLift=a[22]
    this.stickPitch=a[23];this.stickRoll=a[24];this.pedal=a[25];this.brakeRatio=a[26]
    this.compression[0]=a[28];this.compression[1]=a[29];this.compression[2]=a[30]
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
  // Explicit arcade assist, separate from the native game model. It drives
  // body rates only. Position, air loads, engine and gear stay in the solver.
  rotateFree(pitch,roll,yaw,h){
    const w=this.w,a=this.state
    const response=1-Math.exp(-h*8.2)
    w.x+=(pitch*1.55-w.x)*response
    w.y+=(-yaw*1.62-w.y)*response
    w.z+=(-roll*3.09-w.z)*response
    const rate=w.length(),half=.5*rate*h,k=rate>1e-9?Math.sin(half)/rate:h*.5
    // Count the dominant body axis, never an Euler heading wrapped at 360.
    const x=Math.abs(w.x),y=Math.abs(w.y),z=Math.abs(w.z)
    if(Math.max(x,y,z)>.05||Math.max(Math.abs(pitch),Math.abs(roll),Math.abs(yaw))>.02){
      const name=x>=y&&x>=z?'俯仰':y>=z?'偏航':'滚转'
      if(name!==this.axisName||this.time-this.axisTime>.48)this.axisArc=0
      this.axisName=name;this.axisTime=this.time
      this.axisArc+=(name==='俯仰'?w.x:name==='偏航'?-w.y:-w.z)*h*deg
    }
    this.q.multiply(this.dq.set(w.x*k,w.y*k,w.z*k,Math.cos(half))).normalize()
    w.toArray(a,6);this.q.toArray(a,9)
    this.api.setBody()
  }
  // Match FlightDemoSession: sample once per visual frame, then repeat that
  // exact command for all 120 Hz substeps, including the throttle setpoint.
  frame(controls,orbit,elapsed,carry){
    if(!(elapsed>0)||this.ended)return carry
    const delta=clamp(elapsed,1/240,.05)
    const cmd=controls.sample(delta,orbit)
    this.throttle=clamp(this.throttle+cmd.throttleRate*delta)
    carry+=delta
    while(carry+1e-10>=dt){
      this.step(cmd,dt,true)
      carry-=dt
    }
    return Math.max(0,carry)
  }
  step(input={},h=dt,hasThrottle=false){
    if(this.ended)return
    const pitch=clamp(input.pitch||0,-1,1),roll=clamp(input.roll||0,-1,1),yaw=clamp(input.yaw||0,-1,1)
    this.time+=h
    if(!hasThrottle)this.throttle=clamp(this.throttle+(input.throttleRate??((input.power||0)*.45))*h)
    this.airbrake=!!(input.airbrake??input.brake)
    this.wheelBrake=!!(input.wheelBrake??input.brake)
    if(this.gearMode==='auto'){
      if(this.agl>85)this.gearCmd=false
      if(this.agl<65&&(this.speed<135||runway(this.p.x,this.p.z)))this.gearCmd=true
    }
    const wasGround=this.ground,vy=this.v.y
    this.activeAcro=this.acro&&!wasGround&&this.agl>8
    this.api.step(pitch,roll,yaw,this.throttle,+this.airbrake,+this.wheelBrake,+this.gearCmd,+(this.sas&&!this.activeAcro),h)
    if(this.activeAcro)this.rotateFree(pitch,roll,yaw,h)
    else{this.axisName="";this.axisArc=0}
    this.read()
    this.ground=!!this.state[27]
    const {x,y,z}=this.p
    if(!Number.isFinite(x+y+z+this.speed+this.q.w)){this.ended='飞行状态异常';return}
    if(Math.max(Math.abs(x),Math.abs(z))>15400){this.ended='已飞出航区';return}
    if(this.agl<12){
      for(const xyz of probes){
        const pt=this.tmp.fromArray(xyz).applyQuaternion(this.q).add(this.p)
        const h0=this.floor(pt.x,pt.z)
        if(pt.y<=h0){this.ended=h0<.1?'接触水面':runway(x,z)?'机身触地':'触及地面';return}
      }
    }
    if(this.ground){
      if(!runway(x,z)){this.ended=this.tookOff?'触及地面':'驶离跑道';return}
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
