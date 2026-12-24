import * as T from 'three'

// A camera-local cache of the actual basalt footprints. Samples are fixed
// to one metre in world space. Recentre only between rows of 48 m tiles.
// This lets the sea shader wrap its wet foam collar around even detached
// rocks with deep water on all sides. No depth decals or extra mesh pass.
const side=512
export class ReefWash{
  rocks=[]
  origin=new T.Vector3(Infinity,Infinity,0)
  bytes=new Uint8Array(side*side)
  constructor(){
    const t=this.texture=new T.DataTexture(this.bytes,side,side,T.RedFormat)
    t.minFilter=t.magFilter=T.LinearFilter
    t.needsUpdate=true
    this.uniforms={uReef:{value:t},uReefOrigin:{value:this.origin}}
  }
  add(x,z,w,d,yaw){
    this.rocks.push([x,z,w,d,Math.cos(yaw),Math.sin(yaw)])
  }
  update(eye){
    if(eye.y>440){this.origin.z=0;return}
    const x=Math.floor(eye.x/48)*48-232,z=Math.floor(eye.z/48)*48-232
    const origin=this.origin
    if(origin.x===x&&origin.y===z){origin.z=this.any?1:0;return}
    origin.set(x,z,0)
    const data=this.bytes
    data.fill(0)
    this.any=false
    for(const [a,b,w,d,c,s] of this.rocks){
      const u=a-x,v=b-z,r=Math.ceil(w+11)
      if(u< -r||v< -r||u>side+r||v>side+r)continue
      this.any=true
      for(let i=Math.max(0,Math.floor(u-r));i<Math.min(side,u+r);i++){
        for(let j=Math.max(0,Math.floor(v-r));j<Math.min(side,v+r);j++){
          const dx=i+.5-u,dz=j+.5-v
          const off=Math.hypot((dx*c+dz*s)/(w+8),(-dx*s+dz*c)/(d+8))
          const k=i+j*side
          data[k]=Math.max(data[k],Math.round(255*Math.min(1,1.95*(1-off))))
        }
      }
    }
    if(this.any){origin.z=1;this.texture.needsUpdate=true}
  }
}

