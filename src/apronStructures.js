import {white,alum,steel,frame,navy,glass,ink,gold,red,aqua,tau} from './apronKit.js'
import {sides} from './apronModules.js'

// A three-chord space frame. Each sloping strut meets a collar on the
// lower chord and a pair of bolted gussets on the roof's bearing rails.
function truss(k){
  const node=(j,s)=>[j*1.5-3.75,s===0?-1.38:-.11,s*.72]
  for(const s of [-1,0,1])k.pipe(node(0,s),node(5,s),s===0?.105:.127,white,10)
  for(let i=0;i<6;i++){
    const x=i*1.5-3.75
    k.pipe(node(i,-1),node(i,1),.075,alum)
    k.drum(x,-1.38,0,.15,.231,steel,10,'x')
    for(const s of sides){
      k.pipe(node(i,0),node(i,s),.062,alum)
      if(i<5)k.pipe(node(i,s),node(i+1,0),.067,white)
      k.drum(x,-.11,.72*s,.172,.14,steel,9,'x')
      k.box(x,-.031,.72*s,.37,.095,.4,frame)
      k.drum(x,-.13,.858*s,.068,.068,gold,6,'z')
    }
  }
}

function fan(k){
  const b=k.box
  b(0,.49,0,4.11,.91,4.12,steel)
  b(0,1.63,0,3.96,1.52,3.97,frame)
  b(0,2.44,0,4.21,.19,4.21,alum)
  for(const side of sides){
    for(let i=0;i<9;i++){
      b(1.987*side,.99+.158*i,0,.205,.057,3.88,alum,0,side*.33)
      b(0,.99+.158*i,1.987*side,.205,.057,3.88,steel,Math.PI/2,side*.33)
    }
    for(const x of [-1.93,0,1.93]){
      b(x,1.64,2.036*side,.16,1.52,.21,white)
      b(2.036*side,1.64,x,.21,1.52,.16,white)
    }
  }
  k.lathe('y',0,2.54,0,[[0,1.94],[.51,1.89],[.56,1.81],[.54,1.69],[.029,1.61],[.029,0]],
    [steel,white,alum,frame,ink],20)
  k.drum(0,2.74,0,.31,.34,steel,12)
  for(let i=0;i<12;i++){
    const a=i*tau/12
    const blade=(r,t,y)=>[r*Math.cos(a+t),y,r*Math.sin(a+t)]
    k.panel(blade(.24,0,2.81),blade(.23,.46,2.72),blade(1.61,.54,2.71),blade(1.58,.33,2.84),alum)
    k.pipe(blade(.092,0,3.112),blade(1.82,0,3.085),.029,frame,6)
  }
  for(let i=0;i<5;i++)k.hoop('y',0,3.145,0,.32+i*.318,.026,steel,20,5)
}

function glassBay(k){
  // Self-supporting exterior glass fin, clevis brackets and tension rods.
  for(const side of sides){
    k.pipe([0,0,side*1.92],[0,6.19,side*1.92],.074,white,9)
    k.pipe([0,0,side*1.92],[.44,3.06,0],.034,alum)
    k.pipe([0,6.19,side*1.92],[.44,3.06,0],.034,alum)
    for(const h of [.3,3.06,5.91]){
      k.drum(.18,h,side*1.92,.123,.42,frame,10,'x')
      k.drum(.41,h,side*1.92,.077,.098,alum,8,'x')
      k.pipe([0,h,side*1.92],[.31,h,side*1.4],.047,steel)
    }
  }
  k.pipe([.44,.06,0],[.44,6.16,0],.092,steel)
  for(const h of [.31,3.06,5.91])k.box(.14,h,0,.54,.15,3.91,alum)
  k.box(.1,3.04,0,.14,6.15,.22,glass)
}
function fence(k){
  k.pipe([0,0,-2.48],[0,2.55,-2.48],.066,steel)
  for(const h of [.24,2.23])k.pipe([0,h,-2.5],[0,h,2.5],.046,alum)
  for(let i=0;i<16;i++){
    const z=-2.34+i*.3125
    k.pipe([0,.19,z],[0,2.32,z],.027,frame,5)
  }
  for(const side of sides)k.pipe([0,.25,0],[0,2.19,side*2.46],.071,steel)
}
export function prepareArchitecture(m){
  m.define('spaceFrame',truss)
  m.define('airHandlingUnit',fan)
  m.define('glassFin',glassBay)
  m.define('openFence',fence)
}
export function frameSpan(m,a,b,scale=1){
  const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2]
  const run=Math.hypot(dx,dz)
  const n=Math.ceil(run/9.5)
  for(let j=0;j<n;j++){
    const f=(j+.5)/n
    m.place('spaceFrame',a[0]+dx*f,a[1]+dy*f,a[2]+dz*f,310,Math.atan2(-dz,dx),
      [Math.hypot(run,dy)/(n*7.5),scale,scale],[1,1,1],Math.atan2(dy,run))
  }
}
export function structures(m,main,fine,blocks){
  const b=main.box,f=fine.box
  // A mix of northern arched service bays, southern cantilevered sheds,
  // and a glazed passenger lounge overlooking the western short-stay ramp.
  for(let i=0;i<9;i++){
    const z=i<4?5830+76*i:6191+(i-4)*76
    const accent=[aqua,gold,navy,red,white,navy,aqua,gold,red][i]
    const office=i===4,lounge=i===1||i===7,arch=i===0||i===2||i===6
    const top=office?44:lounge?37:34
    blocks.push([969,z,15,29,arch?top+6:top+.9])
    b(968,(24+top)/2,z,28,top-24,58,office||lounge?glass:alum)
    b(968,25.13,z,29,2.16,58.5,frame)
    for(const side of sides){
      b(968,top-2,z+29.09*side,29.07,1.47,.44,accent)
      f(968,top-4.12,z+29.28*side,26,1.78,.23,glass)
    }
    if(office||lounge){
      b(969,top+.41,z,32,.89,61,white)
      b(969,top-.09,z,32.51,.44,61.33,accent)
      for(let y=26;y<top;y+=6.06){
        b(968,y,z,29.14,.41,59,alum)
        for(let j=0;j<14;j++)m.place('glassFin',982.13,y,z-26+4*j,240)
      }
      b(983.73,28.39,z,7.51,.47,23.1,white)
      for(const side of sides)for(const dz of [-8.83,-2.5,2.5,8.83])
        f(983+side*2.44,26.21,z+dz,.34,4.18,.34,steel)
      for(let j=0;j<6;j++)for(const x of [960,966])m.place('airHandlingUnit',x,top+.87,z-19+j*7.6,310)
      if(office){
        b(973,47,z,15,5.17,31,navy)
        b(973,49.69,z,17,.67,34,white)
        blocks.push([973,z,8,16,50])
      }
    }else{
      b(982.19,29.44,z,1.35,9.53,53.8,frame)
      for(let j=0;j<9;j++){
        const u=z+(j-4)*5.89
        b(982.88,29.11,u,.62,9.93,5.72,j%2?white:alum)
        b(983.23,30.81,u,.18,2.26,5.61,glass)
        f(983.37,30.77,u,.13,2.46,.2,steel)
        f(983.33,25.61,u,.16,1.31,5.66,accent)
      }
      b(983.09,34.31,z,6.36,.95,59,accent)
      const roof=(x,t)=>[x,34.76+(arch?Math.cos(t*Math.PI*.5)*5.71:(x-953)*.115),z+t*30]
      for(let j=0;j<8;j++){
        const from=j*.25-1,to=from+.25
        const a=roof(952.58,from),c=roof(985.76,from),d=roof(985.76,to),e=roof(952.58,to)
        main.panel(a,e,d,c,arch?white:j%3===0?glass:alum)
        for(const [u,v] of [[a,e],[c,d]])main.panel(u,v,[v[0],34,v[2]],[u[0],34,u[2]],arch?glass:steel)
        main.beam(c,d,.42,.52,white)
        fine.beam(a,c,.31,.33,steel)
      }
      frameSpan(m,[985.52,33.91,z-29],[985.52,33.91,z+29],.81)
    }
  }
  // Plant at the fire station, weather office and service annexes.
  for(const [x,h,z] of [[1380,39.4,6876],[1380,39.4,6947],[1344,36.71,6208],[1389,36.71,6208]]){
    for(let i=0;i<3;i++)m.place('airHandlingUnit',x,h,z+(i-1)*5.5,310,0,.82)
  }
  for(let i=0;i<150;i++)m.place('openFence',952.04,24.09,5795+i*5,215)
  for(let i=0;i<170;i++)m.place('openFence',1416.53,24.09,5288+i*10,215,0,[1,1,2])
  // A series of lattice roof girts carries the wide maintenance doors.
  frameSpan(m,[1300.56,45.81,5400],[1300.56,45.81,5540])
  for(const z of [6717,6807])frameSpan(m,[1320.48,37.29,z-39],[1320.48,37.29,z+39])
}
