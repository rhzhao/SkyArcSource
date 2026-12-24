import * as T from 'three'
import {emitPass} from './seaPass.js'

// Each birth is fixed to a crest in world space. The same packet feeds a
// rolling mesh, sixteen ballistic droplets and two expanding volumes.
const setup=`
attribute vec4 birth,jet,impulse;
uniform float uTime;
varying vec3 vP;
varying vec2 st;
varying vec4 vData;
float randSpray(float seed){return fract(43.183*fract(.023723*seed+.01971*seed*seed));}
void main(){
  vec2 side=jet.xy,along=vec2(-side.y,side.x)*impulse.w;
  float age=max(0.,uTime-birth.w),power=jet.z,seed=jet.w;
  float wake=impulse.x,slip=impulse.y;
  float kick=power*(.38+.81*wake);
  float swing=.32+.68*impulse.z;
  float spray=kick*swing;
  float gust=1.+.69*slip;
  float vis=smoothstep(.005,.24,power);
  float alpha=0.;
  vec2 wind=vec2(2.81,.87);
  vec3 base=birth.xyz;
  st=position.xy;
  vP=base;
  vData=vec4(0.);
`
const end=`
  vData.x=alpha*vis;
  gl_Position=vData.x<.001?vec4(2.,2.,2.,1.):projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const head=`
varying vec3 vP;
varying vec2 st;
varying vec4 vData;
vec3 sprayLight(float amount){
  vec3 view=normalize(vP-cameraPosition);
  float sun=pow5(max(dot(view,uSun),0.));
  return mix(vec3(.31,.59,.67),vec3(.915,.981,1.),amount)*(.45+.57*uWarm)+sun*uRadiance*.55;
}
`

// A changing arc in the vertical plane perpendicular to the flight path.
// The lip keeps travelling out as the underside of the sheet falls back.
const curl=setup+`
  float u=st.y*.5+.5;
  float f=1.-exp(-age*21.2);
  float tear=sin(5.1*st.x+seed*1.41)+.48*sin(11.*st.x-seed);
  float a=u*(1.72+f*1.38+.33*tear+.22*wake);
  float r=(.53+10.83*spray)*(.88+.12*cos(3.*st.x+seed))*f*(1.-smoothstep(.089,.34,age));
  float dx=gust*(f*(.57+1.7*kick)+r*(1.-cos(a))*.94)+age*(5.+5.*kick);
  float h=r*(sin(a)+.25*u+.092*tear*u)-age*age*13.8-.12;
  vec2 p=side*dx+along*(st.x*(2.+1.28*u)+f*(1.75-1.4*u))+wind*age*.46;
  vP+=vec3(p.x,h,p.y);
  alpha=smoothstep(.002,.036,age)*(1.-smoothstep(.085,.27,age))*min(1.,.22+1.38*kick);
  vData.yzw=vec3(seed*.073,u,age);
`+end
const curlFrag=head+`
void main(){
  float u=vData.z;
  vec2 coord=st*vec2(.108,.169)+vec2(vData.y,-.22*vData.w);
  vec3 lace=texture2D(uNoise,coord).rgb;
  float pores=texture2D(uNoise,coord*2.73).r;
  float fringe=lace.x*.47+lace.y*.29+pores*.24;
  float edge=1.-smoothstep(.29,.99,abs(st.x)+.68*(.45-lace.z));
  float body=smoothstep(.005,.27,u)*(1.-smoothstep(.74,1.01,u+(.51-lace.g)*.46));
  float wet=.06+.94*smoothstep(.38,.64,fringe);
  float foam=smoothstep(.16,.82,u+.39*fringe);
  gl_FragColor=vec4(air(sprayLight(.36+.64*foam),vP),vData.x*edge*body*wet*.54);
}
`

const drops=setup+`
  float index=float(gl_InstanceID%16);
  float s=mod(seed,47.)+index*3.21;
  vec4 rnd=vec4(randSpray(s),randSpray(s+2.39),randSpray(s*.73+9.28),randSpray(s*1.59+1.67));
  float t=max(0.,age-.041*rnd.x);
  float airTime=(1.-exp(-4.9*t))/4.9;
  float vy=(6.+114.*spray)*(.33+.85*rnd.y);
  float vx=gust*(13.+77.*kick)*(.42+.84*rnd.x);
  float h=vy*airTime-6.9*t*t;
  vec2 speed=side*vx+along*(rnd.z-.28)*17.;
  vec2 p=speed*airTime+wind*t*t+along*(rnd.w-.5)*4.2+side*rnd.z;
  vec3 vel=vec3(speed.x,vy,speed.y)*exp(-4.9*t)-vec3(0.,13.8*t,0.);
  vec2 projected=(mat3(viewMatrix)*vel).xy;
  vec2 axis=normalize(projected+vec2(.0001,0.));
  vec2 right=vec2(axis.y,-axis.x);
  float size=(.016+.069*rnd.z*rnd.z)*(1.+t*.86);
  vec2 offset=st.x*right*size+st.y*axis*(size+.0041*length(projected));
  vP+=vec3(p.x,h,p.y)+vec3(offset,0.)*mat3(viewMatrix);
  alpha=smoothstep(.0,.022,t)*(1.-smoothstep(.24,.54+.52*rnd.w,t))*smoothstep(-.2,.22,h);
  vData.yzw=vec3(rnd.w,t,rnd.y);
`+end
const dropFrag=head+`
void main(){
  float r=dot(st,st);
  float w=(1.-smoothstep(.07,.92,r))*(.47+.41*vData.y);
  gl_FragColor=vec4(air(sprayLight(.97)+vec3(.11),vP),w*vData.x);
}
`

// Integrate through ellipsoids along the view ray. The density field lives
// in world space, so moving the camera doesn't rotate the billows.
const fog=setup+`
  float i=float(gl_InstanceID%2);
  float q=mod(seed,57.);
  float a=randSpray(q+i*2.51),b=randSpray(q+7.42+i);
  float t=max(0.,age-.032*i-.009*b);
  float f=1.-exp(-12.5*t);
  float dx=(1.+2.35*i+a*5.+kick*(10.+13.*a))*gust*f+wind.x*t*(.39+.72*i);
  float h=f*(.97+spray*(4.+11.*b))*(1.-.18*i)+t*(.65+.79*b);
  float radius=(1.16+f*(2.38+kick*5.92)+t*(2.56+2.3*a))*(.62+.41*b);
  vec2 p=side*dx+along*(a-.5)*(5.+f*9.)+wind*t*(1.+t*.88);
  vec3 centre=base+vec3(p.x,h,p.y);
  vP=centre+vec3(st*radius,0.)*mat3(viewMatrix);
  alpha=smoothstep(.003,.06,t)*(1.-smoothstep(.09,1.27+b*.71,t));
  alpha*=min(1.,kick*2.6)*(.48+.43*a)/(1.+1.3*t);
  vData.yzw=vec3(radius,age,a);
`+end
const fogFrag=head+`
void main(){
  float r=1.-dot(st,st);
  if(r<.001)discard;
  float halfDepth=sqrt(r);
  vec3 view=normalize(vP-cameraPosition);
  float optical=0.;
  for(int j=0;j<5;j++){
    float z=(float(j)*.4-.8)*halfDepth;
    vec3 p=vP+view*(z*vData.y);
    p.xz-=vec2(3.2,.88)*vData.z;
    vec2 uv=vec2(p.x+.43*p.z,p.y-.67*p.z);
    vec3 large=texture2D(uNoise,uv*.0087+vData.w).rgb;
    vec2 small=texture2D(uNoise,(p.zy-p.xx*.57)*.028+large.xy*.009).gb;
    float wisps=smoothstep(.23,.71,dot(large,vec3(.23,.28,.15))+dot(small,vec2(.18,.16)));
    optical+=(r-z*z)*wisps*smoothstep(.0,1.2,p.y);
  }
  float alpha=1.-exp(-optical*.24*halfDepth*vData.x);
  gl_FragColor=vec4(air(sprayLight(.79+.12*st.y),vP),alpha);
}
`

export class FlightSpray{
  constructor(scene,light){
    const layer=(name,vertex,frag,n,order,shape=new T.PlaneGeometry(2,2))=>{
      const g=new T.InstancedBufferGeometry()
      g.setIndex(shape.index);g.setAttribute('position',shape.attributes.position)
      for(const key of ['birth','jet','impulse']){
        const a=new T.InstancedBufferAttribute(new Float32Array(576*4),4,false,n)
        g.setAttribute(key,a.setUsage(T.DynamicDrawUsage))
      }
      g.instanceCount=0
      const mesh=new T.Mesh(g,light.material(vertex,frag,{},{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true}))
      mesh.name='Spray • '+name
      mesh.renderOrder=order;mesh.frustumCulled=false;mesh.visible=false
      scene.add(mesh)
      return mesh
    }
    this.layers=[
      layer('Curls',curl,curlFrag,1,7,new T.PlaneGeometry(2,2,6,10)),
      layer('Spindrift',drops,dropFrag,16,9),
      layer('Mist',fog,fogFrag,2,8)
    ]
  }
  update(pass,time,eye){
    let count=0
    const [source]=this.layers,attrs=source.geometry.attributes
    if(pass?.count)emitPass(pass,time,(x,z,h,nx,nz,t,power,seed,wake,slip,kick,side)=>{
      if((x-eye.x)**2+(z-eye.z)**2+eye.y**2>900**2)return
      attrs.birth.setXYZW(count,x,h,z,t)
      attrs.jet.setXYZW(count,nx,nz,power,seed)
      attrs.impulse.setXYZW(count,wake,slip,kick,side)
      count++
    })
    for(const mesh of this.layers){
      const g=mesh.geometry,attributes=g.attributes
      mesh.visible=count>0
      g.instanceCount=count*attributes.birth.meshPerAttribute
      if(count)for(const key of ['birth','jet','impulse']){
        const a=attributes[key]
        if(mesh!==source)a.array.set(attrs[key].array.subarray(0,count*4))
        a.clearUpdateRanges();a.addUpdateRange(0,count*4);a.needsUpdate=true
      }
    }
  }
}
