import {F} from './urbanMaterial.js'
import {metal,pearl,stone,sand,pool,wood,oxide,steel,aqua} from './urbanSkyline.js'

// The tidal basin sits 22 m below the old level of the mill race.
// A spillway and two stepped towpaths connect the two water surfaces.
export function waterworks({add:b,fine:s},blocks,ground,random,urban){
  const x=1360,z=-2478
  const r=random(194131)
  b(x+29,1,z,60,42.6,82,stone)
  // Retaining wings tie the lock back into the valley sides.
  for(const k of [-1,1]){
    for(let i=0;i<9;i++){
      const u=x-6-i*4.75,v=z+k*(41+i*6.3)
      const top=24.15-i*.83
      b(u,top-23,v,22,46,8.5,stone)
      b(u,top+.27,v,22.44,.533,8.75,sand)
      s(u-10,top+.92,v,.36,1.39,7.01,metal)
    }
    for(let i=0;i<6;i++){
      b(x+8+i*7,1,z+42*k,7.02,45.2,6.74,stone)
      b(x+8+i*7,23.84,z+42*k,7,.56,7,sand)
    }
  }
  blocks.push([x+9,z,10,41,24])
  for(const side of [-1,1]){
    b(x-14,2,z+side*37,53,43.61,6,sand)
    b(x-15,24.11,z+side*37,54,1.08,6.8,pearl)
    b(x-13,25.37,z+side*37,28,3.1,3.8,oxide,F.shingle,'box')
    for(let i=0;i<15;i++){
      const h=24-i*1.68
      b(x-40-i*4.3,h-15,z+side*37,4.41,30,6.12,stone)
      s(x-40-i*4.3,h+.23,z+side*37,4.31,.49,6.34,sand)
    }
  }
  for(let n=-3;n<=3;n++){
    b(x-4,5,z+10*n,10,34.6,9.8,steel,F.vent)
    b(x-11,10.65,z+10*n,6.2,25.8,7.91,pool,F.water,'box',0,-.34)
    b(x-7,22.24,z+10*n,12,.66,7.91,pool,F.water)
    b(x-10,10,z+10*n+5,22,31.4,2.52,stone)
    s(x-10,26.24,z+10*n+5,22.4,1.25,2.74,sand)
    for(let j=0;j<8;j++)s(x-17-r()*5,.12+r()*.21,z+10*n-4+r()*8,3+r()*6,.52+r()*.86,1+r()*3,pearl,F.water,'dome')
  }
  b(x-7,27,z,6,1.82,77,metal)
  b(x-7,28,z,6.2,.38,77,pearl)
  for(let i=-15;i<=15;i++){
    s(x-9.92,28.84,z+2.49*i,.17,1.55,.17,steel)
    if(i%6===0)s(x-9.92,29.85,z+2.49*i,.49,.52,.49,pearl,F.lamp)
  }
  s(x-9.92,29.61,z,.14,.14,76,steel)
  for(let i=0;i<2;i++){
    const w=23,d=31,h=i===0?15:9,u=x+41+30*i,v=z+79
    const y=ground(u,v)
    b(u,y+h*.5,v,w,h,d,oxide,F.brick)
    for(const k of [-1,1])b(u+k*w*.25,y+h+2.11,v,w*.565,.78,d+2,steel,F.shingle,'box',0,-k*.337)
    b(u-6,y+h+4,v-8,3.18,9.55,3.18,stone,F.brick,'taper')
    blocks.push([u,v,w*.5,d*.5,y+h+7])
  }
  // Natural spring visible between outcrops high on the eastern escarpment.
  // Rills separate around the rock shelves, narrow into the cliff fissure
  // and spread into a fan of white water below the last ledge.
  const bend=t=>-2786+12*Math.sin(t*.11)+5*Math.sin(t*.227+.48)
  for(let k=-3;k<=3;k++){
    let a
    for(let i=0;i<=48;i++){
      const t=i*(1.83+.041*k)
      const x=3805+t+Math.sin(.174*t+k)*2
      const z=bend(t)+k*(1.86+.59*Math.cos(t*.31))+.86*Math.sin(k*2+t*.3)
      const y=ground(x,z)+1.43+.43*Math.sin(.63*t+k)
      if(a){
        const dx=x-a.x,dy=y-a.y,dz=z-a.z,span=Math.hypot(dx,dz)
        const size=1.26+r()*1.93,foam=r()>.7
        b((a.x+x)*.5,(a.y+y)*.5,(a.z+z)*.5,size,.774+r()*.66,Math.hypot(span,dy)+.4,
          foam?pearl:[.21,.407,.438],F.water,'box',Math.atan2(dx,dz),0,-Math.atan2(dy,span))
        if(foam)s(x,y+.13,z,size*1.4,.89+r()*1.3,size,pearl,F.water,'dome')
      }
      a={x,y,z}
    }
  }
  for(let i=0;i<238;i++){
    const t=r()*100,u=3808+t,v=bend(t)+(i%2?1:-1)*(6+r()**2*31)
    const y=ground(u,v),w=2.35+r()**2*10
    const col=r()>.5?[.285,.27,.232]:[.39,.384,.344]
    b(u,y-w*.31,v,w*.82,w*.93,w*1.44,col,0,'taper',r()*6,r()*1.27,r()*.76)
  }
  for(let i=0;i<30;i++){
    const u=3792+14*r(),v=-2784+r()*15
    s(u,ground(u,v)+1.5,v,1.19+r()*3.47,1.16,1+r()*2,pearl,F.water,'dome')
  }
  for(const side of [-1,1]){
    for(let i=0;i<10;i++){
      const u=1220+i*10,v=-2470+side*(87+32*r())
      const h=ground(u,v)
      if(h>3)urban.push(u,h,v,6+6*r())
    }
  }
}
