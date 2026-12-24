import {tau,sides,chalk,iron,wood,tar,brass,glass,lamp,timber,slate,stone,windowGlass,luminous,deck} from './quayKit.js'

export const copper=[.139,.408,.356],cream=[.969,.818,.572],berry=[.656,.119,.143],ochre=[.863,.532,.121]
export const indigo=[.113,.214,.324],rust=[.726,.238,.123],moss=[.403,.494,.275]
export const colours=[berry,ochre,cream,copper,indigo,rust,moss]
export const radial=(r,y,a)=>[r*Math.sin(a),y,r*Math.cos(a)]

export function rail(f,a,b,h=1.37,c=chalk){
  const n=Math.ceil(Math.hypot(a[0]-b[0],a[2]-b[2])/2.2)
  const lift=(p,y)=>[p[0],p[1]+y,p[2]]
  f.beam(lift(a,h),lift(b,h),.148,c)
  f.detail()
  f.beam(lift(a,h*.36),lift(b,h*.36),.071,c)
  for(let i=0;i<=n;i++){
    const p=a.map((v,k)=>v+(b[k]-v)*i/n)
    f.beam(p,lift(p,h+.087),.108,c)
  }
  f.detail(false)
}
export function canopy(f,x,y,z,w,color){
  const n=11
  for(let i=0;i<n;i++){
    const l=x+(i/n-.5)*w,r=l+w/n,c=i%2===0?color:chalk
    f.face([[l,y,z],[r,y,z],[r,y-.931,z+2.48],[l,y-.931,z+2.48]],c)
    f.face([[l,y-.93,z+2.48],[r,y-.93,z+2.48],[r,y-1.39,z+2.48],[(r+l)/2,y-1.56,z+2.48],[l,y-1.39,z+2.48]],c)
  }
  for(const k of sides)f.beam([x+k*w*.46,y-2.29,z],[x+k*w*.46,y-1,z+2.39],.122,iron)
}
export function fenestration(f,x,y,z,w,h,a=0,lit=false){
  const u=Math.sin(a),v=Math.cos(a)
  f.box(x,y,z,w+.36,h+.36,.32,chalk,0,a)
  f.box(x+.203*u,y,z+.203*v,w,h,.186,lit?lamp:glass,lit?luminous:windowGlass,a)
  f.box(x+.321*u,y,z+.321*v,.103,h,.094,chalk,0,a)
  f.box(x+.322*u,y+h*.18,z+.322*v,w,.087,.095,chalk,0,a)
}
export function gazebo(f,r,h,roof,n=8){
  f.ring(0,0,-.65,r,0,r,wood,n,deck)
  f.ring(0,0,0,r,0,0,wood,n,deck)
  f.ring(0,0,h,r*1.175,h+.54,r*1.19,chalk,n)
  f.ring(0,0,h+.54,r*1.21,h+r*.62,r*.24,roof,n,slate)
  f.ring(0,0,h+r*.62,r*.24,h+r*.77,r*.265,tar,n)
  f.ring(0,0,h+r*.77,r*.324,h+r*1.09,.045,roof,n)
  for(let i=0;i<n;i++){
    const a=tau*i/n,b=tau*(i+1)/n
    const p=(t,y)=>radial(r*.9,y,a+(b-a)*t)
    f.beam(p(0,0),p(0,h+.14),.39,chalk)
    f.beam(p(0,h-1.42),p(.35,h),.26,wood)
    f.beam(p(1,h-1.42),p(.65,h),.26,wood)
    f.beam(radial(r*1.2,h+.58,a),radial(r*.24,h+r*.65,a),.146,brass)
    if(i%3)rail(f,p(0,0),p(1,0),1.24,tar)
  }
  f.box(0,h-.27,0,1.15,1.51,1.15,lamp,luminous)
}

// Timber crescents, Dutch gambrels, lakeside A-frames and curved sheds
// use different transverse sections. Gable ends are filled from those same
// sections so there is no daylight between rafters and cladding.
export function chalet(f,w,d,style,wall,store=false){
  const half=w*.5,roof=[iron,copper,indigo,rust][style]
  const h=[6.17,8.8,2.1,5.8][style]
  const profile=[
    [[1,0],[.58,w*.37],[0,w*.47]],
    [[1,0],[.82,w*.23],[.41,w*.37],[0,w*.37]],
    [[1,0],[0,w*.81]],
    Array.from({length:7},(_,i)=>[Math.cos(i*Math.PI/12),w*.326*Math.sin(i*Math.PI/12)])
  ][style]
  const peak=h+profile.at(-1)[1]
  f.box(0,h/2,0,w,h,d,wall,timber)
  f.box(0,.34,0,w+.57,.67,d+.49,tar,stone)
  for(const k of sides){
    const point=(i,z)=>[profile[i][0]*k*half,h+profile[i][1],z]
    for(let i=1;i<profile.length;i++){
      const a=d/2+.8
      f.face([point(i,-a),point(i,a),point(i-1,a),point(i-1,-a)],roof,slate)
      for(const s of sides){
        f.face([[0,h,s*d/2],point(i-1,s*d/2),point(i,s*d/2)],wall,timber)
        f.beam(point(i-1,s*a),point(i,s*a),.309,chalk)
      }
      f.detail()
      for(let u=-d/2;u<=d/2;u+=1.5)f.beam(point(i-1,u),point(i,u),.108,iron)
      f.detail(false)
    }
    f.box(k*half,h,0,.326,.281,d+2,chalk)
    for(const j of sides){
      f.box(k*(half-.15),h/2,j*d/2,.34,h,.37,chalk)
      if(h>4)fenestration(f,k*half,h*.56,j*d*.284,1.89,2.36,k*Math.PI/2)
      else fenestration(f,k*half,1.22,j*d*.284,2.49,.92,k*Math.PI/2)
      const [a,,b]=f.at(k*half*.844,0,j*d*.435)
      const height=Math.max(.5,(f.y-f.kit.contacts.ground(a,b))/f.s+1)
      f.box(k*half*.844,-height/2,j*d*.435,.71,height,.71,tar)
    }
    if(style===1){
      for(const s of sides){
        f.beam([k*half,4,s*d/2],[0,h,s*d/2],.29,tar)
        f.box(k*half*.5,4.23,s*d/2,half,.39,.52,tar)
      }
    }
    const gable=style===2?5.5:h+1.38
    fenestration(f,0,gable,k*d/2,2.13,1.96,k>0?0:Math.PI)
    if(k>0||h>4){
      f.box(0,1.91,k*(d/2+.08),2.63,3.88,.36,chalk)
      f.box(0,1.8,k*(d/2+.265),2.22,3.58,.183,style===1?berry:tar,timber)
      f.box(0,2.51,k*(d/2+.397),1.42,1.07,.132,glass,windowGlass)
    }
  }
  const panel=style===2?.224:.304
  for(const s of sides){
    const x=s*w*panel
    fenestration(f,x,2.41,d/2,1.76,2.22,0,style===2)
    if(style!==2){
      f.prop('casement',x,2.41,d/2+.091,0,1.77,2.21,1)
      f.prop('flowers',x,1.15,d/2+.46,0,.83)
    }
  }
  if(style===1){
    f.box(0,4.49,d/2+.76,w+1,.41,2.27,wood,deck)
    for(const j of [-1,0,1])fenestration(f,j*w*.275,6.32,d/2,2.08,2.48)
    rail(f,[-half,4.68,d/2+1.81],[half,4.68,d/2+1.81],1.23)
  }
  f.box(0,peak+.13,0,.31,.24,d+2,iron)
  if(style!==3){
    f.box(-w*.196,peak-1.08,-d*.237,1.36,5.2,1.22,iron,stone)
    f.box(-w*.196,peak+1.58,-d*.237,1.67,.32,1.49,tar)
  }
  if(store){
    canopy(f,0,5.57,d/2,w-.8,wall===cream?berry:wall)
    f.prop('sign',half-.75,3.06,d/2,0,.96)
  }else{
    f.box(0,-.016,d/2+1.44,w+.21,.49,3,wood,deck)
    for(const k of sides)rail(f,[k*1.49,.22,d/2+2.73],[k*half,.22,d/2+2.73],1.16,wood)
    f.prop('bench',half*.61,.23,d/2+1.41)
  }
}
