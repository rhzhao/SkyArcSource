import {F} from './urbanMaterial.js'
import {pearl,metal,ink,wood,green,aqua,gold,blue,oxide} from './urbanSkyline.js'

const colors=[aqua,gold,[.902,.241,.136],blue,[.31,.566,.474],[.847,.526,.29]]
const ivory=[.978,.868,.704],signs=[-1,1]
export function surfClub(parts,ground,record){
  const {add:b,fine:s,fitting:fit,closeup:close,beam,blocks}=parts
  const stats=record.surfClub={cabins:0,kayaks:0,watch:0}
  for(let i=0;i<16;i++){
    const x=1775+i*11.63,z=204+.0018*(x-1870)**2+(i%4)*1.12
    const color=colors[i%6]
    const watch=i===3||i===12
    let y=ground(x,z)
    for(const a of signs)for(const k of signs)y=Math.max(y,ground(x+4*a,z+k*4))
    y+=watch?4.67:1.37
    parts.site(x,z,.0036*(1870-x))
    b(x,y-.3,z,8.6,.67,10.24,wood,F.shingle)
    for(const a of signs)for(const k of signs){
      const u=x+a*3.53,v=z+k*4.4
      const bottom=ground(x,z)-3.45
      b(u,(bottom+y)*.5,v,.51,y-bottom,.51,metal,0,'tank')
      if(watch)beam(u,y-.3,v,u-7.06*a,y-4.57,v,.19,ivory)
    }
    b(x,y+2.1,z-.86,7.56,4.21,6.56,color,watch?F.glass:F.ribbon)
    b(x,y+4.22,z-.86,8.16,.35,7.52,ivory)
    for(const a of signs){
      b(x+a*2.02,y+5.12,z-.84,4.57,.34,7.93,i%3?pearl:blue,F.shingle,'box',0,-a*.413)
      b(x,y+5.06,z-.85+a*3.27,7.53,1.76,.22,color,0,'gable',a>0?0:Math.PI)
      fit(x+a*2.36,y+2.54,z+2.55,1.78,1.79,.33,ivory,0,'window')
      s(x+a*3.72,y+2.23,z+2.53,.26,4.55,.3,pearl)
      fit(x+a*2.96,y+.71,z+4.85,2.56,1.33,.19,pearl,0,'baluster')
      for(let k=-1;k<=1;k+=2)s(x+a*2.36+k*1.08,y+2.54,z+2.62,.39,1.82,.24,ink,F.vent)
    }
    b(x,y+1.52,z+2.52,1.86,3.06,.21,wood,F.vent)
    s(x,y+4.03,z+3.69,8.47,.22,3.23,ivory,0,'box',0,0,.18)
    for(let j=0;j<11;j++)s(x+(j-5)*.76,y+3.98,z+3.69,.41,.34,3.19,color,0,'box',0,0,.18)
    const n=Math.ceil((y-ground(x,z+11))/.278)
    for(let j=0;j<n;j++)b(x,y-.23-j*.278,z+5.26+.365*j,2.74,.46,.435,wood)
    if(watch){
      b(x+2.89,y+7.19,z-.94,.13,6.68,.13,pearl)
      b(x+4.73,y+9.48,z-.94,3.72,1.96,.13,gold)
      s(x+4.73,y+10.06,z-.94,3.74,.81,.16,oxide)
      b(x,y+5.69,z+2.62,1.17,.3,.15,pearl)
      b(x,y+5.69,z+2.62,.3,1.17,.15,pearl)
      stats.watch++
    }
    blocks.push([x,z,4.29,5.12,y+(watch?10.48:6.09),y-1.11])
    if(!watch&&i%4!==2){
      for(const a of signs){
        const u=x+a*2.54,v=z+12.27,y=ground(u,v)
        // Beached double kayaks with recessed seats, coaming and paddles.
        const hull=colors[(i+(a>0?2:1))%6]
        b(u,y+.23,v,1.31,1.42,6.87,hull,0,'dome',a*.15,0,.16)
        for(const k of signs){
          s(u+k*a*.14,y+.86-k*.16,v+k*1.04,.86,.35,1.61,ink,0,'drum',a*.15,0,.15)
          close(u+k*a*.14,y+1.04-k*.16,v+k*1.04,.57,.14,1.14,wood)
        }
        beam(u-1.19,y+1.13,v-.44,u+1.19,y+1.08,v+.53,.093,wood)
        s(u+1.16,y+1.08,v+.51,.74,.12,.24,ink,0,'box',-.39)
        stats.kayaks++
      }
    }
    if(i%3===1)parts.urban.push(x+5.03,ground(x+5.03,z-4),z-4,9.63)
    if(!watch)s(x-3.64,y+.12,z+3.83,1.35,1.76,1.37,green,0,'dome')
    stats.cabins++
    parts.close()
  }
}
