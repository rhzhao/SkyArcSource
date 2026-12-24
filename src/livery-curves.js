import * as T from 'three'

// Mark rims, creases and cut faces before refinement. The source duplicates
// vertices at colour boundaries, so match by position, not by paint or index.
// The packed key is exact within the SA-07's 21 x 8 x 21 m local envelope.
function creases(p,n){
  const count=p.length/3,hard=new Uint8Array(count),canonical=new Uint32Array(count),at=new Map()
  for(let i=0;i<count;i++){
    const j=i*3
    const key=Math.round(p[j]*1e4)+262144*Math.round(p[j+1]*1e4)+34359738368*Math.round(p[j+2]*1e4)
    const other=at.get(key)
    canonical[i]=other??i
    if(other===undefined)at.set(key,i)
    else{
      const k=other*3
      if(hard[other]||n[j]*n[k]+n[j+1]*n[k+1]+n[j+2]*n[k+2]<.9999)hard[i]=hard[other]=1
    }
  }
  return {hard,canonical}
}

// Subdivide only curved edges. A cubic Hermite midpoint uses the tangent
// planes at both ends. Cache the result per edge, including unsplit edges,
// so neighbouring triangles always agree even with different split counts.
function refine(source,{hard,canonical},polish=false){
  const {position,normal,paint}=source.attributes
  const p=position.array,n=normal.array,c=paint.array,ix=source.index.array
  const count=position.count,limit=count+ix.length
  const pt=new Float32Array(limit*3),nt=new Float32Array(limit*3),ct=new Float32Array(limit*4)
  const next=new Uint32Array(ix.length*4)
  pt.set(p);nt.set(n);ct.set(c)
  const split=new Map()
  let out=count,cursor=0
  function edge(a,b){
    // Duplicated paint vertices can have slightly different shading normals.
    // Use a shared geometric tangent for their new positions on either side.
    const u=canonical[a]??a,v=canonical[b]??b
    if(hard[u]||hard[v])return -1
    // At grazing angles the windscreen, nose and upper shoulders carry
    // the brightest sky reflections. Refine their silhouettes once more.
    if(polish&&(p[u*3+2]+p[v*3+2]>0||p[u*3+1]+p[v*3+1]<0))return -1
    const key=a<b?a*count+b:b*count+a
    const found=split.get(key)
    if(found!==undefined)return found
    const i=u*3,j=v*3
    const dx=p[j]-p[i],dy=p[j+1]-p[i+1],dz=p[j+2]-p[i+2]
    const da=dx*n[i]+dy*n[i+1]+dz*n[i+2],db=dx*n[j]+dy*n[j+1]+dz*n[j+2]
    const dot=n[i]*n[j]+n[i+1]*n[j+1]+n[i+2]*n[j+2]
    // Preserve planar skins and cuts. Reject normals facing across a gap.
    // The extra pass is only needed where the midpoint correction
    // would be larger than roughly a tenth of a millimetre.
    if(dot<.7||dot>.99999||Math.abs(db-da)<(polish?.00075:.00029)){
      split.set(key,-1)
      return -1
    }
    const id=out++,inv=1/Math.sqrt(2.+2.*dot)
    const bend=.125*Math.min(1,.092/Math.max(.001,Math.abs(db-da)))
    for(let t=0;t<3;t++){
      pt[3*id+t]=.5*(p[i+t]+p[j+t])+bend*(db*n[j+t]-da*n[i+t])
      nt[3*id+t]=(n[i+t]+n[j+t])*inv
    }
    for(let t=0;t<4;t++)ct[4*id+t]=.5*(c[4*a+t]+c[4*b+t])
    split.set(key,id)
    return id
  }
  function face(a,b,c){next[cursor++]=a;next[cursor++]=b;next[cursor++]=c}
  for(let i=0;i<ix.length;i+=3){
    const a=ix[i],b=ix[i+1],c=ix[i+2],x=edge(a,b),y=edge(b,c),z=edge(c,a)
    if(x>=0&&y>=0&&z>=0){
      face(a,x,z);face(x,b,y);face(z,y,c);face(x,y,z)
    }else if(x>=0&&y>=0){face(x,b,y);face(a,x,c);face(x,y,c)}
    else if(y>=0&&z>=0){face(y,c,z);face(b,y,a);face(y,z,a)}
    else if(z>=0&&x>=0){face(z,a,x);face(c,z,b);face(z,x,b)}
    else if(x>=0){face(a,x,c);face(x,b,c)}
    else if(y>=0){face(b,y,a);face(y,c,a)}
    else if(z>=0){face(c,z,b);face(z,a,b)}
    else face(a,b,c)
  }
  const g=new T.BufferGeometry()
  for(const [name,array,stride] of [['position',pt,3],['normal',nt,3],['paint',ct,4]]){
    g.setAttribute(name,new T.BufferAttribute(array.slice(0,stride*out),stride))
  }
  const Index=out>65535?Uint32Array:Uint16Array
  g.setIndex(new T.BufferAttribute(new Index(next.subarray(0,cursor)),1))
  return g
}

export function curvedSurface(source,polish=false){
  const {position,normal}=source.attributes
  const boundary=creases(position.array,normal.array)
  const surface=refine(refine(source,boundary),boundary)
  return polish?refine(surface,boundary,true):surface
}
