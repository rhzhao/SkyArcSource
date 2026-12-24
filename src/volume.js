import * as T from 'three'
import bytes from '../assets/billows.bin'

// One bounded draw for all near clouds. A fixed 3D density field gives parallax
// when the eye moves around a cloud. Switch to exit faces when the eye enters the volume.
const vertex=`
attribute vec4 cloud;
attribute vec2 size;
varying vec3 vP,vUVW,vScale,vOrigin;
varying float vFade;
void main(){
  vec3 centre=cloud.xyz;
  vScale=vec3(size.x*(cloud.w>.5?-1.:1.),size.y,size.x*.61);
  vP=centre+position*abs(vScale);
  vUVW=position*sign(vScale)+.5;
  vOrigin=(cameraPosition-centre)/vScale+.5;
  vFade=(1.-smoothstep(8300.,11200.,distance(cameraPosition,centre)));
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
uniform highp sampler3D uField;
uniform float uSamples;
varying vec3 vP,vUVW,vScale,vOrigin;
varying float vFade;
void main(){
  if(vFade<.005)discard;
  bool inside=all(lessThanEqual(abs(vOrigin-.5),vec3(.5)));
  if(gl_FrontFacing==inside)discard;
  vec3 origin=inside?vOrigin:vUVW;
  vec3 dir=normalize(vP-cameraPosition);
  vec3 d=dir/vScale;
  vec3 end=(step(vec3(0.),d)-origin)/(d+1e-11);
  float len=min(end.x,min(end.y,end.z));
  float stepLen=len/uSamples;
  float t=1.,light=0.,h=0.;
  float rnd=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  vec3 p=origin+stepLen*d*(.28+rnd*.44);
  vec3 sun=normalize(uSun/vScale)*.061;
  vec2 uvw=(vP.xz+vec2(vP.y*.65,vP.y))*.00064;
  vec3 w=textureLod(uNoise,uvw+uTime*.00054,1.36).rgb-.5;
  p+=(w*.019+vec3(w.z,w.x,w.y)*.009);
  for(int i=0;i<24;i++){
    if(float(i)>=uSamples||t<.014)break;
    vec2 cell=textureLod(uField,p,0.).rg;
    if(uFlow.w>.025 && cell.x>.008){
      vec3 local=(p-vOrigin)*vScale+cameraPosition-uPlane;
      float aft=clamp(dot(local,uFlow.xyz),0.,145.);
      float r=length(local-aft*uFlow.xyz);
      cell.x*=1.-.85*uFlow.w*(1.-smoothstep(3.,11.+aft*.028,r));
    }
    if(cell.x>.008){
      float open=textureLod(uField,p+sun,0.).r;
      float a=1.-exp(-cell.x*stepLen*(.0054+.001*w.x));
      float sky=.51*cell.y+.32*(1.-open)+.17*p.y;
      light+=t*a*sky;h+=t*a*p.y;t*=1.-a;
    }
    p+=d*stepLen;
  }
  float alpha=1.-t;
  if(alpha<.006)discard;
  float l=light/alpha;
  float forward=pow5(max(0.,dot(uSun,dir)));
  vec3 shade=mix(vec3(.356,.416,.549),vec3(.73,.804,.884),.56*uWarm.z+.32*h/alpha);
  vec3 shine=mix(vec3(1.18,.881,.67),vec3(1.103,1.111,1.103),smoothstep(.27,.95,uWarm.b));
  vec3 colour=mix(shade,shine,smoothstep(.05,.85,l));
  colour+=uRadiance*(.11+.62*t+.31*l)*forward;
  colour=mix(colour,horizon(dir),smoothstep(2200.,15500.,distance(cameraPosition,vP))*.66);
  gl_FragColor=vec4(colour,alpha*vFade*uClouds);
}`
export class CloudVolume {
  constructor(scene,light,n){
    const field=new T.Data3DTexture(bytes,128,64,64)
    field.format=T.RGFormat
    field.magFilter=field.minFilter=T.LinearFilter
    field.needsUpdate=true
    const g=new T.InstancedBufferGeometry(),box=new T.BoxGeometry()
    g.index=box.index;g.attributes=box.attributes
    g.setAttribute('cloud',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    g.setAttribute('size',new T.InstancedBufferAttribute(new Float32Array(n*2),2))
    this.samples={value:22}
    const mat=light.material(vertex,fragment,{uField:{value:field},uSamples:this.samples},{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true})
    this.obj=new T.Mesh(g,mat);this.obj.renderOrder=5;this.obj.frustumCulled=false
    scene.add(this.obj)
  }
  // Blend the nearby cloud into cockpit haze while the camera crosses
  // the box. Trilinear CPU sampling uses the same small density texture.
  haze(c,eye){
    const x=127*((eye.x-c.wx)/(c.n?-c.w:c.w)+.5)
    const y=63*((eye.y-c.y)/(c.h*1.38)+.5)
    const z=63*((eye.z-c.z)/(c.w*.61)+.5)
    if(x<0||x>=127||y<0||y>=63||z<0||z>=63)return 0
    const a=Math.floor(x),b=Math.floor(y),d=Math.floor(z)
    let value=0
    for(let k=0;k<2;k++)for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const w=(1-Math.abs(x-a-i))*(1-Math.abs(y-b-j))*(1-Math.abs(z-d-k))
      value+=w*bytes[2*(a+i+128*(b+j+64*(d+k)))]
    }
    return value/255
  }
  update(clouds,low,on){
    const g=this.obj.geometry,a=g.attributes
    this.obj.visible=on
    if(!on)return
    this.samples.value=low?11:22
    let n=0
    for(const c of clouds)if(c.d<11200**2){
      a.cloud.setXYZW(n,c.wx,c.y,c.z,c.n)
      a.size.setXY(n++,c.w,c.h*1.38)
    }
    g.instanceCount=n
    a.cloud.needsUpdate=a.size.needsUpdate=true
  }
}
