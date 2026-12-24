import {waterLevel} from './lakebeds.js'
import {ground} from './world.js'
import {gates} from './physics.js'
let chart,roads=[]
// Bind the same world-space samples used by the streets and traffic.
// The cockpit and the full-screen chart subsequently share one raster.
export function streetChart(segments){
  roads=segments||[]
  chart=null
}
function drawStreets(c){
  c.save()
  c.lineJoin='round'
  c.lineCap='round'
  if(roads.river){
    c.beginPath()
    for(const p of roads.river)c.lineTo(256+p.x/64,256+p.z/64)
    c.strokeStyle='#2984ac';c.lineWidth=2.3;c.stroke()
  }
  for(let rank=0;rank<3;rank++){
    c.beginPath()
    for(const [x,z,u,v,kind] of roads)if(kind===rank){
      c.moveTo(256+x/64,256+z/64)
      c.lineTo(256+u/64,256+v/64)
    }
    c.strokeStyle=['#9db5b6','#d4e0d9','#f1dab0'][rank]
    c.lineWidth=[.6,.94,1.24][rank]
    c.stroke()
  }
  if(roads.express){
    c.beginPath()
    for(const p of roads.express)c.lineTo(256+p.x/64,256+p.z/64)
    c.lineWidth=2.6;c.strokeStyle='#3f4741';c.stroke()
    c.lineWidth=1.54;c.strokeStyle='#ffbb52';c.stroke()
  }
  c.restore()
}
export function compassMap(){
  if(chart)return chart
  const map=document.createElement('canvas')
  map.width=map.height=512
  const c=map.getContext('2d')
  for(let y=0;y<512;y++)for(let x=0;x<512;x++){
    const h=ground((x-256)*64,(y-256)*64)
    const lake=waterLevel((x-256)*64,(y-256)*64)
    if(lake>0&&h<lake){
      c.fillStyle=lake>900?'#58cbe9':'#1eb3a1'
      c.fillRect(x,y,1,1)
      continue
    }
    const side=ground((x-256)*64-64,(y-256)*64-64)
    c.fillStyle=h<=0?'#102d43':h<55?'#537c74':h<400?'#315d53':h<800?'#486a5d':h<1150?'#787865':h<1600?'#8f938b':'#c9d5d6'
    c.fillRect(x,y,1,1)
    if(h>0){
      c.globalAlpha=Math.min(.35,Math.abs(side-h)*.0025)
      c.fillStyle=side>h?'#020920':'#ffebc9'
      c.fillRect(x,y,1,1);c.globalAlpha=1
    }
  }
  c.fillStyle='#e5eaec';c.fillRect(273,327,2.4,51)
  if(roads.length)drawStreets(c)
  chart=map
  return map
}
export function mapView(canvas,flight,history){
  const ctx=canvas.getContext('2d'),size=1024
  canvas.width=canvas.height=size
  ctx.drawImage(compassMap(),0,0,size,size)
  ctx.fillStyle='#02132639';ctx.fillRect(0,0,size,size)
  ctx.strokeStyle='#dfefff35';ctx.lineWidth=1.3
  for(let i=0;i<=size;i+=128){
    ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,size);ctx.moveTo(0,i);ctx.lineTo(size,i);ctx.stroke()
  }
  ctx.strokeStyle='#ffcc7fbb';ctx.setLineDash([8,7]);ctx.strokeRect(31,31,962,962);ctx.setLineDash([])
  ctx.fillStyle='#f1f8ff';ctx.font='500 23px system-ui'
  ctx.fillText('↑ N',52,75)
  ctx.fillText('4 km',830,968)
  ctx.fillRect(806,979,125,4)
  ctx.save()
  ctx.shadowColor='#021323';ctx.shadowBlur=9
  ctx.font='600 27px system-ui'
  for(const [name,x,y] of [['雪岭海湾',310,471],['港湾新城',640,432],['海岛机场',570,723],['峡湾航道',326,658],['云杉溪谷',678,632],['翡翠群岛',193,724],['冰川蓝湖',701,171],['灯塔渔港',363,621]])ctx.fillText(name,x,y)
  ctx.font='600 23px system-ui'
  ctx.fillStyle='#ade8e2';ctx.fillText('镜湾风场',346,787)
  ctx.fillText('海湾大桥',418,452)
  ctx.fillStyle='#ffce85';ctx.font='600 19px system-ui'
  ctx.fillText('机场海湾线',612,591);ctx.fillText('棕榈岛',616,629);ctx.fillText('白帆港',626,519)
  ctx.fillStyle='#b5efe3';ctx.fillText('海角乐园',456,547);ctx.fillText('贴海逐浪',545,818)
  for(const [x,z] of [[-1257,7699],[2272,9734],[-2430,5721]]){
    ctx.save();ctx.translate(512+x/32,512+z/32)
    ctx.strokeStyle='#ade8e2';ctx.lineWidth=4;ctx.lineCap='round'
    for(let i=0;i<3;i++){
      ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(0,-12);ctx.stroke()
      ctx.rotate(Math.PI*2/3)
    }
    ctx.restore()
  }
  ctx.restore()
  ctx.translate(512,512)
  if(flight.route===3){
    gates.forEach(([x,,z],i)=>{
      ctx.beginPath();ctx.arc(x/32,z/32,8,0,Math.PI*2)
      ctx.lineWidth=3;ctx.strokeStyle=i<flight.gate?'#6bccab':'#fada74';ctx.stroke()
    })
  }
  ctx.beginPath()
  for(const [x,z] of history)ctx.lineTo(x/32,z/32)
  ctx.lineTo(flight.p.x/32,flight.p.z/32)
  ctx.strokeStyle='#ffc04b';ctx.lineWidth=3.2;ctx.stroke()
  ctx.translate(flight.p.x/32,flight.p.z/32);ctx.rotate(flight.heading)
  ctx.beginPath();ctx.moveTo(0,-24);ctx.lineTo(-15,17);ctx.lineTo(0,10);ctx.lineTo(15,17);ctx.closePath()
  ctx.strokeStyle='#1d2433';ctx.lineWidth=6;ctx.stroke()
  ctx.fillStyle='#ffc04b';ctx.fill()
}
