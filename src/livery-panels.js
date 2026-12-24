import * as T from 'three'
import {hinges} from './livery-hinges.js'
import {Tooling,titanium,bright,graphite,place,fastener,instances,tau} from './livery-tooling.js'

// Fit the seams to the *refined* shell. A short-lived spatial lookup in XZ
// or YZ keeps stamping thousands of small parts linear in the hull size.
function surface(hull,axis){
  const p=hull.attributes.position.array,ix=hull.index.array
  const depth=axis===0?1:0
  const cell=x=>Math.floor(x*4)
  const bins=new Map()
  for(let j=0;j<ix.length;j+=3){
    const a=ix[j]*3,b=ix[j+1]*3,c=ix[j+2]*3
    const u=p[a+axis],v=p[b+axis],w=p[c+axis]
    const x=p[a+2],y=p[b+2],z=p[c+2]
    if(axis===1&&x> -3.6&&x<1.1)continue
    const lo=cell(Math.min(u,v,w)),hi=cell(Math.max(u,v,w))
    const front=cell(Math.min(x,y,z)),back=cell(Math.max(x,y,z))
    for(let t=front;t<=back;t++)for(let s=lo;s<=hi;s++){
      const key=t*128+s
      let bin=bins.get(key)
      if(!bin)bins.set(key,bin=[])
      bin.push(j)
    }
  }
  return (u,z,sign,ceiling)=>{
    const bin=bins.get(cell(z)*128+cell(u))
    if(!bin)return
    let peak=-Infinity,gx=0,gz=0
    for(const j of bin){
      const a=ix[j]*3,b=ix[j+1]*3,c=ix[j+2]*3
      const x0=p[a+axis],z0=p[a+2],dx=u-x0,dz=z-z0
      const x1=p[b+axis]-x0,z1=p[b+2]-z0,x2=p[c+axis]-x0,z2=p[c+2]-z0
      const det=x1*z2-x2*z1
      if(Math.abs(det)<1e-9)continue
      const t=(dx*z2-dz*x2)/det,k=(dz*x1-dx*z1)/det
      if(t<-.00001||k<-.00001||k+t>1.00001)continue
      const y=p[a+depth],dy1=p[b+depth]-y,dy2=p[c+depth]-y
      const value=sign*(y+t*dy1+k*dy2)
      if(value>ceiling||value<=peak)continue
      peak=value
      gx=(dy1*z2-dy2*z1)/det
      gz=(dy2*x1-dy1*x2)/det
    }
    if(!Number.isFinite(peak)||gx*gx+gz*gz>6)return
    const at=new T.Vector3(u,u,z).setComponent(depth,sign*peak)
    const normal=new T.Vector3(-gx,-gx,-gz).setComponent(depth,1).normalize().multiplyScalar(sign)
    return {at,normal}
  }
}

export function panels(hull,near,mid,material){
  const seams=new Tooling(),bolts=[],locks=[]
  function track(probe,path,length,sign,max,pitch=.137,r=.013){
    const n=Math.ceil(length/.046),m=Math.max(1,Math.round(length/pitch))
    const rows=[]
    for(let i=0;i<=n;i++){
      const pt=probe(...path(i/n),sign,max)
      if(!pt||i&&pt.at.distanceTo(rows[i-1].at)>.129)return
      rows.push(pt)
    }
    const profile=[[-.006,.0006,titanium],[-.004,.0016,bright],[-.003,.0018,graphite],
      [.002,.0018,graphite],[.004,.0013,titanium],[.005,.0005,titanium]]
    for(let i=0;i<=n;i++){
      const dir=rows[Math.min(n,i+1)].at.clone().sub(rows[Math.max(0,i-1)].at)
      rows[i].side=dir.cross(rows[i].normal).normalize()
    }
    seams.surface(profile.length-1,n,null,(u,v,i,j)=>{
      const {at,normal,side}=rows[j], [x,y,col]=profile[i]
      const pt=at.clone().addScaledVector(normal,y).addScaledVector(side,x)
      return [pt.x,pt.y,pt.z,col]
    })
    for(let j=0;j<m;j++){
      const {at,normal,side}=rows[Math.round(n*(j+.5)/m)]
      const anchor=at.clone().addScaledVector(side,r*1.54).addScaledVector(normal,.0013)
      const fasteners=r>.018?locks:bolts
      fasteners.push(place(anchor,normal,r))
    }
  }
  function hatch(probe,u,z,a,b,sign,max){
    const path=t=>{
      const cos=Math.cos(tau*t),sin=Math.sin(tau*t)
      const scale=1/Math.sqrt(Math.sqrt(cos**4+sin**4))
      return [u+a*cos*scale,z+b*sin*scale]
    }
    track(probe,path,3.66*(a+b),sign,max,.167,.0205)
  }

  const skin=surface(hull,0)
  for(const side of [-1,1]){
    const wing=(x,t)=>[x*side,T.MathUtils.lerp(-4.30+.86*(x-1.04),4.52-.17*(x-1.33),t)]
    for(const sign of [-1,1]){
      for(const x of [2.56,3.52,4.13,4.87,5.51,6.28,6.95,7.28]){
        const span=8.82-1.03*(x-1.04)
        track(skin,t=>wing(x,.073+t*.878),span*.878,sign,.46)
      }
      for(const v of [.116,.372,.585,.768,.92]){
        track(skin,t=>wing(2.32+5.04*t,v),5.04*Math.hypot(1,.86-v*1.03),sign,.46)
      }
      // Rear stabilisers have their own shorter swept seams.
      for(const v of [.19,.51,.83]){
        track(skin,t=>[side*(2.22+1.883*t),4.6+1.304*t+v*(2.52-1.014*t)],2.53,sign,.23)
      }
      hatch(skin,side*3.018,1.212,.29,.43,sign,.37)
      hatch(skin,side*5.36,1.96,.21,.29,sign,.37)
    }
    // Shoulder panels avoid the canopy and fins.
    for(const x of [.446,1.487])track(skin,t=>[x*side,-.276+5.243*t],5.25,1,1.17)
    for(const z of [.18,.904,1.384,3.224,4.635,4.956]){
      track(skin,t=>[(.068+1.418*t)*side,z],1.46,1,1.16)
    }
    hatch(skin,1.097*side,3.973,.284,.441,1,1.)
    hatch(skin,.713*side,.529,.191,.239,1,1.1)
    for(const z of [-7.82,-7.43,-6.925]){
      track(skin,t=>[side*(.015+.391*t),z],.57,1,1.17,.096,.011)
    }
  }
  hatch(skin,0,3.416,.241,.267,1,1.)
  const across=surface(hull,1)
  for(const s of [-1,1]){
    for(const h of [1.48,1.93,2.481,3.092]){
      const front=.62+(h-.24)*1.28
      track(across,t=>[h,front+(5.976-front)*t],5.976-front,s,3.32,.126)
    }
    for(const h of [.057,.28]){
      track(across,t=>[h,-8.354+4.091*t],4.25,s,1.25,.145,.012)
    }
    hatch(across,.172,-7.787,.114,.217,s,1.24)
  }
  hinges(skin,across,locks,near,mid,material)
  const mesh=new T.Mesh(seams.finish(),material)
  mesh.name='Contoured panel joints'
  near.add(mesh)
  for(const [target,fine] of [[near,true],[mid,false]]){
    const g=fastener(fine)
    target.add(instances('Flush skin fasteners',g,material,bolts))
    target.add(instances('Service cover latches',g,material,locks))
  }
}
