import {gates} from './physics.js'

const mint='#79f1d7',amber='#ffca70',white='#edfcff',ice='#a3c7d2'
const degree=Math.PI/180
const gold='#ffb449',dark='#131e2a'

// The command moves immediately. The response comes from the simulation and
// can continue fading after the lever has crossed the 100% mark on return.
export function boostState(f){
  const command=Math.max(0,Math.min(1.2,f.throttle))
  const requested=Math.max(0,(command-1)*5)
  const level=Math.max(0,Math.min(1,f.afterburn??0))
  return {command,requested,level,active:requested>0,percent:Math.round(command*100)+'%'}
}

function words(c,x,y,value,size=24,tint=white,width=512){
  c.fillStyle=tint;c.font='600 '+size+'px Menlo,Consolas,monospace'
  c.textAlign='center';c.fillText(value,x,y,width)
}
function line(c,x,y,a,b,col=white,width=2){
  c.strokeStyle=col;c.lineWidth=width;c.beginPath();c.moveTo(x,y);c.lineTo(a,b);c.stroke()
}
function arc(c,x,y,r,col,width=2,start=0,end=Math.PI*2){
  c.strokeStyle=col;c.lineWidth=width;c.beginPath();c.arc(x,y,r,start,end);c.stroke()
}
function annunciator(c,f,boost){
  c.fillStyle='#06121a';c.fillRect(0,0,768,64)
  const brakes=f.ground?f.wheelBrake:f.airbrake
  const labels=[f.sas?'STAB':'MAN',f.gearCmd?'DOWN':'UP',brakes?'BRK':f.auto?'A/T':'NAV',boost.percent]
  for(const [i,txt] of labels.entries()){
    if(i===3&&boost.active){
      c.fillStyle=gold;c.fillRect(580,3,184,58)
      words(c,672,48,txt,46,dark)
      continue
    }
    const on=i===1&&f.gearCmd||i===2&&brakes
    c.fillStyle=on?'#443523':'#152f39';c.fillRect(192*i+4,3,184,58)
    c.fillStyle=on?amber:mint;c.fillRect(192*i+10,15,7,34)
    words(c,100+192*i,48,txt,44,on?amber:mint)
  }
}

function navigation(c,f,map){
  c.fillStyle='#102837';c.fillRect(0,0,512,352)
  c.drawImage(map,256+f.p.x/64-140,256+f.p.z/64-96,280,192,0,0,512,352)
  c.save();c.translate(256,176)
  const dx=35,dz=192*64/352
  for(let x=(-f.p.x%4000-16000)/dx;x<256;x+=4000/dx)line(c,x,-176,x,176,'#9edbe433',1.5)
  for(let y=(-f.p.z%4000-12000)/dz;y<176;y+=4000/dz)line(c,-256,y,256,y,'#9edbe433',1.5)
  c.setLineDash([7,7])
  for(const r of [71.4,142.8])arc(c,0,0,r,'#c7eff1ab',2)
  c.setLineDash([])
  // Keep the strip and gate route fixed to the chart, independent of yaw.
  const rx=(1160-f.p.x)/dx,rz=(6200-f.p.z)/dz
  if(Math.abs(rx)<256&&Math.abs(rz)<232){
    const half=1630/dz
    c.fillStyle='#092333';c.fillRect(rx-6,rz-half-1,12,2*half+2)
    c.strokeStyle=mint;c.lineWidth=2;c.strokeRect(rx-5,rz-half,10,2*half)
    c.setLineDash([6,5]);line(c,rx,rz-half,rx,rz+half,white,2);c.setLineDash([])
  }
  if(f.route===3){
    c.setLineDash([5,5])
    for(let i=1;i<gates.length;i++){
      const [x,,z]=gates[i-1],[u,,v]=gates[i]
      line(c,(x-f.p.x)/dx,(z-f.p.z)/dz,(u-f.p.x)/dx,(v-f.p.z)/dz,i<f.gate?mint:amber,2)
    }
    c.setLineDash([])
    for(const [i,[x,,z]] of gates.entries()){
      const color=i<f.gate?mint:amber
      arc(c,(x-f.p.x)/dx,(z-f.p.z)/dz,i===f.gate?10:6,color,3)
    }
  }
  for(let j=0;j<36;j++){
    const u=j*Math.PI/18,r=j%3?149:155
    line(c,143*Math.cos(u),143*Math.sin(u),r*Math.cos(u),r*Math.sin(u),white,j%3?1.5:3)
  }
  for(const side of [-1,1])words(c,side*177,7,side>0?'E':'W',21)
  c.rotate(f.heading)
  line(c,0,-20,0,-138,amber,3)
  c.beginPath();c.moveTo(-7,-148);c.lineTo(7,-148);c.lineTo(0,-136)
  c.closePath();c.fillStyle=amber;c.fill()
  c.beginPath();c.moveTo(0,-27)
  for(const [x,y] of [[4,-16],[4,-6],[22,7],[22,11],[4,7],[3,16],[10,21],[10,24],
    [0,21],[-10,24],[-10,21],[-3,16],[-4,7],[-22,11],[-22,7],[-4,-6],[-4,-16]])c.lineTo(x,y)
  c.closePath();c.strokeStyle='#031422';c.lineWidth=5;c.stroke()
  c.fillStyle=amber;c.fill();c.restore()
  c.fillStyle='#081824f2';c.fillRect(0,0,512,42);c.fillRect(0,310,512,42)
  words(c,60,30,'MAP',23);words(c,252,30,(f.mass/1000).toFixed(2)+' T',23,ice)
  words(c,416,30,'FUEL '+Math.round(f.fuelFraction*100)+'%',22,f.fuelFraction<.15?amber:mint,178)
  const goal=f.route===3?gates[f.gate]:null
  const dist=goal?Math.hypot(goal[0]-f.p.x,goal[2]-f.p.z):0
  const label=goal?'GATE '+(f.gate+1)+' / '+gates.length+'   '+Math.round(dist)+' M':
    'E '+(f.p.x/1000).toFixed(2)+'   N '+(-f.p.z/1000).toFixed(2)
  words(c,256,340,label,24,goal?amber:ice,486)
}
function attitude(c,f){
  c.save();c.translate(256,176);c.rotate(-f.bank)
  // Draw the bank scale on the moving sky independently of the pitch ladder.
  c.save()
  const pitch=f.pitch*510
  c.translate(0,pitch)
  const sky=c.createLinearGradient(0,-200,0,0)
  sky.addColorStop(0,'#114073');sky.addColorStop(1,'#5aa6d4')
  const earth=c.createLinearGradient(0,0,0,185)
  earth.addColorStop(0,'#98674a');earth.addColorStop(1,'#4a3432')
  c.fillStyle=sky;c.fillRect(-400,-1200,800,1201)
  c.fillStyle=earth;c.fillRect(-400,0,800,1200)
  for(let i=-18;i<=18;i++){
    const y=i*5*degree*510
    if(Math.abs(y+pitch)>335)continue
    const l=i===0?400:i%2?30:54
    line(c,-l,y,l,y,white,i?2.5:4)
    if(i&&!(i%2))words(c,79,y+7,-i*5,20)
    line(c,-14,y+22.25,14,y+22.25,'#e0f7ffba')
  }
  c.restore()
  arc(c,0,0,126,'#1231438c',6,-Math.PI*5/6,-Math.PI/6)
  for(const d of [-60,-45,-30,-20,-10,0,10,20,30,45,60]){
    c.save();c.rotate(d*degree)
    line(c,0,-125,0,d%30?-116:-108,white,d%30?2.5:4)
    c.restore()
  }
  c.restore()
  c.beginPath();c.moveTo(246,80);c.lineTo(266,80);c.lineTo(256,61);c.closePath()
  c.fillStyle='#ffcf59';c.fill()
  for(const side of [-1,1]){
    const x=256+side*196,n=side>0?f.p.y:f.cas,d=side>0?50:10
    c.fillStyle='#061825c7';c.fillRect(x-49,0,98,352)
    const step=Math.floor(n/d)
    for(let i=-3;i<=4;i++){
      const y=176+i*51+(n/d-step)*51
      if(y<50||y>330||side<0&&step<i)continue
      line(c,x-side*49,y,x-side*37,y,ice,3)
      if(y+25.5<338&&(side>0||step>i))line(c,x-side*49,y+25.5,x-side*42,y+25.5,ice,2)
      words(c,x+side*4,y+7,(step-i)*d,22,white,72)
    }
    c.fillStyle='#05111f';c.fillRect(x-57,143,114,66)
    c.strokeStyle='#a2dcca';c.lineWidth=2;c.strokeRect(x-56,144,112,64)
    words(c,x,190,Math.round(n),39,white,103)
    c.fillStyle='#091d2e';c.fillRect(x-49,0,98,40)
    words(c,x,28,side>0?'ALT M':'CAS KT',21,mint)
    for(const [color,w] of [['#2d2116',12],['#ffbf39',7]]){
      line(c,256+side*23,176,256+side*91,176,color,w)
      line(c,256+side*24,173,256+side*24,190,color,w)
    }
  }
  c.fillStyle='#ffbe33';c.fillRect(251,171,10,10)
  // Lateral slip is in aircraft-body radians. The cursor stays horizontal
  // as the attitude card turns beneath it.
  const slip=Math.max(-1,Math.min(1,(f.slip||0)/(12*degree)))
  c.fillStyle='#091b2add';c.fillRect(189,278,134,24)
  line(c,195,290,317,290,'#4e6a78',3)
  for(const s of [-1,1])line(c,256+12*s,282,256+12*s,298,ice,2)
  c.fillStyle=Math.abs(slip)>.8?amber:mint
  c.beginPath();c.arc(256+slip*53,290,7,0,2*Math.PI);c.fill()
  c.fillStyle='#081824ed';c.fillRect(181,0,150,45);c.fillRect(150,307,212,45)
  words(c,256,34,String((Math.round(f.heading/degree)+360)%360).padStart(3,'0')+'°',32)
  words(c,256,339,'AGL '+Math.round(f.agl)+' M',24,mint,199)
}
// Filled cells show actual boost. The small white index marks the command.
function boostTape(c,x,y,w,h,boost){
  const step=w/10,gap=step*.18
  for(let i=0;i<10;i++){
    const q=Math.min(1,boost.level*10-i),left=x+i*step
    c.fillStyle=boost.active?'#715037':'#32414a'
    c.fillRect(left,y,step-gap,h)
    if(q>0){
      c.fillStyle=i<7?gold:'#ffe392'
      c.fillRect(left,y,(step-gap)*q,h)
    }
  }
  if(boost.active){
    const u=x+(w-gap)*boost.requested
    line(c,u,y-3,u,y+h+3,white,3)
  }
}
function dial(c,x,y,r,ratio,label){
  c.save();c.translate(x,y)
  const start=Math.PI*.76,sweep=Math.PI*1.48
  for(let i=0;i<=30;i++){
    const a=start+i/30*sweep,dx=Math.cos(a),dy=Math.sin(a)
    const k=i%5?6:14
    line(c,dx*(r+8),dy*(r+8),dx*(r+k+8),dy*(r+k+8),i%5?ice:white,i%5?2:3)
  }
  const a=start+sweep*ratio
  arc(c,0,0,r,'#294a56',12,start,start+sweep)
  arc(c,0,0,r,'#59eacd',12,start,a)
  arc(c,0,0,r-10,'#274252',2,start,start+sweep)
  line(c,Math.cos(a)*(r-14),Math.sin(a)*(r-14),Math.cos(a)*(r+10),Math.sin(a)*(r+10),'#fff4bc',5)
  words(c,0,13,Math.round(ratio*100)+'%',38)
  words(c,0,r-2,label,20,ice);c.restore()
}
function engines(c,f,boost){
  c.fillStyle='#081723';c.fillRect(0,0,512,352)
  c.fillStyle='#122c3c';c.fillRect(0,0,512,48);c.fillRect(0,297,512,55)
  words(c,64,33,'ENG',25);words(c,443,33,f.sas?'STAB':'MAN',24,mint)
  const lit=boost.active||boost.level>.01
  c.fillStyle=lit?'#382719':'#0c1e2a';c.fillRect(124,4,264,40)
  words(c,166,34,'加力',26,lit?amber:ice,66)
  boostTape(c,210,15,166,18,boost)
  // Native averages for the two independent rotor speeds.
  dial(c,133,143,64,f.n1/100,'N1')
  dial(c,379,143,64,f.n2/100,'N2')
  line(c,256,59,256,282,'#304855',2)
  words(c,130,239,'EGT '+Math.round(f.egt)+' C',23,white,219)
  words(c,383,239,f.flow.toFixed(2)+' KG/S',23,mint,222)
  if(boost.active){
    c.fillStyle=gold;c.fillRect(18,243,224,45)
    words(c,130,277,'THR '+boost.percent,31,dark,212)
  }else words(c,130,277,'THR '+boost.percent,28,ice)
  words(c,381,277,f.flameout?'OFF':(f.netThrust/1000).toFixed(1)+' KN',26,f.flameout?amber:ice,224)
  const gear=f.gear<.04?'UP':f.gear>.96?'DOWN':f.gearCmd?'↓':'↑'
  const gearTint=f.gear<.04?ice:f.gear>.96?mint:amber
  words(c,148,332,'GEAR '+gear,25,gearTint,174)
  for(const [x,y] of [[37,313],[27,332],[47,332]]){
    arc(c,x,y,6,gearTint,3)
    if(f.gear>.96){c.fillStyle=gearTint;c.fill()}
  }
  words(c,381,332,f.auto?'AT '+f.holdLabel:'VS '+Math.round(f.v.y)+' M/S',23,f.auto?mint:white,225)
}

// In the independent combiner texture the top of the actual glass is y≈76.
// Keep the badge well above the fixed flight symbol and crop pitch ticks
// beneath it so it remains readable through a steep bank.
function boostBadge(c,boost,touch){
  const w=touch?230:196,h=touch?71:59
  const x=360-w/2,y=87
  c.save();c.translate(x,y)
  c.fillStyle='#081521ed';c.beginPath()
  c.moveTo(0,0);c.lineTo(w,0);c.lineTo(w,h-10)
  c.lineTo(w-10,h);c.lineTo(10,h);c.lineTo(0,h-10);c.closePath()
  c.fill();c.strokeStyle=amber;c.lineWidth=2;c.stroke()
  c.shadowBlur=0
  c.fillStyle=gold;c.fillRect(5,5,w*.30,h-23)
  const size=touch?42:33
  words(c,5+w*.15,h-27,'AB',size,dark,w*.27)
  words(c,w*.665,h-27,boost.percent,size,white,w*.59)
  boostTape(c,10,h-13,w-17,8,boost)
  c.restore()
}
function combiner(c,f,portrait,boost,touch){
  const col='#aeffec'
  c.clearRect(0,0,720,420);c.shadowColor='#022821';c.shadowBlur=3
  // Compensate for the independent overlay FOV, and project angles through
  // the same 68-degree field of view as the exterior camera.
  const focal=420*1.198/.471*Math.tan((portrait?31:32)*degree)/Math.tan(34*degree)
  c.save();c.translate(360,258);c.rotate(-f.bank)
  for(let i=-18;i<=18;i++){
    const angle=f.pitch-i*5*degree
    if(Math.abs(angle)>.147)continue
    const y=Math.tan(angle)*focal,l=i===0?213:97
    c.setLineDash(i<0?[11,7]:[])
    for(const side of [-1,1])line(c,side*37,y,side*l,y,col,2.5)
    if(i){
      c.setLineDash([])
      for(const side of [-1,1])line(c,side*l,y,side*l,y+Math.sign(i)*8,col,2.5)
      words(c,126,y+7,i*5,19,col)
    }
  }
  c.restore()
  arc(c,360,258,12,col,2.7)
  line(c,325,258,348,258,col,2.7);line(c,372,258,395,258,col,2.7)
  if(boost.active&&!f.flameout)boostBadge(c,boost,touch||portrait)
  words(c,98,170,Math.round(f.cas)+' CAS',24,col,136)
  words(c,624,170,'M '+f.mach.toFixed(2),24,col,136)
  if(f.auto)words(c,100,202,'AT '+f.holdLabel,19,col,157)
  if(f.groundFactor<.92&&!f.ground)words(c,620,202,'GND EFF',20,amber,130)
}
export function refresh(cabin,f,portrait,boost=boostState(f),touch=false){
  const [a,c,e]=cabin.displays
  annunciator(cabin.flags.c,f,boost)
  navigation(a.c,f,cabin.map)
  attitude(c.c,f)
  engines(e.c,f,boost)
  for(const screen of cabin.displays){
    const ctx=screen.c
    if(!screen.reflection){
      const glass=screen.reflection=ctx.createLinearGradient(0,-70,180,366)
      glass.addColorStop(0,'#c0ebff20');glass.addColorStop(.57,'#c0ebff08')
      glass.addColorStop(.58,'#bce7ff00');glass.addColorStop(1,'#06294011')
    }
    ctx.fillStyle=screen.reflection;ctx.fillRect(0,0,512,352)
    ctx.strokeStyle='#020d1c80';ctx.lineWidth=8;ctx.strokeRect(0,0,512,352)
  }
  combiner(cabin.hud.c,f,portrait,boost,touch)
  for(const m of [...cabin.displays,cabin.hud,cabin.flags])m.texture.needsUpdate=true
}
