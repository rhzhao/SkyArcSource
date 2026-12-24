import {tau,sides,chalk,ink,wood,tar,brass,red,glass,timber,slate,windowGlass,deck} from './quayKit.js'
import {radial,rail,chalet,gazebo,canopy,fenestration,colours,berry,copper,indigo,cream} from './quayForms.js'
import {pier} from './quayFleet.js'

function hotel(kit,ground){
  const b=kit.frame(-7430,756,4070)
  b.shadow(1,1,82,52)
  // Painted clock dials on the four faces of the campanile.
  for(let k=0;k<4;k++){
    const a=tau*k/4,[x,y,z]=b.at(0,25,-20),f=kit.frame(x,y,z,a)
    const point=(i,r,z)=>[Math.sin(tau*i/32)*r,Math.cos(tau*i/32)*r,z]
    for(let i=0;i<32;i++){
      f.face([[0,0,5.63],point(i,3.04,5.63),point(i+1,3.04,5.63)],cream)
      f.beam(point(i,3.11,5.7),point(i+1,3.11,5.7),.21,brass)
    }
    for(let i=0;i<12;i++)f.beam(point(i*32/12,2.14,5.78),point(i*32/12,2.77,5.78),.177,ink)
    f.beam([0,0,5.81],[1.3,.89,5.81],.231,berry)
    f.beam([0,0,5.86],[-1.61,1.44,5.86],.154,ink)
  }
  // Timber galleries and open roof trusses on the front elevation.
  for(const [x,w,h,d,z] of [[0,27,13,33,0],[-24,17,8,25,-5],[24,17,8,25,-5]]){
    const f=kit.frame(x-7430,756,z+4070)
    for(const k of sides){
      for(let j=0;j<=6;j++){
        const u=k*(w*.5+.42)*(j/6),v=h+w*.31-j*w*.054
        f.beam([u,v,d*.5+1.57],[u,h,d*.5+1.57],.177,chalk)
      }
      for(let j=-2;j<=2;j++){
        const u=k*w*.273,y=h+.155*w+.018,v=.167*d*j
        f.box(u,y,v,1.71,2.19,2.67,wood,timber)
        f.box(u+k*.891,y+.033,v,.14,1.7,1.93,glass,windowGlass)
        f.box(u,y+1.19,v,2.33,.26,3.09,copper,slate)
        f.box(u+k*.969,y,v,.13,1.87,.13,cream)
      }
    }
    for(let j=-2;j<=2;j++)f.box(j*w*.225,h/2,d/2+1.72,.21,h,.21,cream)
    for(let j=1;j<h/4-.4;j++)for(let i=-2;i<=2;i++)
      f.prop('flowers',w*.198*i,j*(h>9?4.33:4)+1.24,d/2+1.94,0,1.12)
    canopy(f,0,4.33,d/2+1.74,w*.68,berry)
  }
  for(const k of sides){
    const x=-7430+k*39,z=4085
    const tower=kit.frame(x,756,z)
    tower.ring(0,0,-3,6.4,15,6.4,cream,12,timber)
    tower.ring(0,0,15,7.45,16,7.45,indigo,12)
    tower.ring(0,0,16,7.67,22,2.5,copper,12,slate)
    tower.ring(0,0,22,2.5,28,.05,brass,12)
    for(let j=0;j<6;j++){
      const a=j*tau/6
      for(let h=3;h<15;h+=4.29)fenestration(tower,...radial(6.37,h,a),1.85,2.65,a)
    }
    tower.shadow(0,0,17,17)
    b.box(33.3*k,2.95,11,11.61,5.92,6.58,cream)
    b.box(33.3*k,6.17,11,12.12,.63,7.86,copper)
    for(let j=0;j<6;j++)b.prop('bench',k*4.1,.17,23+j*5.61,-k*Math.PI/2)
  }
  for(let j=0;j<=12;j++)for(const k of sides){
    const x=-7430+k*2.47,z=4098+j*10,y=ground(x,z)+.42
    const f=kit.frame(x,y,z)
    f.prop('lantern',0,0,0,-k*Math.PI/2)
    if(j<12)rail(f,[0,0,0],[0,ground(x,z+10)-y+.42,10],1.12,wood)
  }
}

function steamer(f){
  // A narrow riverboat with a curved hull, two saloons, glazed bridge,
  // open paddle boxes, paired funnels and canopy deck.
  for(const k of sides){
    const pt=(i,h,w)=>[(i-9)*2.9,h,k*w*Math.pow(1.01-((i-9)/9)**6,.57)]
    for(let i=0;i<18;i++){
      for(const [bottom,w,top,u,c] of [[-1.2,3.1,.64,4.86,berry],[.64,4.86,2.65,5.81,indigo],[2.65,5.81,3.13,5.88,cream]])
        f.face([pt(i,bottom,w),pt(i,top,u),pt(i+1,top,u),pt(i+1,bottom,w)],c)
      f.face([pt(i,3.13,0),pt(i,3.13,5.88),pt(i+1,3.13,5.88),pt(i+1,3.13,0)],wood,deck)
      f.beam(pt(i,4.35,5.65),pt(i+1,4.35,5.65),.113,cream)
      f.beam(pt(i,3.1,5.65),pt(i,4.35,5.65),.12,brass)
    }
    for(let j=0;j<2;j++){
      const y=3.17+3.64*j,w=37-j*7
      if(k>0){
        f.box(0,y+1.65,0,w,3.34,7.84-j*1.2,cream)
        f.box(0,y+3.4,0,w+3,.51,11.3-j*1.1,indigo)
      }
      for(let i=-5+j;i<=5-j;i++){
        f.box(i*3.12,y+1.98,k*(3.997-j*.6),2.44,1.83,.211,glass,windowGlass)
        f.box(i*3.12,y+1.6,k*(5.34-j*.55),.129,3.31,.138,brass)
      }
    }
    rail(f,[-15,10.51,4.84*k],[15,10.51,4.84*k],1.14,chalk)
    const z=6.38*k
    for(let i=0;i<28;i++){
      const p=(j,r,out)=>[r*Math.sin(j*tau/28),3.61+r*Math.cos(j*tau/28),z+out*k]
      f.beam(p(i,3.64,.83),p(i+1,3.64,.83),.219,red)
      f.beam(p(i,3.6,.83),p(i,0,.83),.131,berry)
      f.beam(p(i,3.67,-.66),p(i,3.67,.66),.447,wood)
      if(i>=7&&i<21)continue
      f.face([p(i,4.1,-.89),p(i,4.1,1.03),p(i+1,4.1,1.03),p(i+1,4.1,-.89)],cream)
    }
    f.ring(-4.52,k*2.31,10.51,.91,16,.99,berry,16)
    f.ring(-4.52,k*2.31,16,1.03,17.24,1.18,ink,16)
    f.ring(-4.52,k*2.31,17.24,1.19,17.24,0,ink,16)
    for(let j=-1;j<=1;j++)f.prop('lifesaver',j*7.64,8.07,4.84*k,k<0?Math.PI:0)
  }
  f.box(11,11.99,0,5.65,2.97,7.68,glass,windowGlass)
  f.box(11,13.68,0,6.21,.45,8.28,chalk)
  f.box(11,15.94,0,.204,4.89,.24,brass)
  f.face([[11,18.42,0],[11,16.7,0],[6.67,17.25,.48]],red)
  f.shadow(0,0,61,17,.43,true)
}

function boardwalk(kit){
  const f=kit.frame(-7519,740,4241)
  pier(f,0,0,103,26,false)
  pier(f,68,-10,36,5.34,false)
  for(let i=-2;i<=2;i++){
    const s=kit.frame(-7519+i*19.19,740,4239)
    chalet(s,14.7,12.26,[0,2,1,3,0][i+2],colours[i+2],i!==-1)
    s.prop('lantern',7.4,0,12)
    s.prop('bench',-3.2,0,12.91,Math.PI)
  }
  for(const k of sides){
    const x=k*38
    pier(f,x,27,6,28,true)
    const g=kit.frame(-7519+x,740,4291)
    pier(g,0,0,19,19,false)
    gazebo(g,9.42,5.66,k<0?copper:berry)
    g.prop('lifesaver',0,1.29,9.42)
  }
  pier(f,0,54.77,61,5.09,true)
  steamer(kit.frame(-7518,738,4310,.019))
  // Boardwalk pennants sag on the cables over the main parade.
  for(let i=-3;i<=3;i++){
    const x=i*15.81
    f.box(x,3.58,10,.172,7.17,.172,wood)
    if(i===3)continue
    for(let j=0;j<12;j++){
      const pt=t=>[x+t*15.81,7.07-5.28*t*(1-t),10]
      const a=pt(j/12),b=pt((j+1)/12)
      f.beam(a,b,.044,tar)
      f.face([a,b,[a[0]+.61,a[1]-1.13,10.31]],colours[(j+i+7)%7])
    }
  }
  const bath=kit.frame(-7341,740,4245,-.12)
  pier(bath,0,0,97,22,false)
  pier(bath,-67,-6,37,5.91,false)
  for(let j=-3;j<=3;j++){
    const [x,y,z]=bath.at(j*13,0,-2)
    chalet(kit.frame(x,y,z,bath.a,.73),12,12,2,colours[j+3])
    bath.prop('lantern',j*13+5.52,0,7.32)
    bath.prop('skiff',j*13,-2,16.47,.013)
    bath.prop('skiff',j*13+3.47,-2,16.47,.029)
  }
}

export function emerald(kit,ground){
  hotel(kit,ground)
  boardwalk(kit)
}
