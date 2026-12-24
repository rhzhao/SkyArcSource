import * as T from 'three'

// Two continuous skins and closed end faces. The front and back arcs have
// different radii, with a shallow ridge where each of the fabric bays meets.
export function shellRoof(layer){
  const position=[],uv=[],indices=[]
  const steps=112
  for(const skin of [0,1])for(let i=0;i<=steps;i++)for(let k=0;k<=6;k++){
    const theta=Math.PI*i/steps,t=k/6
    const fold=Math.sin(i*Math.PI/4)**2*(.12+.32*t)
    const r=25-layer*3-.36*skin+fold
    const rise=13-layer*2+t*(10-layer)-.36*skin+fold
    position.push(r*Math.cos(theta),rise*Math.sin(theta),-10.72*(1-t))
    uv.push(i/steps,t)
  }
  const back=7*(steps+1)
  const face=(a,b,c,d)=>indices.push(a,b,c,b,d,c)
  for(let i=0;i<=steps;i++)for(let k=0;k<=6;k++){
    const a=i*7+k,b=a+back
    if(i<steps&&k<6){
      face(a,a+1,a+7,a+8);face(b,b+7,b+1,b+8)
    }
    if(i<steps&&k===0)face(a,a+7,b,b+7)
    if(i<steps&&k===6)face(a,b,a+7,b+7)
    if(i===0&&k<6)face(a,b,a+1,b+1)
    if(i===steps&&k<6)face(a,a+1,b,b+1)
  }
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.Float32BufferAttribute(position,3))
  geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  geo.setIndex(indices);geo.computeVertexNormals()
  return geo
}
