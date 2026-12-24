import {gates} from './physics.js'

const mint='#79f1d7',amber='#ffca70',white='#edfcff',ice='#a3c7d2'
const degree=Math.PI/180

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
function annunciator(c,f){
  c.fillStyle='#06121a';c.fillRect(0,0,768,64)
  const brakes=f.ground?f.wheelBrake:f.airbrake
  const labels=[f.sas?'STAB':'MAN',f.gearCmd?'DOWN':'UP',brakes?'BRK':'NAV',Math.round(f.throttle*100)+'%']
  for(const [i,txt] of labels.entries()){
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
  if(f.route===3){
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
  line(c,0,-15,0,-143,amber,3)
  c.beginPath();c.moveTo(0,-25);c.lineTo(-15,17);c.lineTo(0,10);c.lineTo(15,17);c.closePath()
  c.strokeStyle='#031422';c.lineWidth=5;c.stroke()
  c.fillStyle=amber;c.fill();c.restore()
  c.fillStyle='#081824f2';c.fillRect(0,0,512,42);c.fillRect(0,310,512,42)
  words(c,69,30,'MAP',25);words(c,256,30,'N ↑',23,mint);words(c,449,30,'5 KM',22,ice)
  words(c,256,340,'E '+(f.p.x/1000).toFixed(2)+'   N '+(-f.p.z/1000).toFixed(2),24,ice)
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
  for(const d of [-60,-45,-30,-20,-10,0,10,20,30,45,60]){
    c.save();c.rotate(d*degree)
    line(c,0,-125,0,d%30?-116:-108,white,d%30?2.5:4)
    c.restore()
  }
  c.restore()
  c.beginPath();c.moveTo(246,80);c.lineTo(266,80);c.lineTo(256,61);c.closePath()
  c.fillStyle='#ffcf59';c.fill()
  for(const side of [-1,1]){
    const x=256+side*196,n=side>0?f.p.y:f.speed*3.6,d=side>0?50:10
    c.fillStyle='#061825c7';c.fillRect(x-49,0,98,352)
    const step=Math.floor(n/d)
    for(let i=-3;i<=4;i++){
      const y=176+i*51+(n/d-step)*51
      if(y<50||y>330||side<0&&step<i)continue
      line(c,x-side*49,y,x-side*37,y,ice,3)
      words(c,x+side*4,y+7,(step-i)*d,21,white,72)
    }
    c.fillStyle='#05111f';c.fillRect(x-57,143,114,66)
    c.strokeStyle='#a2dcca';c.lineWidth=2;c.strokeRect(x-56,144,112,64)
    words(c,x,190,Math.round(n),39,white,103)
    c.fillStyle='#091d2e';c.fillRect(x-49,0,98,40)
    words(c,x,28,side>0?'ALT M':'KM/H',21,mint)
    for(const [color,w] of [['#2d2116',12],['#ffbf39',7]]){
      line(c,256+side*23,176,256+side*91,176,color,w)
      line(c,256+side*24,173,256+side*24,190,color,w)
    }
  }
  c.fillStyle='#ffbe33';c.fillRect(251,171,10,10)
  c.fillStyle='#081824ed';c.fillRect(181,0,150,45);c.fillRect(150,307,212,45)
  words(c,256,34,String((Math.round(f.heading/degree)+360)%360).padStart(3,'0')+'°',32)
  words(c,256,339,'AGL '+Math.round(f.agl)+' M',24,mint,199)
}
function dial(c,x,y,r,ratio,label){
  c.save();c.translate(x,y)
  for(let i=0;i<=30;i++){
    const a=Math.PI*(.76+i/30*1.48),dx=Math.cos(a),dy=Math.sin(a)
    const k=i%5?6:14
    line(c,dx*(r+8),dy*(r+8),dx*(r+k+8),dy*(r+k+8),i>25?amber:ice,i%5?2:3)
  }
  const a=Math.PI*(.76+1.48*ratio)
  arc(c,0,0,r,'#294a56',12,Math.PI*.76,Math.PI*2.24)
  arc(c,0,0,r,'#59eacd',12,Math.PI*.76,a)
  line(c,Math.cos(a)*(r-16),Math.sin(a)*(r-16),Math.cos(a)*(r+10),Math.sin(a)*(r+10),'#fff4bc',5)
  words(c,0,13,Math.round(ratio*100)+'%',38)
  words(c,0,r-2,label,20,ice);c.restore()
}
function engines(c,f){
  c.fillStyle='#081723';c.fillRect(0,0,512,352)
  c.fillStyle='#122c3c';c.fillRect(0,0,512,43);c.fillRect(0,295,512,57)
  words(c,106,30,'ENG  1 + 2',23);words(c,420,30,f.sas?'STAB':'MANUAL',23,mint)
  for(let i of [0,1])dial(c,133+246*i,154,78,f.power,'PWR '+(i+1))
  line(c,256,57,256,278,'#304855',2)
  words(c,130,275,'THR '+Math.round(f.throttle*100)+'%',25,ice)
  words(c,381,275,'M '+f.mach.toFixed(2),25,ice)
  words(c,128,332,'GEAR '+(f.gear<.04?'UP':f.gear>.96?'DOWN':' ...'),25,f.gear>.04?amber:mint)
  words(c,381,332,'VS '+Math.round(f.v.y)+' M/S',23,white,225)
}

function combiner(c,f,portrait){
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
}
export function refresh(cabin,f,portrait){
  const [a,c,e]=cabin.displays
  annunciator(cabin.flags.c,f)
  navigation(a.c,f,cabin.map)
  attitude(c.c,f)
  engines(e.c,f)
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
  combiner(cabin.hud.c,f,portrait)
  for(const m of [...cabin.displays,cabin.hud,cabin.flags])m.texture.needsUpdate=true
}
