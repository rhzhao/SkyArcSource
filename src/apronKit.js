import * as T from 'three'
import {Batch} from './landmarks.js'

// All dimensions are in metres. Instances and compound surfaces use world
// coordinates, so even their depth-only pass needs no custom transforms.
export const white=[.92,.93,.90],alum=[.61,.68,.71],steel=[.34,.42,.47],
  frame=[.13,.19,.235],navy=[.062,.135,.21],glass=[.027,.153,.218],
  ink=[.036,.052,.063],gold=[1,.58,.055],red=[.87,.135,.068],aqua=[.059,.6,.61]
export const tau=Math.PI*2

const vertex=`
attribute vec3 paint;
varying vec3 vP,vN,vC,vSize;
void main(){
 vP=position; vN=normal; vC=paint; vSize=vec3(1.);
 gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
}
`

export class Kit{
  blocks=new Batch()
  box=this.blocks.box.bind(this.blocks)
  xyz=[]; colors=[]; index=[]
  point(p,c){
    this.xyz.push(...p);this.colors.push(...c)
    return this.xyz.length/3-1
  }
  panel(a,b,c,d,tint){
    const i=this.point(a,tint)
    this.point(b,tint);this.point(c,tint);this.point(d,tint)
    this.index.push(i,i+1,i+2,i+2,i+3,i)
  }
  // A box with its local X axis pointing from a to b.
  beam(a,b,h,d,tint){
    const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2]
    this.box(a[0]+x/2,a[1]+y/2,a[2]+z/2,Math.hypot(x,y,z),h,d,tint,
      Math.atan2(-z,x),Math.atan2(y,Math.hypot(x,z)))
  }
  // Profile points are [axial station, radius, vertical offset, vertical
  // radius]. Share normals around the circumference, with hard creases
  // at joints between sections. Decreasing stations make recessed linings.
  lathe(axis,x,y,z,profile,tint,n=16){
    const rings=profile.map(([a,r,h=0,ry=r])=>Array.from({length:n},(_,i)=>{
      const u=Math.cos(i*tau/n),v=Math.sin(i*tau/n)
      if(axis==='x')return [x+a,y+h+ry*u,z+r*v]
      if(axis==='z')return [x+r*u,y+h+ry*v,z+a]
      return [x+r*v,y+a,z+r*u]
    }))
    for(let j=1;j<rings.length;j++){
      const c=Array.isArray(tint[0])?tint[j-1]:tint
      const base=this.xyz.length/3
      for(let i=0;i<n;i++){
        this.point(rings[j-1][i],c);this.point(rings[j][i],c)
        const a=base+2*i,b=base+2*((i+1)%n)
        if(profile[j-1][1]!==0)this.index.push(a,b,a+1)
        if(profile[j][1]!==0)this.index.push(b,b+1,a+1)
      }
    }
  }
  drum(x,y,z,r,h,c,n=14,axis='y'){
    this.lathe(axis,x,y,z,[[-h/2,0],[-h/2,r],[h/2,r],[h/2,0]],c,n)
  }
  draw(group,mat,cast=true){
    const out=[]
    if(this.blocks.parts.length)out.push(this.blocks.draw(group,mat))
    if(this.index.length){
      const g=new T.BufferGeometry()
      g.setAttribute('position',new T.Float32BufferAttribute(this.xyz,3))
      g.setAttribute('paint',new T.Float32BufferAttribute(this.colors,3))
      g.setIndex(this.index);g.computeVertexNormals();g.computeBoundingSphere()
      const mesh=new T.Mesh(g,new T.ShaderMaterial({
        uniforms:mat.uniforms,vertexShader:vertex,fragmentShader:mat.fragmentShader,side:T.DoubleSide
      }))
      mesh.matrixAutoUpdate=false;group.add(mesh);out.push(mesh)
    }
    if(cast)for(const mesh of out)mesh.layers.enable(3)
    return out
  }
}
