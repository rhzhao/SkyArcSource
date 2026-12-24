import {F} from './urbanMaterial.js'
import {pearl,sand,metal,steel,wood,aqua,blue,oxide,gold,green,ink,copper} from './urbanSkyline.js'

const tau=Math.PI*2,signs=[-1,1]
const linen=[.964,.897,.738],lagoon=[.044,.552,.588],poppy=[.923,.214,.112]
const stalls=[poppy,aqua,gold,blue,[.688,.219,.136],lagoon]
const deck=[.616,.432,.261]
const x=1508,end=459,level=6.2

// The inland end meets the promenade. Four terraced courts take up the
// grade before the boardwalk reaches open water. Keep a clear central walk.
export function seaPier(parts,ground,record,path){
  const {add:b,fine:s,fitting:fit,closeup:close,beam,blocks}=parts
  const counts=record.pier={shops:0,piers:0,arches:0,tables:0,lamps:0,shells:0}
  const start=path.reduce((p,q)=>Math.abs(p.x-x)<Math.abs(q.x-x)?p:q)
  const length=430-start.z
  counts.length=+(end+42-start.z).toFixed(2)
  const floor=z=>start.y+.27-(start.y+.27-level)*Math.max(0,Math.min(1,(z-301)/78))
  function support(u,z,y,diameter){
    const bottom=Math.min(y-1.5,ground(u,z)-.85)
    b(u,.5*(bottom+y),z,diameter,y-bottom,diameter,wood,0,'tank')
    s(u,y-1.1,z,diameter+.19,.48,diameter+.19,metal,0,'tank')
    if(bottom<0){
      s(u,.78,z,diameter+.12,1.76,diameter+.12,ink,0,'tank')
      s(u,1.81,z,diameter+.16,.21,diameter+.16,linen,0,'tank')
    }
    counts.piers++
  }
  function lamp(u,y,z){
    s(u,y+2.19,z,.176,4.5,.176,metal,0,'tank')
    s(u,y+.26,z,.47,.57,.47,aqua,0,'taper')
    b(u,y+4.42,z,.64,1.02,.64,linen,F.lamp,'flare')
    s(u,y+5.14,z,.94,.44,.94,aqua,0,'cone')
    counts.lamps++
  }
  function pot(u,y,z){
    b(u,y+.51,z,1.62,1.04,1.62,oxide,0,'flare')
    s(u,y+1.08,z,1.79,.16,1.79,sand,0,'drum')
    b(u,y+1.09,z,2.26,2.64,2.18,green,0,'dome')
    for(let i=0;i<9;i++){
      const a=i*tau/9
      s(u,y+1.63,z,.75,.85,1.43,i%2?green:[.38,.517,.084],0,'frond',a,0,-.39)
      close(u+.73*Math.sin(a),y+1.88,z+.73*Math.cos(a),.34,.53,.34,i%3?poppy:gold,0,'dome')
    }
  }
  function cafe(u,y,z,color){
    b(u,y+.98,z,1.94,.18,1.94,linen,0,'drum')
    s(u,y+.41,z,.29,.92,.29,metal,0,'tank')
    s(u,y+2.01,z,.105,4.1,.11,wood)
    b(u,y+3.61,z,4.78,1.12,4.78,color,0,'cone')
    s(u,y+3.04,z,4.75,.2,4.75,linen,0,'drum')
    for(let i=0;i<4;i++){
      const a=Math.PI*.5*i+.19,dx=Math.sin(a),dz=Math.cos(a)
      s(u+dx*1.39,y+.51,z+dz*1.39,.74,.16,.71,wood,0,'box',a)
      s(u+dx*1.71,y+.91,z+dz*1.71,.72,.86,.13,color,0,'box',a)
      for(const side of signs)close(u+dx*1.4+side*.26*dz,y+.23,z+dz*1.4-side*.26*dx,.08,.48,.49,steel,0,'box',a)
      close(u+dx*.56,y+1.155,z+dz*.56,.18,.23,.18,i%2?pearl:lagoon,0,'tank')
    }
    counts.tables++
  }
  parts.site(0,0,0)
  const steps=Math.ceil(length/5.2)
  for(let i=0;i<steps;i++){
    const a=start.z+i*length/steps,bz=a+length/steps,z=(a+bz)/2
    const h=floor(a),d=floor(bz),y=(h+d)/2,pitch=Math.atan2(h-d,bz-a)
    const span=Math.hypot(h-d,bz-a)
    b(x,y-.42,z,15.8,.84,span+.055,deck,F.shingle,'box',0,0,pitch)
    blocks.push([x,z,7.9,span*.5,y,y-1.1])
    for(const k of signs){
      const u=x+k*7.22
      b(u,y-1.04,z,.63,1.24,span+.17,wood,0,'box',0,0,pitch)
      support(u,a,h-.56,.81)
      if(h-ground(u,z)>4)beam(u,h-1,a,u,d-4.2,bz,.33,copper)
      if(z>373&&z<416||z<289){
        s(u,h+.64,a,.225,1.46,.25,pearl)
        for(const t of [.52,1.26])s(u,y+t,z,.16,.15,span+.12,t>1?aqua:linen,0,'box',0,0,pitch)
        if(i%3===2)lamp(u,h,a)
      }

    }
  }
  // Shopfronts face inward. Individual gables, striped canvas awnings,
  // working shutters and a covered arcade overlook the descending lane.
  for(const k of signs)for(let i=0;i<7;i++){
    const z=294+12*i,y=floor(z)+.26,u=x+k*13.14
    const color=stalls[(i*5+(k>0?3:0))%6],wall=i%3===1?linen:sand
    const high=5.48+3.5*((i+(k===1?1:0))%3!==0)
    const angle=-k*Math.PI/2
    b(u,y-.51,z,13.51,.96,11.83,deck,F.shingle)
    blocks.push([u,z,6.74,5.91,y,y-1])
    for(const side of signs)support(u+k*5.61,z+side*4.52,y,1.07)
    const a=u+k*1.7
    b(a,y+high*.5,z,8.74,high,10.86,wall,i%3===2?F.brick:F.deco)
    blocks.push([a,z,4.61,5.48,y+high+2.78,y])
    b(a,y+high+.11,z,9.29,.37,11.37,pearl)
    s(a,y+high+2.83,z,9.85,.24,.31,pearl)
    for(const sign of signs){
      b(a+k*sign*4.37,y+high+1.3,z,10.85,2.55,.3,color,0,'gable',angle*sign)
      b(a,y+high+1.45,z+sign*2.77,9.69,.34,6.34,i%2?aqua:copper,F.shingle,'box',0,0,.423*sign)
      s(a-k*4.46,y+high+1.24,z+sign*1.01,.16,.99,.84,ink)
      const post=u-k*5.95
      fit(post,y+2.16,z+sign*4.92,.82,4.3,.82,pearl,0,'arcade')
      b(post,y+4.31,z,.52,.62,11.22,color)
      s(post,y+2.88,z+sign*4.92,1.15,.17,1.14,gold)
      if(high>7)fit(a-k*4.51,y+6.68,z+sign*2.27,3.12,2.73,.39,linen,0,'window',angle)
    }
    b(a-k*4.39,y+2.06,z,.31,4.12,9.86,aqua,F.glass)
    b(a-k*4.61,y+.59,z,.6,1.16,10.15,color,F.brick)
    b(u-k*4.71,y+4.95,z,4.93,.34,11.61,wall,0,'box',0,-angle*.12)
    for(let j=-7;j<=7;j++){
      const v=z+j*.704
      s(u-k*5.14,y+4.47,v,4.56,.175,.709,j%2?linen:color,0,'box',0,-angle*.19)
      s(u-k*7.29,y+3.69,v,.15,.45,.68,j%2?linen:color)
      if(j%2===0)s(a-k*4.69,y+2.12,v,.18,3.74,.11,wood)
      close(a-k*4.72,y+1.36,v,.63,.32,.57,j%2?gold:oxide,0,'dome')
    }
    if(k===1&&i%2===1){
      // Swags are suspended between the eaves, clear of the public walk.
      const sag=n=>y+6.49-1.45*Math.sin(n*Math.PI/20)
      for(let j=0;j<20;j++){
        const v=x-8.66+j*.866
        beam(v,sag(j),z,v+.866,sag(j+1),z,.053,ink)
        s(v,sag(j)-.18,z,.29,.37,.29,linen,F.lamp,'tank')
        if(j%2)s(v+.41,sag(j)-.59,z,.76,1.16,.08,stalls[(j+i)%6],0,'gable',0,Math.PI)
      }
    }
    if(i%2)pot(u-k*7.21,floor(z-3),z-3)
    else lamp(u-k*7.38,floor(z),z)
    counts.shops++;counts.arches+=2
  }
  // Circular open-air music hall. The audience sits below three offset
  // timber vaults. Each roof is a ruled surface between two arched ribs.
  b(x,level-.51,end,84,1.02,84,deck,F.paver,'drum')
  for(let j=-4;j<=4;j++){
    const dz=j*8.9
    blocks.push([x,end+dz,Math.sqrt(42*42-dz*dz),4.46,level,level-1.25])
  }
  for(let i=0;i<48;i++){
    const a=tau*i/48,c=Math.cos(a),d=Math.sin(a)
    const U=r=>x+d*r,V=r=>end+c*r
    if(i%2===0){
      support(U(38),V(38),level-1,1.39)
      support(U(24),V(24),level-1,1.2)
      beam(U(38),level-1,V(38),U(24),.42,V(24),.46,wood)
    }
    if(i<=22||i>=26){
      fit(U(40.53),level+.76,V(40.53),5.36,1.48,.22,pearl,0,'baluster',a)
      if(i%4===0)lamp(U(40),level,V(40))
      if(i%4===1)pot(U(38.45),level,V(38.45))
      if(i%3===2)cafe(U(34.49),level,V(34.49),stalls[(i/3|0)%6])
    }
  }
  for(let j=0;j<3;j++){
    const front=end+3+j*10,back=front-10.72
    const arch=(t,high)=>[x+(25-j*3)*Math.cos(t),level+3+(high?23-j*3:13-j*2)*Math.sin(t)]
    b(x,level+3,front,1,1,1,linen,0,'shell'+j)
    const steps=28
    for(let i=0;i<steps;i++){
      const [u,y]=arch(Math.PI*i/steps,true),[v,h]=arch(Math.PI*(i+1)/steps,true)
      const [a,l]=arch(Math.PI*(i+.5)/steps,false),[c,r]=arch(Math.PI*(i+.5)/steps,true)
      beam(u,y,front,v,h,front,.59,wood)
      s(a,l,back,.4,.37,.48,metal)
      if(i%2===0)beam(a,l,back,c,r,front,.36,copper)
    }
    for(const k of signs){
      const u=x+k*(25-j*3)
      b(u,level+1.55,front-5.4,.91,3.39,10.88,aqua,F.glass)
      b(u,level+1.57,front,.86,3.5,.83,wood)
    }
    counts.shells++
  }
  b(x,level+4.6,end+21,25.5,9.2,.86,blue,F.curtain)
  b(x,level+.73,end+13,29.4,1.46,14.65,wood,F.shingle)
  blocks.push([x,end+7.61,24.8,15.4,level+26.5,level])
  for(let i=-8;i<=8;i++)s(x+i*1.43,level+6.37,end+20,1.12,9.07+4*Math.cos(i*.32),1.12,i%2?copper:gold,0,'tank')
  for(let j=0;j<7;j++){
    const z=end+3-j*2.29,y=level+j*.29
    b(x,y+.16,z,35,.32+j*.54,2.25,sand)
    for(const k of signs)for(let i=1;i<12;i++){
      b(x+k*(1.34+i*1.32),y+.51+j*.27,z,1.03,.54,1.22,j%3?aqua:blue)
      s(x+k*(1.34+i*1.32),y+.95+j*.27,z-.51,1.03,.79,.19,lagoon)
    }
  }
  parts.close()
}
