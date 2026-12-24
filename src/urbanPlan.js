// Coordinates in the parcel survey are in metres. All consumers, including
// navigation and collision, read the same map to world coordinates. A pair of
// bends follows the canal, then the outer streets turn along the hill contour.
const cx=2530,cz=-3000
function project(x,z,out){
  const u=(x-cx)/1600,v=(z-cz)/2420,r2=u*u+v*v
  const envelope=Math.max(0,1-r2/.64)
  const a=.103-.488*r2
  const c=Math.cos(a),s=Math.sin(a)
  const bendX=-84*Math.sin((z+2820)/259)+22*Math.sin((x-2314)/241+(z+2820)/477)
  const bendZ=106*Math.sin((x-2314)/249)+24*Math.sin((z+2820)/259-(x-2314)/340)
  out.x=cx+1433*(c*u-s*v)+envelope*(bendX+shiftX)
  out.z=cz+2155*(s*u+c*v)+envelope*(bendZ+shiftZ)
  return out
}
// Keep the flight corridor through the twin towers at the published location.
let shiftX=0,shiftZ=0
const gate=project(2314,-2820,{})
const weight=1-(((2314-cx)/1600)**2+((180)/2420)**2)/.64
shiftX=(2314-gate.x)/weight
shiftZ=(-2820-gate.z)/weight

// The road width is measured perpendicular to its tangent. Sample the
// Jacobian once and compensate the transverse scale near each kerb. This
// leaves the block centre unchanged and gives buses clearance on the bends.
const stride=48,wx=new Float32Array(stride*64),wz=new Float32Array(stride*64)
for(let j=0;j<64;j++)for(let i=0;i<stride;i++){
  const x=1100+64*i,z=-5000+64*j,k=i+stride*j
  const a=project(x,z,{}),b=project(x+1,z,{}),d=project(x,z+1,{})
  const u=b.x-a.x,v=b.z-a.z,p=d.x-a.x,q=d.z-a.z,det=u*q-v*p
  wx[k]=Math.max(-.34,Math.min(.89,Math.hypot(p,q)/det-1))
  wz[k]=Math.max(-.34,Math.min(.89,Math.hypot(u,v)/det-1))
}
function sample(a,k,s,t){
  return ((1-s)*a[k]+s*a[k+1])*(1-t)+((1-s)*a[k+stride]+s*a[k+stride+1])*t
}
function shoulder(delta,pitch){
  const d=delta-pitch*Math.round(delta/pitch)
  return d*Math.max(0,1-d*d/1740)**2
}
export function surveyPoint(x,z,out={}){
  const i=(x-1100)/64,j=(z+5000)/64,k=Math.floor(i)+stride*Math.floor(j)
  if(i<0||i>=stride-1||j<0||j>=63)return project(x,z,out)
  const s=i%1,t=j%1
  return project(x+shoulder(x-1378,144)*sample(wx,k,s,t),z+shoulder(z+4710,140)*sample(wz,k,s,t),out)
}

// Buildings use a rigid frame. Determine the orientation from both street
// directions, then fit the whole facade inside the curved parcel. Components
// keep their mutual alignment from the footings through the roof plant.
export function parcel(x,z,w,d){
  const center=surveyPoint(x,z),a=surveyPoint(x-w/2,z),b=surveyPoint(x+w/2,z)
  const f=surveyPoint(x,z-d/2),g=surveyPoint(x,z+d/2)
  const yaw=Math.atan2((g.x-f.x)/d-(b.z-a.z)/w,(b.x-a.x)/w+(g.z-f.z)/d)
  const c=Math.cos(yaw),s=Math.sin(yaw)
  const outline=[]
  for(let i=0;i<4;i++)for(let j=0;j<4;j++){
    const t=(j-2)*.25
    const v=surveyPoint(x+w*[t,.5,-t,-.5][i],z+d*[-.5,t,.5,-t][i])
    outline.push([c*(v.x-center.x)-s*(v.z-center.z),s*(v.x-center.x)+c*(v.z-center.z)])
  }
  let scale=1.15
  for(let i=0;i<outline.length;i++){
    const [u,v]=outline[i],[p,q]=outline[(i+1)%outline.length]
    // Intersect each finite parcel edge with the scaled rectangle's rays.
    const dx=p-u,dz=q-v
    let t=0
    const distance=t=>Math.max(Math.abs(u+t*dx)/w,Math.abs(v+t*dz)/d)*2
    scale=Math.min(scale,distance(0))
    for(const side of [-1,1]){
      t=(v*w-side*u*d)/(side*dx*d-dz*w)
      if(t>0&&t<1)scale=Math.min(scale,distance(t))
    }
  }
  return {x,z,X:center.x,Z:center.z,c,s,yaw,scale}
}
function rigid(a,x,z,out){
  const dx=x-a.x,dz=z-a.z
  out.x=a.X+a.scale*(a.c*dx+a.s*dz)
  out.z=a.Z+a.scale*(a.c*dz-a.s*dx)
  return out
}
export function onStreet(x,z,yaw,p={}){
  const a=surveyPoint(x,z,p)
  const ahead=surveyPoint(x+Math.sin(yaw),z+Math.cos(yaw))
  a.yaw=Math.atan2(ahead.x-a.x,ahead.z-a.z)
  return a
}

// An independent winding peripheral boulevard, with its own ramps. The
// maximum radius stays inside the last flat terrain samples.
// Surveyed distances to the foothills and the mouths of the three coast
// roads. A cyclic Hermite spline keeps the lane tangents continuous across
// the irregularly spaced headlands.
const distances=[
  .683,.713,.741,.738,.717,.708,.732,.746,.699,.695,.722,.743,
  .736,.714,.728,.742,.709,.669,.691,.719,.745,.735,.701,.689,
  .705,.745,.704,.661,.714,.743,.728,.716,.71,.721,.745,.722
]
export function belt(a,offset=0){
  const n=distances.length,u=(a/(2*Math.PI)%1+1)*n,j=Math.floor(u),t=u-j
  const prev=distances[(j-1)%n],p=distances[j%n],q=distances[(j+1)%n],next=distances[(j+2)%n]
  const r=p+t*.5*((q-prev)+t*((2*prev-5*p+4*q-next)+t*(3*(p-q)+next-prev)))
  return {x:cx+(1600*r+offset)*Math.cos(a),z:cz+(2420*r+offset)*Math.sin(a)}
}
export function westernAccess(z){
  let lo=Math.PI*.5,hi=Math.PI*1.5
  for(let i=0;i<28;i++){
    const mid=(lo+hi)*.5
    if(belt(mid).z>z)lo=mid
    else hi=mid
  }
  return {x:belt((lo+hi)*.5).x,z,y:22.315}
}
export function layout(fabric,blocks,trees,parked){
  let frame=null
  const point={},end={},local=[],poses=[]
  function at(x,z,p=point){return frame?rigid(frame,x,z,p):surveyPoint(x,z,p)}
  function place(record){
    return function(x,y,z,w,h,d,color,mode=0,kind='box',yaw=0,roll=0,pitch=0){
      if(!frame&&kind==='box'&&Math.max(w,d)>=12&&h<3){
        fabric.slab(x,y,z,w,h,d,color,mode,pitch)
        return
      }
      const p=at(x,z),scale=frame?frame.scale:1
      let angle=yaw
      if(frame)angle+=frame.yaw
      else if(w>=d){
        const a=surveyPoint(x+1,z,end)
        angle+=Math.atan2(p.z-a.z,a.x-p.x)
      }else{
        const a=surveyPoint(x,z+1,end)
        angle+=Math.atan2(a.x-p.x,a.z-p.z)
      }
      record(p.x,y,p.z,w*scale,h,d*scale,color,mode,kind,angle,roll,pitch)
    }
  }
  function beam(x,y,z,xx,yy,zz,width,color,mode){
    const a=at(x,z),b=at(xx,zz,end)
    fabric.beam(a.x,y,a.z,b.x,yy,b.z,width*(frame?.scale??1),color,mode)
  }
  function close(){
    if(!frame)return
    for(const [x,z,w,d,top,bottom] of local){
      const p=at(x,z)
      blocks.push([p.x,p.z,w*frame.scale,d*frame.scale,top,bottom??0,frame.c,frame.s])
    }
    local.length=0
    frame=null
  }
  function site(x,z,w,d){
    close()
    frame=parcel(x,z,w,d)
    poses.push(frame)
  }
  const urban={push(x,y,z,h){
    const p=at(x,z)
    trees.push(p.x,y,p.z,h)
  }}
  const parking={push(car){
    const p=at(car.x,car.z)
    if(frame)car.yaw+=frame.yaw
    else car.yaw=onStreet(car.x,car.z,car.yaw,end).yaw
    car.x=p.x;car.z=p.z
    parked.push(car)
  }}
  return {add:place(fabric.add),fine:place(fabric.fine),fitting:place(fabric.fitting),
    closeup:place(fabric.closeup),beam,site,close,urban,parking,blocks:local,poses}
}
