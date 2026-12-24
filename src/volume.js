import * as T from 'three'
import bytes from '../assets/billows.bin'
import detail from '../assets/noise.bin'
import {cloudLighting} from './skyclouds.js'

// Three profiles share one 3D texture and one instanced draw. The first one
// retains the original flight corridor density byte for byte.
const width=128,height=64,depth=64,slice=width*height,count=slice*depth
const profiles=[
  // Tower with a shelf at the lifting level, an off-centre head and outriders.
  [[60,14,31,38,9,20],[33,17,30,18,12,15],[91,15,30,21,10,14],
    [51,25,31,21,17,19],[61,38,32,17,14,14],[56,48,29,12,10,11],
    [70,43,36,12,10,10],[81,23,37,19,13,13],[38,31,37,12,11,12],
    [21,13,36,13,7,10],[106,12,32,12,6,10],[71,18,17,14,10,12]],
  // Detached low scud, torn into uneven cells along a common base.
  [[21,22,38,13,11,16],[35,20,35,17,12,16],[44,33,32,12,16,13],
    [56,25,26,11,13,16],[79,19,34,16,10,18],[84,29,32,12,12,12],
    [100,21,28,15,13,17],[109,29,22,9,10,13],[61,19,39,19,8,12],
    [15,16,19,9,6,9],[69,32,13,8,8,8],[33,23,15,9,9,9]]
]
function sculpt(field,start,lobes){
  const shape=new Float32Array(count)
  // Add smaller bubbles around each cap. Only touch its local voxel bounds.
  function lobe(cx,cy,cz,rx,ry,rz){
    for(let z=Math.max(2,Math.floor(cz-rz));z<=Math.min(61,cz+rz);z++){
      const az=1-((z-cz)/rz)**2
      for(let y=Math.max(2,Math.floor(cy-ry));y<=Math.min(61,cy+ry);y++){
        const a=az-((y-cy)/ry)**2
        if(a<=0)continue
        const row=slice*z+y*width
        for(let x=Math.max(2,Math.floor(cx-rx));x<=Math.min(125,cx+rx);x++){
          shape[row+x]=Math.max(shape[row+x],a-((x-cx)/rx)**2)
        }
      }
    }
  }
  for(const [x,y,z,rx,ry,rz] of lobes){
    lobe(x,y,z,rx,ry,rz)
    for(let i=0;i<11;i++){
      const a=i*2.4+x,b=i/10-.14,r=Math.sqrt(1-b*b)*.79
      const radius=3.8+(i*7+x)%19*.21
      lobe(x+rx*r*Math.cos(a),y+ry*b,z+rz*r*Math.sin(a),radius,radius*.91,radius)
    }
  }
  // Skewed projections of the existing tile break up the surface in 3D.
  for(let z=0;z<depth;z++)for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const i=z*slice+y*width+x
    if(!shape[i])continue
    const a=detail[4*(((4*x+z)&511)+512*((y*6-z)&511))]
    const b=detail[4*(((5*z-y)&511)+512*((4*y+x)&511))]
    const c=detail[4*(((8*x+3*y)&511)+512*((z*9+x)&511))+1]
    const surface=shape[i]-.35+.0027*(a+b+c-395)
    field[4*(start+i)]=Math.round(255*Math.max(0,Math.min(1,surface*2.6))*Math.min(1,(y-2)*.20,(61-y)*.25))
  }
}
// Store overhead and two oblique light transmittances. March the two
// diagonals by propagating one slice at a time from the sunward (-Z) side.
// This avoids casting a secondary ray per view sample on the phone.
function illuminate(field,start){
  const sky=new Float32Array(width*depth).fill(1)
  // The clear outer border stays at full irradiance. Never pull the
  // shadow of a neighbouring row around the edge of a slice.
  const left=new Float32Array(slice).fill(1),right=new Float32Array(slice).fill(1)
  for(let z=0;z<depth;z++){
    for(let y=height-1;y>=0;y--)for(let x=0;x<width;x++){
      const i=4*(start+z*slice+y*width+x),j=x+z*width
      field[i+1]=Math.round(sky[j]*255)
      sky[j]*=1-field[i]*.00071
    }
    // Read the previous slice from the two packed channels. Empty voxels
    // transmit the light through crevices between the overlapping caps.
    for(let j=0;j<slice;j++){
      const i=4*(start+z*slice+j)
      field[i+2]=Math.round(left[j]*255)
      field[i+3]=Math.round(right[j]*255)
    }
    for(let y=1;y<height-1;y++)for(let x=1;x<width-1;x++){
      const j=y*width+x
      const i=4*(start+z*slice+j)
      const transmission=(1-field[i]*.00057)/255
      left[j]=(.47*field[i+2]+.32*field[i-4+2]+.21*field[i+4*width+2])*transmission
      right[j]=(.47*field[i+3]+.32*field[i+4+3]+.21*field[i+4*width+3])*transmission
    }
  }
}
let atlas
function densityAtlas(){
  if(atlas)return atlas
  atlas=new Uint8Array(4*count*3)
  for(let i=0;i<count;i++)atlas[4*i]=bytes[2*i]
  for(const [i,profile] of profiles.entries())sculpt(atlas,(i+1)*count,profile)
  for(let k=0;k<3;k++)illuminate(atlas,k*count)
  return atlas
}

const vertex=`
attribute vec4 cloud;
attribute vec4 size;
varying vec3 vP,vUVW,vOrigin,vSun;
varying vec2 vData;
void main(){
  float flip=1.-2.*mod(cloud.w,2.);
  vec3 scale=vec3(size.x,size.y,size.x*.61);
  vec3 axis=vec3(size.z,0.,size.w),back=vec3(-size.w,0.,size.z);
  vec3 rel=cameraPosition-cloud.xyz;
  vec3 p=position*scale;
  vP=cloud.xyz+axis*p.x+back*p.z+vec3(0.,p.y,0.);
  vUVW=position*vec3(flip,1.,1.)+.5;
  vOrigin=vec3(flip*dot(rel,axis),rel.y,dot(rel,back))/scale+.5;
  vSun=normalize(vec3(flip*dot(uSun,axis),uSun.y,dot(uSun,back))/scale);
  vData=vec2(floor(cloud.w*.5),length(rel));
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=cloudLighting+`
uniform highp sampler3D uField;
uniform float uSamples;
varying vec3 vP,vUVW,vOrigin,vSun;
varying vec2 vData;
vec3 atlasUV(vec3 p){
  return vec3(p.xy,(clamp(p.z,.008,.992)+vData.x)/3.);
}
void main(){
  float fade=1.-smoothstep(8300.,11200.,vData.y);
  if(fade<.005)discard;
  bool inside=all(lessThanEqual(abs(vOrigin-.5),vec3(.5)));
  if(gl_FrontFacing==inside)discard;
  vec3 origin=inside?vOrigin:vUVW;
  float dist=max(.001,length(vP-cameraPosition));
  vec3 dir=(vP-cameraPosition)/dist;
  vec3 d=(vUVW-vOrigin)/dist;
  vec3 end=mix(origin,1.-origin,step(vec3(0.),d))/max(abs(d),vec3(1.e-10));
  float stepLen=min(end.x,min(end.y,end.z))/uSamples;
  float rnd=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  float first=(.24+.52*rnd)*stepLen;
  vec3 p=origin+d*first;
  float range=(inside?0.:dist)+first;
  float trans=1.;
  vec3 light=vec3(0.);
  float side=sat(.5+1.78*vSun.x);
  float overhead=smoothstep(.17,1.12,vSun.y);
  for(int i=0;i<36;i++){
    if(float(i)>=uSamples||trans<.015)break;
    vec4 cell=textureLod(uField,atlasUV(p),0.);
    if(cell.x>.006){
      if(uFlow.w>.025){
        vec3 local=cameraPosition-uPlane+range*dir;
        float aft=clamp(dot(local,uFlow.xyz),0.,145.);
        float r=length(local-aft*uFlow.xyz);
        cell.x*=1.-.85*uFlow.w*(1.-smoothstep(3.,11.+aft*.028,r));
      }
      float direct=mix(mix(cell.b,cell.a,side),cell.g,overhead);
      float rho=cell.x;
      if(uLow<.5){
        // Fine erosion is attached to the sampled volume, not its proxy face.
        vec2 uv=p.xy*vec2(1.8,1.18)+p.z*vec2(.73,-.48);
        vec2 eddy=textureLod(uNoise,uv+vec2(.00087,-.0011)*uTime,1.25).rg;
        float lace=textureLod(uNoise,p.zy*3.7+eddy*.037+vec2(.00042,.00067)*uTime,.85).r;
        rho=max(.0,rho+.091*(eddy.x-.58)+.072*(lace-.54));
        rho*=max(.15,1.+(eddy.x-.57)*1.64+(eddy.y-.406)*.8);
        direct*=.915+.113*lace;
        float local=textureLod(uField,atlasUV(p+vSun*.046),0.).r;
        direct=mix(direct,1.-local,.18);
      }
      float weight=trans*(1.-exp(-rho*stepLen*.0056));
      light+=weight*vec3(cell.g,direct,p.y);
      trans-=weight;
    }
    p+=stepLen*d;
    range+=stepLen;
  }
  float alpha=1.-trans;
  if(alpha<.006)discard;
  light/=alpha;
  vec3 colour=scatterCloud(dir,light.x,light.y,light.z,alpha,vData.y);
  gl_FragColor=vec4(colour,alpha*fade*uClouds);
}`
export class CloudVolume {
  constructor(scene,light,n){
    const field=new T.Data3DTexture(densityAtlas(),width,height,depth*3)
    field.format=T.RGBAFormat
    field.magFilter=field.minFilter=T.LinearFilter
    field.needsUpdate=true
    const g=new T.InstancedBufferGeometry(),box=new T.BoxGeometry()
    g.index=box.index;g.attributes=box.attributes
    g.setAttribute('cloud',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    g.setAttribute('size',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    this.samples={value:36}
    const mat=light.material('uniform vec3 uSun;'+vertex,fragment,{uField:{value:field},uSamples:this.samples},{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true})
    this.obj=new T.Mesh(g,mat);this.obj.renderOrder=5;this.obj.frustumCulled=false
    scene.add(this.obj)
  }
  haze(c,eye){
    const u=Math.cos(c.yaw||0),v=Math.sin(c.yaw||0)
    const dx=eye.x-c.wx,dz=eye.z-c.z
    const x=127*((dx*u+dz*v)/((c.n&1)?-c.w:c.w)+.5)
    const y=63*((eye.y-c.y)/(c.h*1.38)+.5)
    const z=63*((dz*u-dx*v)/(c.w*.61)+.5)
    if(x<0||x>=127||y<0||y>=63||z<0||z>=63)return 0
    const a=Math.floor(x),b=Math.floor(y),d=Math.floor(z)
    const start=count*(c.n>>1)
    let value=0
    for(let k=0;k<2;k++)for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const w=(1-Math.abs(x-a-i))*(1-Math.abs(y-b-j))*(1-Math.abs(z-d-k))
      value+=w*atlas[4*(start+a+i+width*(b+j+height*(d+k)))]
    }
    return value/255
  }
  update(clouds,low,on){
    const g=this.obj.geometry,a=g.attributes
    this.obj.visible=on
    if(!on)return
    this.samples.value=low?14:36
    let n=0
    for(const c of clouds)if(c.d<11200**2){
      a.cloud.setXYZW(n,c.wx,c.y,c.z,c.n)
      a.size.setXYZW(n++,c.w,c.h*1.38,Math.cos(c.yaw||0),Math.sin(c.yaw||0))
    }
    g.instanceCount=n
    a.cloud.needsUpdate=a.size.needsUpdate=true
  }
}
