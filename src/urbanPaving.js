import * as T from 'three'
import {neighbourhoods} from './urbanEdge.js'
import {surveyPoint,belt} from './urbanPlan.js'

// The street paint is evaluated in survey coordinates. Sharing each ribbon's
// end section with the next keeps stop lines and stripes continuous, including
// on the approaches to the nine bridges.
export const pavingVertex=`
attribute vec4 finish;
attribute vec2 measure;
varying vec3 P,N,base;
varying vec2 st,span,props;
void main(){
  P=position;N=normal;base=finish.rgb;
  span=measure;st=uv;props=vec2(finish.a,.5);
  gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
  // Restore one depth bin when looking down from above the cloud deck.
  gl_Position.z-=gl_Position.w*.00000019*smoothstep(1250.,3400.,distance(cameraPosition,P));
}`

export function pavement(){
  let pos=[],uv=[],size=[],finish=[],idx=[]
  function point(x,y,z,u,v,w,d,c,mode){
    const i=pos.length/3
    pos.push(x,y,z);uv.push(u,v);size.push(w,d);finish.push(...c,mode)
    return i
  }
  function slab(x,y,z,w,h,d,c,mode,grade){
    const ny=d<18?1:Math.ceil(d/9),nx=w<18?1:Math.ceil(w/9)
    const cos=Math.cos(grade),sin=Math.sin(grade)
    function vert(i,j,wall){
      const u=i/nx,v=j/ny,xx=x+w*(u-.5)
      const zz=z+d*(v-.5)*cos+sin*h*.5
      const elevation=y+h*.5*cos-(v-.5)*d*sin
      const a=surveyPoint(xx,zz)
      return point(a.x,wall?elevation-h:elevation,a.z,mode===8?xx:u,mode===8?zz:v,w,d,c,mode)
    }
    for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){
      const a=vert(i,j,false)
      if(i&&j){
        const b=a-nx-1
        idx.push(b-1,a-1,b,b,a-1,a)
      }
    }
    if(mode===8&&Math.min(w,d)===14&&h<.3)return
    // Separate rim vertices keep the shading normal of the pavement flat.
    for(let side=0;side<4;side++){
      const n=side%2?ny:nx
      for(let j=0;j<=n;j++){
        const u=side===0?j:side===1?nx:side===2?nx-j:0
        const v=side===0?0:side===1?j:side===2?ny:ny-j
        const a=vert(u,v,false);vert(u,v,true)
        if(j)idx.push(a-2,a,a-1,a-1,a,a+1)
      }
    }
  }

  function ribbon(path,width,height,style=24){
    const c=style===24?[.138,.16,.188]:[.204,.225,.232]
    let length=0,prev=0
    for(let j=0;j<path.length;j++){
      const p=path[j],a=path[j-1]||p,b=path[j+1]||p
      const dx=b.x-a.x,dz=b.z-a.z,r=width*.5/Math.hypot(dx,dz)
      length+=Math.hypot(a.x-p.x,a.z-p.z)
      const k=point(p.x+dz*r,p.y??height,p.z-dx*r,length,-width*.5,width,1,c,style)
      point(p.x-dz*r,p.y??height,p.z+dx*r,length,width*.5,width,1,c,style)
      if(j)idx.push(prev,prev+1,k,prev+1,k+1,k)
      prev=k
    }
    return length
  }
  function draw(city,material){
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
    g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
    g.setAttribute('measure',new T.Float32BufferAttribute(size,2))
    g.setAttribute('finish',new T.Float32BufferAttribute(finish,4))
    g.setIndex(idx);g.computeVertexNormals();g.computeBoundingSphere()
    const mesh=new T.Mesh(g,material)
    mesh.name='Curved avenues, canal and plazas'
    mesh.matrixAutoUpdate=false
    city.add(mesh)
    pos=uv=size=finish=idx=null
  }
  return {slab,ribbon,draw}
}

export function parkway(fabric,roadSegments,corners,blocks,trees,random){
  const {add:b,fine:s,ribbon}=fabric
  const path=[],n=960
  const alum=[.573,.604,.62],post=[.139,.179,.217],warm=[1,.784,.413]
  const eps=Math.PI*2/n
  for(let j=0;j<=n;j++)path.push(belt(j*eps))
  const length=ribbon(path,18,22.315)
  const exits=[]
  let linkLength=0
  for(const start of corners){
    // All convex boundary junctions get an outward link. Bend it towards
    // the nearest opening on long approaches, with a fork for a bus lane.
    const a=Math.atan2((start.z+3000)/2420,(start.x-2530)/1600)
    const reach=belt(a),run=Math.hypot(start.x-reach.x,start.z-reach.z)
    const drift=Math.min(.076,run*.00045)*(Math.cos(a*11)>0?1:-1)
    const route=[]
    for(let routeID=0;routeID<(run>118?2:1);routeID++){
      const exit=a+(routeID?-drift:drift),end=belt(exit)
      exits.push((Math.round(exit/eps)+n)%n)
      const first=routeID?8:0,at=routeID?route[first]:start,branch=[]
      for(let step=0;step<=16-first;step++){
        const f=step/(16-first),turn=Math.sin(f*Math.PI)**2*(routeID?-1:1)*Math.min(run*.136,17)
        const point={x:at.x*(1-f)+end.x*f-turn*Math.sin(exit),z:at.z*(1-f)+end.z*f+turn*Math.cos(exit)}
        branch.push(point)
        if(!routeID)route.push(point)
      }
      linkLength+=ribbon(branch,routeID?9.2:12.6,routeID?22.413:22.361,25)
      for(let i=0;i<branch.length-1;i++)roadSegments.push([branch[i].x,branch[i].z,branch[i+1].x,branch[i+1].z,1])
    }
  }
  for(let j=0;j<n;j++){
    const p=path[j],q=path[j+1],dx=q.x-p.x,dz=q.z-p.z,l=Math.hypot(dx,dz)
    const x=(p.x+q.x)*.5,z=(p.z+q.z)*.5,yaw=Math.atan2(dx,dz)
    roadSegments.push([p.x,p.z,q.x,q.z,2])
    for(const k of [-1,1]){
      if(k===1&&x<2530&&[-1840,-2960,-4190].some(a=>Math.abs(z-a)<24))continue
      if(k===-1&&exits.some(e=>Math.min(Math.abs(j-e),n-Math.abs(j-e))<2))continue
      const xx=x+k*dz/l*8.75,zz=z-k*dx/l*8.75
      b(xx,22.56,zz,.55,.53,l+.052,alum,0,'box',yaw)
      s(xx,23.2,zz,.22,.211,l+.048,post,0,'box',yaw)
      for(const t of [-.33,0,.33])s(xx+dx*t,22.956,zz+dz*t,.211,.61,.192,post)
      if(j%5===0){
        s(xx,26.88,zz,.29,9.23,.29,post)
        s(xx-1.57*k*dz/l,31.43,zz+1.57*k*dx/l,3.61,.265,.472,alum,0,'box',yaw)
        s(xx-2.59*k*dz/l,31.22,zz+2.59*k*dx/l,1.32,.183,.66,warm,13,'box',yaw)
      }
    }
  }
  const edge=neighbourhoods(fabric,path,roadSegments,blocks,trees,random(74931))
  return {exits:exits.length,beltLength:Math.round(length),feederLength:Math.round(linkLength),...edge}
}
