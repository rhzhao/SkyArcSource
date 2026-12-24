import {white,alum,steel,frame,navy,glass,ink,gold,red,aqua,tau} from './apronKit.js'
import {sides} from './apronModules.js'

// A moulded tire and recessed split rim. Right hand side faces +X.
// Local ground plane is zero. Every hub has a ring of visible wheel nuts.
export function wheel(k,x,y,z,side,r=.46){
  const profile=[[-.45,0],[-.45,.57],[-.39,.84],[-.29,.973],[.29,.973],[.4,.86],[.44,.68],
    [.44,.55],[.37,.5],[.31,.41],[.33,.19],[.46,.16],[.46,0]]
  const tint=[frame,ink,ink,ink,ink,ink,alum,white,steel,frame,alum,steel]
  if(side<0){profile.reverse();tint.reverse()}
  k.lathe('x',x,y,z,profile.map(([u,d])=>[u*r*side,d*r]),tint,20)
  k.hoop('x',x+.438*r*side,y,z,r*.595,r*.029,white,16,5)
  for(let i=0;i<6;i++){
    const a=i*tau/6
    k.drum(x+.36*r*side,y+r*.305*Math.cos(a),z+r*.305*Math.sin(a),r*.061,.13*r,white,6,'x')
  }
  for(let i=0;i<20;i++){
    const a=i*tau/20
    for(const dir of sides){
      const tread=t=>[x+dir*t*r*.32,y+r*.97*Math.cos(a+t*.069),z+r*.97*Math.sin(a+t*.069)]
      k.beam(tread(.055),tread(1),r*.073,r*.159,[.059,.071,.082])
    }
  }
}

const models=['mobileStairs','highLoader','runwaySweeper','pushback','deIcer','ambulance','forklift','hydrantDispenser']
function supportVehicle(k,type){
  const b=k.box,fork=type===6,tow=type===3,short=fork||tow
  const len=fork?3.5:tow?5.2:type===5?5.9:8.2
  const width=fork?2.05:tow?3.05:2.56
  const cabY=tow?1.35:2.15,mid=-len/2+(short?1.34:1.06)
  const color=[white,gold,aqua,red,[.99,.51,.076],white,gold,white][type]
  b(0,.65,0,width-.39,.39,len,frame)
  b(0,.97,0,width,.49,len,color)
  b(0,.78,-len/2,.86,.12,.27,alum)
  for(const s of sides){
    b(s*(width/2-.06),.99,0,.16,.135,len+.11,navy)
    for(const end of sides){
      const lamp=end>0?red:white
      b(s*(width/2-.29),.91,end*len/2,.45,.26,.21,lamp)
      b(s*(width/2-.29),1.13,end*len/2,.45,.12,.22,gold)
      wheel(k,s*(width*.5-.09),.47,end*len*.32,s)
    }
    if(type===1||type===4||type===7)wheel(k,s*(width*.5-.09),.47,len*.32-1.12,s)
    const u=s*(width*.5-.14)
    k.pipe([u,cabY,mid-.83],[u+s*.49,cabY+.27,mid-.73],.046,steel)
    b(u+s*.49,cabY+.25,mid-.73,.29,.44,.12,frame)
    b(u+s*.49,cabY+.25,mid-.66,.24,.4,.05,alum)
    for(const side of sides)b(u,cabY,mid+side*.91,.16,1.36,.14,color)
    b(u,cabY-.44,mid,.16,.11,1.85,alum)
    b(u,cabY-.57,mid+.53,.19,.064,.28,frame)
    b(u*.93,.43,mid+.55,.47,.13,.75,steel)
    k.pipe([s*.75,cabY-.29,mid-.989],[s*.21,cabY+.26,mid-.993],.029,ink,6)
  }
  b(0,cabY,mid,width-.31,1.17,1.93,glass)
  b(0,cabY,mid-.97,.14,1.23,.14,steel)
  b(0,cabY-.77,mid,width-.17,.65,1.88,color)
  b(0,cabY+.69,mid,width-.08,.21,2.01,color)
  for(let j=0;j<4;j++)b(0,.66+j*.115,-len/2-.061,1.06,.065,.077,ink)
  k.drum(.52,cabY+.88,mid,.18,.21,frame,9)
  k.drum(.52,cabY+1.06,mid,.14,.23,gold,10)
  if(type===0){
    // Boarding stairs on hydraulic jacks, with open treads and returns.
    for(let j=0;j<17;j++){
      const h=1.22+j*.194,z=-1.58+j*.28
      b(0,h,z,1.84,.125,.31,alum)
      b(0,h+.064,z-.12,1.72,.029,.049,gold)
      if(j%2===0)for(const s of sides)k.pipe([s*.95,h,z],[s*.95,h+.97,z],.043,white)
    }
    for(const s of sides){
      for(const h of [1.12,1.65,2.2])k.pipe([s*.95,h,-1.61],[s*.95,h+3.15,2.94],.063,h>2?gold:white)
      k.pipe([s*.79,1.08,2.6],[s*.8,3.6,1.91],.115,frame)
      k.pipe([s*.79,1.1,-.63],[s*.8,3.58,1.91],.13,steel)
      b(s*.93,4.89,3.58,.11,1.04,1.41,white)
    }
    b(0,4.36,3.63,2.19,.21,1.31,steel)
  }else if(type===1){
    // Scissor lift with exposed rollers and a pallet at the rear stop.
    for(const s of sides)for(const j of sides){
      k.beam([s*.9,1.26,1+j*2.63],[s*.9,3.56,1-j*2.63],.24,.21,steel)
      k.drum(s*.93,1.26,1+j*2.63,.17,.37,frame,9,'x')
    }
    b(0,3.66,1,2.6,.2,5.8,gold)
    for(let i=0;i<16;i++)k.drum(0,3.85,-1.72+i*.36,.128,2.39,alum,9,'x')
    b(0,4.62,2.42,2.11,1.33,2.33,alum)
    for(let i=0;i<4;i++)b(0,4.62,1.61+i*.54,2.16,1.36,.08,navy)
  }else if(type===2){
    b(0,2.05,1,2.48,1.73,5.72,aqua)
    for(let i=0;i<9;i++)b(0,2.21,1.1+i*.31,2.55,1.11,.13,steel)
    k.drum(0,.51,-4.97,.47,3.49,frame,16,'x')
    for(let j=0;j<14;j++)k.hoop('x',-1.63+.25*j,.51,-4.97,.46,.041,steel,14,5)
    for(const s of sides){
      k.pipe([s*1.11,.76,-3.66],[s*1.46,.51,-4.96],.118,gold)
      k.drum(s*1.52,.23,1.58,.65,.29,ink)
      k.drum(s*1.52,.43,1.58,.51,.15,gold)
    }
  }else if(type===3){
    b(0,1.38,1.14,3.14,.58,2.96,red)
    for(let j=0;j<8;j++)b(0,1.69,.31+j*.21,1.69,.07,.106,frame)
    k.hoop('y',0,.79,3.22,.32,.089,gold)
    b(0,.73,2.78,.63,.37,.48,frame)
  }else if(type===4){
    k.drum(0,1.94,1.14,.93,5.61,alum,14,'z')
    k.drum(0,3.04,1.77,1.12,.36,frame)
    for(const s of sides){
      const x=s*.41
      k.beam([x,3.24,1.77],[x,5.49,-1.74],.28,.31,gold)
      k.beam([x,5.49,-1.74],[x,6.41,3.61],.27,.31,white)
      k.pipe([x,3.21,1.91],[x,5.53,.47],.101,steel)
    }
    b(0,6.23,3.73,1.73,.84,1.79,gold)
    b(0,7.13,3.73,1.54,1.09,1.62,glass)
    b(0,7.75,3.73,1.69,.14,1.71,white)
    k.pipe([0,6.67,4.41],[0,6.68,6.51],.089,steel)
  }else if(type===5){
    b(0,2.14,1,2.43,2,3.91,white)
    b(0,1.46,1,2.49,.24,3.99,red)
    b(0,2.32,.86,2.495,.93,.31,red)
    b(0,2.32,.86,2.499,.31,.97,red)
    b(0,2.42,2.98,2.12,.77,.1,glass)
    b(0,2.14,3.05,.1,2,.08,alum)
    b(0,3.22,0,1.86,.21,.42,[.08,.38,.87])
  }else if(fork){
    for(const s of sides){
      b(s*.74,2.18,-2.02,.22,4.11,.23,frame)
      b(s*.64,.42,-2.96,.23,.14,2.18,steel)
      k.pipe([s*.21,.68,-2.06],[s*.21,3.87,-2.06],.089,alum)
    }
    b(0,4.2,-2.02,1.73,.17,.39,frame)
    b(0,.69,-2.23,1.62,.77,.21,frame)
    b(0,1.52,1.13,2.07,.92,1.13,gold)
  }else{
    for(const s of sides){
      const x=s*.76
      k.drum(x,1.95,-.39,.54,1.21,frame,12,'x')
      for(let j=0;j<7;j++)k.hoop('x',x+s*(j-3)*.15,1.95,-.39,.57,.071,ink,16,6)
      for(const f of [-.55,.55])k.drum(x+f,1.95,-.39,.75,.083,red,16,'x')
      for(let j=0;j<4;j++)k.pipe([x,1.23,1.57+j*.51],[x,2.48,1.57+j*.51],.147,steel)
      k.pipe([x,2.49,1.2],[x,2.49,3.79],.172,alum)
    }
  }
}
export function supportFleet(modules){
  models.forEach((name,i)=>modules.define(name,k=>supportVehicle(k,i)))
  // Six crews in staging areas, independent of gate service trucks.
  const pads=[]
  for(let i=0;i<19;i++){
    const z=i<9?5808+i*36:6180+(i-9)*38
    pads.push([991,z-6],[1026,z+12])
  }
  for(const [x,z] of [[1280,5244],[1280,5260],[1280,5281],[1280,5321],[1280,5350],
    [1286,5521],[1287,5753],[1290,6116],[1285,6274],[1328,7043]])pads.push([x,z])
  pads.forEach(([x,z],i)=>{
    const name=models[i%models.length]
    modules.record('groundSupport',name,x,z)
    modules.place(name,x,24.055,z,410,i%2?Math.PI:0)
  })
}
