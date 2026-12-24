import * as T from 'three'

export const pavingVertex=`
attribute vec4 finish;
attribute vec2 measure;
varying vec3 P,N,base;
varying vec2 st,span,props;
void main(){
  P=position;N=normal;base=finish.rgb;
  span=measure;st=uv;props=vec2(finish.a,.5);
  gl_Position=projectionMatrix*(viewMatrix*vec4(position,1.));
}`

// Clip overlapping pavement *before* upload. One road owns each patch
// of a junction, followed by the footpaths. A depth offset cannot decide
// which set of lines is supposed to survive a T or Y junction.
function cut(polygon,clip){
  let inside=polygon
  const pieces=[]
  for(let i=0;i<clip.length;i++){
    const a=clip[i],b=clip[(i+1)%clip.length],u=b.x-a.x,v=b.z-a.z
    const keep=[],out=[]
    let prev=inside.at(-1),s=(prev.x-a.x)*v-(prev.z-a.z)*u
    for(const p of inside){
      const t=(p.x-a.x)*v-(p.z-a.z)*u
      if((s>0)!==(t>0)){
        const f=s/(s-t),g=1-f
        const q={x:g*prev.x+f*p.x,z:g*prev.z+f*p.z,y:g*prev.y+f*p.y,
          along:g*prev.along+f*p.along,across:g*prev.across+f*p.across}
        keep.push(q);out.push(q)
      }
      if(t>0)keep.push(p)
      else out.push(p)
      prev=p;s=t
    }
    if(keep.length<3)return [polygon]
    if(out.length>=3)pieces.push(out)
    inside=keep
  }
  return pieces
}
function intersections(quads,emit){
  const grid=new Map()
  let trimmed=0
  for(const q of quads){
    let fragments=[q.points]
    const nearby=new Set()
    const ix=Math.floor(q.left/32),iz=Math.floor(q.top/32)
    for(let x=ix;x<=Math.floor(q.right/32);x++)for(let z=iz;z<=Math.floor(q.bottom/32);z++){
      const k=x*4096+z
      if(!grid.has(k))grid.set(k,[])
      const cell=grid.get(k)
      for(const f of cell){
        if(f.owner===q.owner||q.left>=f.right||q.right<=f.left||q.top>=f.bottom||q.bottom<=f.top)continue
        nearby.add(f)
      }
      cell.push(q)
    }
    for(const p of nearby){
      if(!fragments.length)break
      fragments=fragments.flatMap(f=>cut(f,p.points))
    }
    if(fragments[0]!==q.points)trimmed++
    for(const piece of fragments)emit(piece,q)
  }
  return trimmed
}
const pavementColor=[.143,.16,.174],sideColor=[.435,.45,.439]
export function pavement(){
  const quads=[],pos=[],uv=[],measure=[],finish=[],idx=[]
  function band(path,start,end,level,mode,color,width,walk=false){
    let along=0,prev,owner={}
    for(let i=0;i<path.length;i++){
      const p=path[i],a=path[i-1]||p,b=path[i+1]||p
      const dx=b.x-a.x,dz=b.z-a.z,l=Math.hypot(dx,dz)||1
      along+=Math.hypot(a.x-p.x,a.z-p.z)
      function vertex(t){
        const w=typeof t==='function'?t(p):t
        return {x:p.x+dz*w/l,y:(p.y??level)+(walk?.146:0),z:p.z-dx*w/l,along,across:w}
      }
      const right=vertex(end),left=vertex(start)
      if(walk){left.across=-width*.5;right.across=width*.5}
      if(prev){
        const points=[prev.right,prev.left,left,right]
        const x=points.map(v=>v.x),z=points.map(v=>v.z)
        const stripe=p.crossing&&!walk&&mode>=24
        const q={owner,points,width,mode:stripe?28:mode,color,walk,
          left:Math.min(...x),right:Math.max(...x),top:Math.min(...z),bottom:Math.max(...z)}
        quads.push(q)
      }
      prev={left,right}
    }
    return along
  }
  function ribbon(path,width,height,style=24,walk=0){
    const w=width*.5
    const length=band(path,-w,w,height,style,pavementColor,width)
    if(walk){
      band(path,w,w+walk,height,27,sideColor,walk,true)
      band(path,-w-walk,-w,height,27,sideColor,walk,true)
    }
    return length
  }
  function canal(path){
    band(path,p=>-p.half,p=>p.half,22.31,10,[.036,.259,.298],50)
    for(const k of [-1,1]){
      const lo=k===1?0:9.5,hi=9.5-lo
      band(path,p=>k*(p.half+lo),p=>k*(p.half+hi),0,27,[.632,.584,.475],9.5,true)
    }
  }
  function kerb(a,b,q){
    const i=pos.length/3
    for(const p of [a,b]){
      for(const drop of [0,1.21]){
        pos.push(p.x,p.y-drop,p.z)
        uv.push(p.along,drop);measure.push(q.width,1);finish.push(.352,.373,.358,0)
      }
    }
    idx.push(i,i+1,i+2,i+2,i+1,i+3)
  }
  function emit(piece,q){
    // Vertical returns stop the exposed sidewalk edge hovering over grass.
    if(q.walk)for(let i=0;i<piece.length;i++){
      const a=piece[i],b=piece[(i+1)%piece.length]
      if(Math.abs(a.across-b.across)<.0001&&Math.abs(a.across)>.499*q.width)kerb(a,b,q)
    }
    const base=pos.length/3
    for(const v of piece){
      pos.push(v.x,v.y,v.z)
      uv.push(v.along,v.across)
      measure.push(q.width,1);finish.push(...q.color,q.mode)
    }
    for(let i=1;i<piece.length-1;i++){
      const a=piece[0],b=piece[i],c=piece[i+1]
      const area=(b.z-a.z)*(c.x-a.x)-(b.x-a.x)*(c.z-a.z)
      if(Math.abs(area)>.000003)idx.push(base,base+(area>0?i:i+1),base+(area>0?i+1:i))
    }
  }
  function draw(city,material){
    // Banks go under bridges. They are never coplanar with the travel deck.
    const isCanal=q=>q.mode===10||q.width===9.5&&q.walk
    for(const q of quads)if(isCanal(q))emit(q.points,q)
    const layers=quads.filter(q=>!isCanal(q)).sort((a,b)=>a.walk-b.walk||b.width-a.width)
    city.userData.trimmedPaving=intersections(layers,emit)
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
    g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
    g.setAttribute('measure',new T.Float32BufferAttribute(measure,2))
    g.setAttribute('finish',new T.Float32BufferAttribute(finish,4))
    g.setIndex(idx);g.computeVertexNormals();g.computeBoundingSphere()
    const mesh=new T.Mesh(g,material)
    mesh.name='River walks, boulevards and clipped intersections'
    mesh.matrixAutoUpdate=false
    city.add(mesh)
  }
  return {ribbon,canal,draw}
}
