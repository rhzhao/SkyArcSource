import {sides,chalk,ink,iron,wood,tar,brass,red,glass,lamp,windowGlass,luminous,deck} from './quayKit.js'
import {cabin} from './quayVillage.js'

const oceanBlue=[.07,.29,.5],teal=[.073,.54,.509],orange=[1,.39,.06]
const hulls=[red,oceanBlue,teal,chalk,brass,ink]
const weathered=[.619,.477,.336]

// Loft the sides from the keel to the sheer. Cross-sections rake outwards
// above the waterline. The raised bow tapers to the stem at +Z.
const stations=[[-11,3.02,2.58],[-7,3.61,2.25],[-2,3.76,2.29],[4,3.71,2.54],
  [8,2.87,3.09],[11.3,1.57,3.84],[13,.047,4.01]]
function hull(f,c){
  const sections=stations.map(([z,w,y])=>{
    const rake=.104*Math.max(z,0)
    return [-1,1].map(s=>[[w*s*.66,-1.49,z-rake],[w*s*.824,.42,z-rake*.7],
      [w*s*.95,y-.61,z-rake*.26],[w*s*.974,y-.39,z-rake*.18],[w*s,y,z]])
  })
  for(let i=1;i<sections.length;i++){
    const a=sections[i-1],b=sections[i]
    for(const k of [0,1]){
      const p=a[k],q=b[k]
      for(let j=0;j<4;j++)f.face([p[j],p[j+1],q[j+1],q[j]],[ink,c,chalk,c][j])
      f.beam(p[4],q[4],.247,ink)
    }
    f.face([a[0][4],a[1][4],b[1][4],b[0][4]],weathered)
  }
  const [l,r]=sections[0]
  for(let j=0;j<4;j++)f.face([l[j],r[j],r[j+1],l[j+1]],[ink,c,chalk,c][j])
  for(const k of sides)f.prop('deckRig',k*3.71,2.29,-1.08,k<0?Math.PI:0)
  f.shadow(0,1,15,34,.61,true)
}
function trawler(f,color,rand){
  const c=hulls[color]
  hull(f,c)
  const aft=color%2===0,bridge=aft?-3.67:2.49
  f.box(0,3.46,bridge,5.83,2.68,7.43,chalk)
  f.box(0,4.84,bridge,6.29,.42,7.94,c)
  f.box(0,6,bridge,5.47,2.09,5.57,glass,windowGlass)
  f.box(0,7.21,bridge,6.36,.48,6.36,chalk)
  f.box(0,7.58,bridge,5.76,.31,5.83,c)
  for(const s of sides){
    for(let i=-1;i<=1;i++){
      f.box(s*2.775,6,bridge+i*2.57,.21,2.16,.205,chalk)
      f.box(i*1.29,6,bridge+s*2.79,.147,2.12,.219,chalk)
      f.box(s*2.945,3.64,bridge+i*1.73,.159,.99,1.207,glass,windowGlass)
    }
    f.box(2.87*s,7.69,bridge+.3,.52,.45,.68,s===1?teal:red,luminous)
    for(let j=-1;j<=1;j++){
      f.box(3.64*s,1.96,j*4,.41,1.645,.67,ink)
      f.box(3.64*s,2.26,j*4,.51,.26,.78,chalk)
    }
  }
  for(const k of sides)f.prop('lifesaver',k*2.99,4.02,bridge+2.63,k*Math.PI/2,.82)
  // A crossed signal mast, radar, shrouds and two deck booms.
  const mast=aft?2.11:-3.42
  f.box(0,8.33,mast,.34,11.89,.37,iron)
  f.box(0,12.47,mast,5.2,.181,.214,chalk)
  f.box(0,14.24,mast,.54,.36,.56,lamp,luminous)
  f.face([[.1,13.91,mast],[.1,12.84,mast],[3.9,13.27,mast-.36]],orange)
  f.box(0,8.14,bridge,.53,.87,.56,iron)
  f.box(0,8.68,bridge,2.53,.419,.45,chalk)
  f.box(-1.68,8,bridge-1,.7,2.21,.83,ink)
  f.box(-1.68,8.48,bridge-1,.74,.54,.86,brass)
  for(const s of sides){
    const tip=[s*3.91,8.4,aft?7:-9]
    f.beam([0,4.45,mast],tip,.226,brass)
    f.beam([0,13.55,mast],tip,.085,ink)
    f.beam([0,12.48,mast],[s*3.39,2.47,mast],.076,iron)
    f.beam(tip,[tip[0],5.38,tip[2]],.066,ink)
    for(let i=0;i<2;i++){
      const z=aft?5.21+i*1.52:-5.95-i*1.7
      f.box(1.44*s,aft?3.39:2.86,z,1.47,1.16,1.49,rand()<.49?orange:teal)
    }
  }
  f.beam([0,13.92,mast],[0,4,12.89],.065,iron)
}
function launch(f,color){
  hull(f,hulls[color])
  f.box(0,3.27,-.27,5.7,2.38,9.92,chalk)
  f.box(0,5.56,-1.32,5.142,2.37,5.7,glass,windowGlass)
  f.box(0,6.87,-1.32,5.84,.5,6.78,chalk)
  for(const s of sides)for(const t of sides)
    f.box(s*2.42,5.51,-1.32+t*2.83,.261,2.31,.34,chalk)
  f.box(0,8.29,-2.39,.156,3.13,.21,ink)
}

// Walkable timber landing, submerged piles, stringers, caps and bitts.
export function pier(f,x,z,w,d,bollards){
  f.box(x,-.47,z,w,.94,d,weathered,deck)
  if(bollards){
    f.prop('lifesaver',x,1.27,z+d/2)
    f.box(x,.76,z+d/2-.23,.221,2.45,.22,wood)
    f.prop('lantern',x-1.1,0,z+d/2-1.17,0,.902)
  }
  f.shadow(x+1,z+1,w+12,d+12,.58,true)
  const nx=Math.ceil(w/7),nz=Math.ceil(d/7)
  for(const side of sides){
    f.box(x,-.95,z+side*(d/2-.32),w,.93,.61,tar)
    f.box(x+side*(w/2-.32),-.94,z,.61,.89,d,tar)
    for(let i=0;i<=nx;i++){
      const a=x+(i/nx-.5)*(w-.75),b=z+side*(d/2-.38)
      f.box(a,-2.76,b,.74,6.79,.74,tar)
      f.box(a,.68,b,.81,.25,.828,whiteCap)
      if(i&&side===1)f.beam([a,-3.7,b],[a-(w-.75)/nx,-1.09,b],.462,wood)
    }
    for(let j=1;j<nz;j++){
      const a=x+side*(w/2-.34),b=z+(j/nz-.5)*(d-.75)
      f.box(a,-2.76,b,.71,6.78,.71,tar)
      if(bollards){
        f.box(a,.68,b,.81,.263,.828,whiteCap)
        f.box(a+side*.46,-1.91,b,.56,2.83,1.16,ink)
      }
    }
  }
}
const whiteCap=[.853,.789,.67]
function crates(f,x,z,i){
  const c=[orange,wood,teal,red][i%4]
  f.box(x,.697,z,1.86,1.396,1.68,c)
  f.box(x,1.275,z,1.94,.176,1.772,tar)
  for(const s of sides)f.box(x+s*.676,.694,z,.125,1.427,1.774,brass)
}
function derrick(f,x,z){
  f.box(x,.628,z,3.39,1.25,3.53,ink)
  f.box(x,4.13,z,1.34,7.89,1.38,brass)
  f.box(x,7.24,z,3.414,1.14,4.56,ink)
  f.box(x,8.82,z-.57,2.78,2.52,3.12,glass,windowGlass)
  f.box(x,10.21,z-.57,3.096,.35,3.46,brass)
  for(const s of sides){
    f.beam([x+s*1.41,7.46,z+1],[x+s*.42,13.72,z+11.6],.563,brass)
    f.beam([x+s*1.41,7.46,z-2],[x,15.2,z-.2],.323,iron)
  }
  f.beam([x,15.2,z-.2],[x,13.79,z+11.6],.124,iron)
  f.beam([x,13.79,z+11.6],[x,5.45,z+11.6],.143,iron)
  f.box(x,5.2,z+11.6,.81,.99,.74,orange)
}

export function harbourFleet(kit,ground,rand){
  const yards=[
    [-1481,3793,.106,89,0],[-1366,3772,.307,86,1],
    [-1242,3691,.17,74,2],[-1124,3719,-.097,66,3]
  ]
  for(const [x,z,a,w,id] of yards){
    const f=kit.frame(x,4.16,z,a)
    pier(f,0,0,w,26,false)
    // Carry both ramps inland until the first full step into the hillside.
    for(const side of sides){
      const anchor=side*w*.274
      let back=-13
      while(back>-82){
        const [u,,v]=f.at(anchor,0,back)
        if(ground(u,v)>4.46)break
        back--
      }
      if(back<-14)pier(f,anchor,(back-13)/2,5.97,-back-13,false)
    }
    const count=id<2?4:3
    for(let i=0;i<count;i++){
      const span=(w-5)/count,u=(i+.5-count*.5)*span
      const [sx,sy,sz]=f.at(u,0,-2.51+rand()*1.31)
      cabin(kit.frame(sx,sy,sz,a),span-3.85,14.61,8.12+rand()*4.07,[0,3,1,0,6,2,1][(i+id*3)%7],rand,true)
      for(let n=0;n<=i%3;n++)crates(f,u-span*.34+n*2.01,8.62,id+n)
    }
    for(const s of sides){
      const finger=s*(w/2-8.7),len=36+rand()*23
      pier(f,finger,13+len/2,4.39,len,true)
      const [u,,v]=f.at(finger-s*6.68,0,31.6)
      trawler(kit.frame(u,0,v,a+(s<0?Math.PI:0),.88+rand()*.27),(id+(s<0?1:0))%6,rand)
      const [b,,d]=f.at(finger+s*4.84,0,22.63)
      launch(kit.frame(b,0,d,a,.54),(id+3)%6)
      const [h,,k]=f.at(finger+s*4.84,0,38.44)
      launch(kit.frame(h,0,k,a+Math.PI,.45),(id+5)%6)
      f.box(finger,2.67,11.71,.32,5.42,.33,ink)
      f.box(finger,5.43,11.71,.84,.74,.84,lamp,luminous)
      f.box(finger,5.91,11.71,1.1,.22,1.1,iron)
    }
    if(id!==2)derrick(f,0,10.36)
  }
  for(const [x,z,a,s,c] of [
    [-1548,3861,1.203,1.07,1],[-1477,3905,-2.23,1.36,0],[-1414,3862,-1.96,.98,3],
    [-1311,3817,2.68,1.16,5],[-1179,3855,.58,1.37,2],[-1116,3907,-1.16,1.12,0],
    [-1327,3945,-1.88,1.21,4],[-1247,3793,2.56,.86,1]
  ])trawler(kit.frame(x,0,z,a,s),c,rand)
  for(const [x,z,color] of [[-1576,3907,red],[-1517,3926,teal],[-1446,3896,red],[-1355,3884,teal],
    [-1250,3843,red],[-1170,3804,teal],[-1074,3783,red]]){
    const f=kit.frame(x,0,z)
    f.ring(0,0,-.47,1.61,1.25,1.39,color,10)
    f.ring(0,0,1.25,1.39,1.65,.51,chalk,10)
    f.ring(0,0,1.65,.51,3.73,.47,color,10)
    f.box(0,4,0,.62,.65,.62,lamp,luminous)
    f.shadow(0,0,6,6,.49,true)
  }
}
