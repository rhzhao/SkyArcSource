import {CloudTrail,occupiedBox,curlField} from './cloudMotion.js'
import * as T from 'three'
import {cloudLighting} from './skyclouds.js'
import {cloudField,width,height,depth,stride,offset} from './cloudfield.js'

const vertex=`
uniform vec3 uBoxLo[6],uBoxHi[6];
attribute vec4 cloud;
attribute vec4 size;
varying vec3 vP,vUVW,vOrigin,vSun;
varying vec4 vData;
void main(){
  float flip=1.-2.*mod(cloud.w,2.);
  vec3 scale=vec3(size.x,size.y,size.x*.61);
  vec3 axis=vec3(size.z,0.,size.w),back=vec3(-size.w,0.,size.z);
  vec3 rel=cameraPosition-cloud.xyz;
  int id=int(floor(cloud.w*.5));
  vec3 uv=mix(uBoxLo[id],uBoxHi[id],position*vec3(flip,1.,1.)+.5);
  vec3 p=(uv-.5)*vec3(flip,1.,1.)*scale;
  vP=cloud.xyz+axis*p.x+back*p.z+vec3(0.,p.y,0.);
  vUVW=uv;
  vOrigin=vec3(flip*dot(rel,axis),rel.y,dot(rel,back))/scale+.5;
  vSun=normalize(vec3(flip*dot(uSun,axis),uSun.y,dot(uSun,back))/scale);
  float form=floor(cloud.w*.5);
  // The breakup seed must stay fixed when the cloud drifts in X.
  float seed=fract(dot(vec3(size.xy,cloud.z),vec3(.0137,.0271,.0198)));
  vData=vec4(step(2.5,form),mod(form,3.),length(rel),seed);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=cloudLighting+curlField+`
uniform highp sampler3D uField;
uniform float uSamples,uCloudJitter;
uniform vec3 uBoxLo[6],uBoxHi[6];
varying vec3 vP,vUVW,vOrigin,vSun;
varying vec4 vData;
vec3 atlasUV(vec3 p){
  // Guard both seams when tracing a shadow beyond the edge of a cell.
  vec2 yz=clamp(p.yz,.008,.992)+vData.xy;
  return vec3(p.x,yz*vec2(.5,1./3.));
}
void main(){
  float fade=1.-smoothstep(8300.,11200.,vData.z);
  if(fade<.005)discard;
  int id=int(vData.y+3.*vData.x+.5);
  vec3 lo=uBoxLo[id],hi=uBoxHi[id];
  bool inside=all(greaterThanEqual(vOrigin,lo))&&all(lessThanEqual(vOrigin,hi));
  if(gl_FrontFacing==inside)discard;
  vec3 origin=inside?vOrigin:vUVW;
  float dist=max(.001,length(vP-cameraPosition));
  vec3 dir=(vP-cameraPosition)/dist;
  vec3 d=(vUVW-vOrigin)/dist;
  vec3 end=mix(origin-lo,hi-origin,step(vec3(0.),d))/max(abs(d),vec3(1.e-10));
  float nearMix=1.-smoothstep(1900.,7700.,vData.z);
  float count=floor(mix(uSamples*.50,uSamples,nearMix)+.5);
  float stepLen=min(end.x,min(end.y,end.z))/count;
  float rnd=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  float first=(.13+.74*fract(rnd+uCloudJitter))*stepLen;
  float depthMoment=0.;
  vec3 p=origin+d*first;
  float range=(inside?0.:dist)+first;
  float trans=1.;
  vec3 light=vec3(0.);
  float side=sat(.5+1.78*vSun.x);
  float overhead=smoothstep(.17,1.12,vSun.y);
  vec3 beam=vec3(overhead,(1.-overhead)*vec2(1.-side,side));
  vec2 phase=vData.w*vec2(1.31,.79);
  for(int i=0;i<36;i++){
    if(float(i)>=count||trans<.015)break;
    // A rising, sheared displacement shared with the CPU contact field.
    float wave=6.283185*vData.w+uTime*.154;
    float lift=sin(7.*p.x+4.*p.z+wave);
    vec3 q=p+nearMix*vec3(.012*(p.y-.5)*sin(wave),-.015*lift,.009*cos(6.*p.y-wave));
    vec4 cell=textureLod(uField,atlasUV(q),0.);
    if(cell.x>.006){
      if(uSegments>0&&range<440.)cell.x*=rolledMist(cameraPosition+range*dir);
      float direct=dot(cell.gba,beam);
      float rho=cell.x;
      if(uLow>.5&&nearMix>.48){
        float billow=textureLod(uNoise,q.xy*1.85+q.z*.74+phase+vec2(.003,-.005)*uTime,1.8).r;
        rho*=.57+.79*billow;
        direct=sat(direct+.17*(billow-.54));
      }
      if(uLow<.5){
        // Fine erosion is attached to the sampled volume, not its proxy face.
        vec2 uv=q.xy*vec2(1.8,1.18)+q.z*vec2(.73,-.48)+phase;
        vec2 eddy=textureLod(uNoise,uv+vec2(.0022,-.0045)*uTime,1.25).rg;
        float lace=textureLod(uNoise,q.zy*3.7+phase.yx+eddy*.037+vec2(.00042,.00067)*uTime,.85).r;
        rho=max(.0,rho+.091*(eddy.x-.58)+.072*(lace-.54));
        rho*=max(.15,1.+(eddy.x-.57)*1.64+(eddy.y-.406)*.8);
        // Reuse the full sunward sample. A clear gap can still be in
        // another lobe's shadow. Dense ridges scatter into the hollow
        // beneath them, while exposed edges pick up a narrow highlight.
        vec4 probe=textureLod(uField,atlasUV(q+vSun*.046),0.);
        float slope=cell.r-probe.r;
        float penumbra=dot(probe.gba,beam)*(1.-.39*probe.r);
        direct=mix(direct,penumbra,.32)+.16*slope-.09*cell.r;
        if(nearMix>.45){
          vec4 outer=textureLod(uField,atlasUV(q+vSun*.108),0.);
          float bounce=sqrt(max(.0,dot(outer.gba,beam)))*(.46+.54*cell.g);
          direct=mix(direct,direct*exp(-.95*probe.r-.44*outer.r)+.20*bounce,.67*nearMix);
        }
        float grain=.122*(lace-.54)+.136*(eddy.y-.406);
        direct=sat(direct+grain*(.42+.58*direct));
        cell.g=sat(.85*cell.g+.13*probe.g+.052*slope+.33*grain);
      }
      float weight=trans*(1.-exp(-rho*stepLen*.0056));
      light+=weight*vec3(cell.g,direct,p.y);
      depthMoment+=weight*range;
      trans-=weight;
    }
    p+=stepLen*d;
    range+=stepLen;
  }
  float alpha=1.-trans;
  if(alpha<.006)discard;
  #ifdef CLOUD_BUFFER
  gl_FragDepth=clamp(depthMoment/(alpha*32768.),0.,.99999);
  #endif
  light/=alpha;
  vec3 colour=scatterCloud(dir,light.x,light.y,light.z,alpha,vData.z);
  gl_FragColor=vec4(colour,alpha*fade*uClouds);
}`
export class CloudVolume {
  constructor(scene,light,n){
    const atlas=cloudField()
    this.density=atlas.field
    this.light=light
    this.trail=new CloudTrail()
    const boxes=Array.from({length:6},(_,i)=>occupiedBox(atlas.field,offset(i),width,height,depth,stride))
    const bounds={uBoxLo:{value:boxes.map(b=>new T.Vector3(...b.lo))},uBoxHi:{value:boxes.map(b=>new T.Vector3(...b.hi))}}
    const field=new T.Data3DTexture(atlas.field,width,height*2,depth*3)
    field.format=T.RGBAFormat
    field.magFilter=field.minFilter=T.LinearFilter
    field.needsUpdate=true
    // World constructs its distant material after this volume. Pass the
    // paired projections through the same lighting uniforms as the sun.
    const sheets=new T.DataTexture(atlas.sheets,width,height*12,T.RGBAFormat)
    sheets.magFilter=sheets.minFilter=T.LinearFilter
    sheets.needsUpdate=true
    light.u.uCloudSheets={value:sheets}
    const g=new T.InstancedBufferGeometry(),box=new T.BoxGeometry()
    g.index=box.index;g.attributes=box.attributes
    g.setAttribute('cloud',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    g.setAttribute('size',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    this.samples={value:36}
    const mat=light.material('uniform vec3 uSun;'+vertex,fragment,{uField:{value:field},uSamples:this.samples,uCloudJitter:{value:0},...bounds,...this.trail.uniforms},{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true})
    this.obj=new T.Mesh(g,mat);this.obj.renderOrder=5;this.obj.frustumCulled=false
    scene.add(this.obj)
  }
  haze(c,eye){
    const u=Math.cos(c.yaw||0),v=Math.sin(c.yaw||0)
    const dx=eye.x-c.wx,dz=eye.z-c.z
    let x=127*((dx*u+dz*v)/((c.n&1)?-c.w:c.w)+.5)
    let y=63*((eye.y-c.y)/(c.h*1.38)+.5)
    let z=63*((dz*u-dx*v)/(c.w*.61)+.5)
    const seed=c.w*.0137+c.h*1.38*.0271+c.z*.0198
    const phase=(seed-Math.floor(seed))*2*Math.PI+this.light.u.uTime.value*.154
    const k=1-T.MathUtils.smoothstep(Math.sqrt(c.d),1900,7700)
    const lift=Math.sin(7*x/127+4*z/63+phase)
    x+=127*k*.012*(y/63-.5)*Math.sin(phase)
    z+=63*k*.009*Math.cos(6*y/63-phase)
    y-=63*k*.015*lift
    if(x<0||x>=127||y<0||y>=63||z<0||z>=63)return 0
    const a=Math.floor(x),b=Math.floor(y),d=Math.floor(z)
    const start=offset(c.n>>1)
    let value=0
    for(let k=0;k<2;k++)for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const w=(1-Math.abs(x-a-i))*(1-Math.abs(y-b-j))*(1-Math.abs(z-d-k))
      value+=w*this.density[4*(start+a+i+width*(b+j)+stride*(d+k))]
    }
    return value/255
  }
  update(clouds,low,on){
    const g=this.obj.geometry,a=g.attributes
    this.obj.visible=on
    if(!on)return
    this.samples.value=low?18:36
    let n=0
    for(const c of clouds)if(c.d<11200**2){
      a.cloud.setXYZW(n,c.wx,c.y,c.z,c.n)
      a.size.setXYZW(n++,c.w,c.h*1.38,Math.cos(c.yaw||0),Math.sin(c.yaw||0))
    }
    g.instanceCount=n
    a.cloud.needsUpdate=a.size.needsUpdate=true
  }
}

