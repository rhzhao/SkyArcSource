import * as T from 'three'

// Compact samples of the existing world-space wake. The fourth components
// are entrained moisture and age. Each sample carries the bank at emission.
export class CloudTrail{
  constructor(){
    this.knots=Array.from({length:9},()=>new T.Vector4())
    this.spans=Array.from({length:9},()=>new T.Vector4())
    this.axis=new T.Vector3()
    this.count={value:0}
    this.uniforms={uKnot:{value:this.knots},uSpan:{value:this.spans},uSegments:this.count}
  }
  read(wake){
    this.count.value=0
    if(!wake.mesh.visible||!wake.count)return
    const now=wake.prev
    let n=0,last=Infinity,wet=false
    for(let i=-1;i<wake.count&&n<9;i++){
      const s=i<0?now:wake.ring[(wake.head-1-i+wake.ring.length)%wake.ring.length]
      const age=now.t-s.t
      if(age>1.62)break
      if(last-s.d<20)continue
      last=s.d
      const axis=this.axis.set(1,0,0).applyQuaternion(s.q)
      this.knots[n].set(s.p.x+age*2.8,s.p.y-age*1.5,s.p.z,s.cloud)
      this.spans[n++].set(axis.x,axis.y,axis.z,age)
      wet=wet||s.cloud>.003
    }
    if(wet)this.count.value=Math.max(0,n-1)
  }
}

// Tighten the proxy to occupied voxels with margin for interpolation and
// animated displacement. A zero-density cell cannot create new cloud mass.
export function occupiedBox(field,base,width,height,depth,stride){
  const lo=[width,height,depth],hi=[0,0,0]
  for(let z=0;z<depth;z++)for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    if(!field[4*(base+x+width*y+stride*z)])continue
    lo[0]=Math.min(lo[0],x);lo[1]=Math.min(lo[1],y);lo[2]=Math.min(lo[2],z)
    hi[0]=Math.max(hi[0],x+1);hi[1]=Math.max(hi[1],y+1);hi[2]=Math.max(hi[2],z+1)
  }
  const sizes=[width,height,depth]
  return {lo:lo.map((x,i)=>Math.max(0,(x-4)/sizes[i])),hi:hi.map((x,i)=>Math.min(1,(x+4)/sizes[i]))}
}

export const curlField=`
uniform vec4 uKnot[9],uSpan[9];
uniform int uSegments;
float rolledMist(vec3 x){
  float best=1.e6;
  vec3 delta=vec3(0.),span=vec3(1,0,0),tangent=vec3(0,0,1);
  float age=0.,wet=0.;
  for(int j=0;j<8;j++){
    if(j>=uSegments)break;
    vec3 line=uKnot[j+1].xyz-uKnot[j].xyz;
    vec3 diff=x-uKnot[j].xyz;
    float t=clamp(dot(diff,line)/max(.01,dot(line,line)),0.,1.);
    vec3 d=diff-t*line;
    if(dot(d,d)<best){
      best=dot(d,d);delta=d;tangent=line;
      vec4 s=mix(uSpan[j],uSpan[j+1],t);
      span=s.xyz;age=s.w;wet=mix(uKnot[j].w,uKnot[j+1].w,t);
    }
  }
  if(best>400.||wet<.001)return 1.;
  vec3 up=cross(tangent,span);
  up*=inversesqrt(max(.01,dot(up,up)));
  vec2 yz=vec2(abs(dot(delta,span))-6.6,dot(delta,up));
  float width=1.9+age*4.;
  float r=length(yz);
  float roll=atan(yz.y,yz.x+.0001)+age*10.-1.8*r;
  float rim=exp(-pow(abs(r/width-1.34)*2.,2.))*(.53+.41*cos(roll));
  float core=exp(-best*.014)+.8*exp(-r*r/(width*width));
  return max(.09,1.+wet*(1.-smoothstep(.23,1.6,age))*(rim-.71*core));
}`
