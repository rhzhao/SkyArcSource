// Interlocking rock spurs shelter two shallow basins. Coordinates are
// shared by the ground survey, wave obstacles and cliff instances.
const spurs=[
  [1769,299,31,12,.18,3.64],[1793,305,24,12,.42,2.34],
  [1813,316,19,8,.36,1.81],[1837,321,14,8,-.27,1.31],
  [1852,314,9,6,-.52,.42],[1871,304,7,5,.32,.32],
  [1942,305,27,11,.12,3.61],[1926,298,19,7,.55,2.91],
  [1914,286,15,8,.89,1.83],[1907,274,9,6,1.23,1.12],
  [1863,256,11,8,.18,1.74]
].map(([x,z,w,d,a,h])=>({x,z,w,d,a,h,c:Math.cos(a),s:Math.sin(a)}))

export function tidalCove(x,z,seaBed){
  if(x<1710||x>2000||z<224||z>356)return seaBed
  const feather=Math.min(1,(x-1710)/20,(2000-x)/20,(z-224)/16,(356-z)/16)
  const groove=.43*Math.sin(.46*x+.11*z)+.29*Math.cos(.41*z-.24*x)
  const inlet=(u,v,w,d)=>Math.exp(-(((x-u)/w)**2+((z-v)/d)**2))
  let m=seaBed-2.76*inlet(1812,270,27,14)-2.34*inlet(1886,249,13,17)
  for(const p of spurs){
    const a=x-p.x,b=z-p.z
    if(Math.abs(a)>p.w*2+9||Math.abs(b)>p.w*2+9)continue
    const u=(a*p.c+b*p.s)/p.w,v=(b*p.c-a*p.s)/p.d
    const ridge=p.h+groove*1.53-(Math.sqrt(u*u+v*v)-.52)*5.37
    m=Math.max(m,ridge)
  }
  m-=1.76*inlet(1795,305,7,3.4)+2.12*inlet(1939,305,7,4)
  return seaBed+feather*(m-seaBed)
}
export function tidalRocks(ground,random,rocks,beach,reef,spray){
  const r=random(74655)
  let stones=0,foam=0
  for(const p of spurs){
    for(let j=0;j<5*p.w;j++){
      const t=r()*2-1,edge=(.32+.61*r())*(r()>.26?1:-1)
      const a=p.w*t,b=p.d*edge*Math.sqrt(1.-t*t)
      const x=p.x+a*p.c-b*p.s,z=p.z+a*p.s+b*p.c,y=ground(x,z)
      if(y<-4.8)continue
      const width=.82+r()**2*3.38,depth=width*(.34+r()*.42)
      const angle=p.a+.28*(r()-.5)
      const height=Math.max(0,y)*.05+width*(.27+.72*r())
      if(height<1.82&&y>.04)beach.add(x,z,y,height,width,depth,angle,.19+.52*r())
      else rocks.add(x,z,y,Math.max(1.82,height),width,depth,angle,.19+.52*r())
      stones++
      if(y<.47&&width>1.43){
        reef.add(x,z,width,depth,angle)
        if(edge>0&&j%2===0){
          spray.add(x-p.s*depth,.79*depth*p.c+z,-p.s,p.c,.45+.59*r(),true)
          foam++
        }
      }
      if(y>.42)for(let k=0;k<6;k++){
        const u=x+4*r()-2,v=z+4*r()-2,h=ground(u,v)
        if(h<.31)continue
        const rad=.14+r()*.41
        beach.add(u,v,h,rad*.62,rad,rad*.65,angle,r())
      }
    }
  }
  return {stones,foam}
}
