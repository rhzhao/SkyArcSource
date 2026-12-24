import * as T from 'three'

// A tapered arch of individual pinnae. A folded centre ridge catches
// backlight, while small gaps open towards the drooping tips.
export function frond(){
  const pos=[],uv=[],index=[]
  function pt(t,side,w,dy){
    const i=pos.length/3
    pos.push(side*w,.91*Math.sin(Math.PI*t)-.42*t+dy,t)
    uv.push(.5+side*w,t)
    return i
  }
  for(const side of [-1,1])for(let j=0;j<19;j++){
    const t=j/19,w=.58*Math.sin(Math.PI*(t+.008))**.61
    const a=pt(t,0,0,0),b=pt(t+.05264,0,0,0)
    const c=pt(t+.076,side,w,-.29*w),d=pt(t+.112,side,w*.76,-.31*w)
    for(const [i,v,k] of [[a,b,c],[c,b,d]])index.push(i,v,k,k,v,i)
  }
  // Use separate normals for the back of each thin leaf.
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.Float32BufferAttribute(pos,3))
  geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  geo.setIndex(index)
  const g=geo.toNonIndexed();g.computeVertexNormals()
  return g
}
