import * as T from 'three'
import data from '../assets/terrain.bin'
import vapour from '../assets/clouds.bin'
import {groundSource} from './ground.js'
import {tex,pass} from './lighting.js'
export const {ground,node,floor}=groundSource(data)
export function random(seed){
  return ()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
}
const rockVertex=`
varying vec3 vP,vN;
void main(){
  vP=position;vN=normal;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const rock=`
varying vec3 vP,vN;
void main(){
  if(vP.y<-.6) discard;
  vec3 p=vP,N=normalize(vN);
  float dist=distance(cameraPosition,p);
  vec2 uv=p.xz+vec2(.43,.83)*p.y;
  vec4 a=texture2D(uNoise,uv*.00073);
  vec4 b=texture2D(uNoise,uv*.0038);
  vec4 c=texture2D(uNoise,uv*.018);
  vec4 grain=texture2D(uNoise,uv*.064);
  float n=a.r*.5+b.r*.27+c.g*.23;
  float m=a.g*.42+b.g*.31+c.r*.27;
  vec2 faceUV=vec2(p.x-p.z*.69,p.y+p.z*.28);
  vec4 face=texture2D(uNoise,faceUV*.005);
  float jagged=(face.g-.5)*.54+(face.b-.5)*.32;
  float relief=jagged*.57+(.5-n)*1.14+(.5-b.a)*.12+(.5-c.b)*.14;
  float slope=clamp(N.y+relief,.01,1.);
  vec3 hn=normalize(N+vec3(a.r-b.g,b.r-.48,c.g-b.r)*.39);
  float sun=max(.0,dot(hn,uSun));
  float s=shade(p);
  float cold=smoothstep(.82,1.,uWarm.b);
  float alpine=smoothstep(550.,1180.,p.y+n*280.);
  float snow=smoothstep(1080.,1260.,p.y+(slope-.72)*1130.+(m-.5)*810.+jagged*489.+(c.r-.5)*210.);
  snow*=smoothstep(.14,.61,slope);
  vec3 stone=mix(vec3(.185,.176,.159),vec3(.56,.527,.459),smoothstep(.20,.86,m));
  stone+=vec3(.8,.87,1.)*(n-.49)*.29;
  stone+=.185*jagged+.078*(a.a-.5)+.099*(b.b-.5)+.072*(grain.r-.5);
  vec3 green=mix(vec3(.072,.158,.14),vec3(.4,.435,.235),smoothstep(.29,.76,n+a.b*.18-.065));
  green+=.067*(grain.g-.5)+.085*(c.a-.5)+.036*(grain.a-.5);
  green=mix(green,vec3(.47,.42,.303),alpine*.66);
  float meadow=smoothstep(.39,.82,slope+m*.08-.045)*(1.-alpine);
  vec3 base=mix(stone,green,meadow);
  vec3 scarp=texture2D(uNoise,faceUV*vec2(.0013,.003)+n*.021).rgb;
  base*=1.+(.24*scarp.g+.174*face.g-.201)*(1.-meadow);
  base*=.93+.15*grain.b;
  base=mix(base,vec3(.69,.63,.49),1.-smoothstep(2.,14.,p.y+n*5.));
  float ice=smoothstep(.12,.92,n);
  base=mix(base,vec3(.91,.95,1.)*(.92+.09*ice),snow);
  vec3 amb=mix(vec3(.37,.50,.648),vec3(.572,.686,.803),slope);
  amb*=.71+.30*uWarm.b;
  float unlit=mix(.8,1.,smoothstep(-.4,.77,dot(hn,uSun)));
  vec3 diffuse=amb*unlit+sun*uWarm*vec3(1.02,.96,.859)*(1.-s*(1.-.6*cold));
  vec3 col=base*diffuse;
  col*=1.-planeShadow(p)-cityShade(p)*.42;
  col*=1.-.14*smoothstep(.54,.79,noise(p.xz*.000115+uTime*.00049))*uClouds;
  gl_FragColor=vec4(air(col,p),1.);
}
`
const ocean=`
varying vec3 vP;
uniform sampler2D uDepth;
void main(){
  vec3 p=vP;vec3 delta=cameraPosition-p;
  vec3 eye=normalize(delta);float dist=length(delta);
  vec2 q=p.xz;
  float t=uTime;
  vec4 swell=texture2D(uNoise,q*vec2(.00058,.00114)+vec2(.023,.31)+.00067*t);
  vec4 a=texture2D(uNoise,q*vec2(.006,.012)+vec2(.003,-.0022)*t);
  vec4 b=texture2D(uNoise,q*vec2(.011,.029)+vec2(.002,.003)*t+.087*swell.rr);
  vec4 c=texture2D(uNoise,q*vec2(.029,.069)-vec2(.007,.004)*t);
  float lines=(a.r-.49)*.4+(swell.g-.51)*.32+(b.r-.5)*.22+(c.r-.5)*.19;
  vec3 norm=normalize(vec3((a.g+b.g+swell.r-1.47)*.096,1.,lines*.36));
  vec3 ray=reflect(-eye,norm);
  float f=pow5(1.-max(0.,dot(eye,norm)));
  float spec=clamp(dot(ray,uSun),0.,1.);
  float land=texture2D(uDepth,(q/32.+512.5)/1025.).r;
  vec3 water=mix(vec3(.026,.227,.316),vec3(.028,.55,.556),smoothstep(.28,.986,land));
  water+=vec3(.018,.055,.064)*(swell.r-.5)*1.8;
  water*=.56+.42*uWarm.b;
  float glint=clamp(dot(normalize(eye+uSun),norm),0.,1.);
  vec3 reflection=atmosphere(vec3(ray.x,max(.15,ray.y),ray.z));
  reflection=mix(reflection,vec3(.168,.31,.354),land*.71);
  vec3 col=mix(water,reflection,.21+f*.46)+vec3(.4,.52,.51)*lines;
  col+=uRadiance*(.17*pow(spec,21.)+.46*pow(spec,108.)+2.15*pow(glint,680.));
  col+=vec3(.4,.57,.55)*smoothstep(.888,1.,land)*smoothstep(.25,.73,b.r+lines);
  col*=1.-planeShadow(p);
  gl_FragColor=vec4(air(col,p),1.);
}
`
const skyFrag=`
varying vec3 vP;
void main(){
  vec3 dir=normalize(vP-cameraPosition);
  vec3 col=atmosphere(dir);
  vec2 cloudUV=dir.xz/max(.064,dir.y+.035);
  vec2 wisp=cloudUV*vec2(.023,.041)+vec2(uTime*.00049,.7);
  float n=noise(wisp+noise(wisp*.37)*.192)*.74+noise(wisp*3.)*.26;
  float high=smoothstep(.44,.74,n)*smoothstep(.04,.26,dir.y)*uClouds;
  col=mix(col,vec3(.99,.93,.887),high*.47);
  gl_FragColor=vec4(col,1.);
}
`
const cloudVertex=`
varying vec2 vUv;
varying vec3 vP;
attribute vec4 cloud;
attribute vec2 size;
void main(){
  vec3 w=cloud.xyz; w.x+=mod(uTime*.0001,1.)*14500.;
  vec3 look=normalize(cameraPosition-w);
  vec3 right=normalize(cross(vec3(0,1,0),look));
  vec3 up=cross(look,right);
  vP=w+right*position.x*size.x+up*position.y*size.y;
  vUv=vec2(uv.x,uv.y*.5+cloud.w*.5);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const cloudFrag=`
uniform sampler2D uVapour;
varying vec2 vUv;
varying vec3 vP;
void main(){
  vec2 duv=vUv*vec2(1.,2.);
  vec3 churn=texture2D(uNoise,duv*.97+uTime*.00055).rgb;
  vec2 lookup=vUv+(churn.rg-.5)*vec2(.021,.014);
  lookup.y=clamp(lookup.y,floor(vUv.y*2.)*.5+.003,floor(vUv.y*2.)*.5+.497);
  vec2 d=texture2D(uVapour,lookup).rg;
  d.r+=(churn.r-.46)*.29+(churn.b-.5)*.055;
  d.g=smoothstep(.01,1.,d.g+(churn.g-.53)*.21)*.97;
  if(d.g<.012)discard;
  vec3 look=normalize(vP-cameraPosition);
  float back=max(0.,dot(look,uSun));
  float len=length(vP-cameraPosition);
  float sun=pow5(back);
  vec3 bottom=mix(vec3(.41,.504,.631),vec3(.67,.701,.766),uWarm.z);
  vec3 top=mix(vec3(1.075,1.055,1.02),vec3(1.22,.938,.748),uStrength*.68);
  vec3 col=mix(bottom,top,smoothstep(.05,.94,d.r));
  col+=uRadiance*sun*(.097+pow(1.-d.g,.5)*.59);
  col=mix(col,horizon(look),smoothstep(3000.,27000.,len)*.69);
  float alpha=d.g*mix(.66,1.,smoothstep(900.,2380.,vP.y))*smoothstep(80.,740.,len)*(1.-smoothstep(16000.,23700.,len));
  gl_FragColor=vec4(col,alpha*uClouds);
}
`
const indexPool=new Map()
function indices(step){
  if(indexPool.has(step))return indexPool.get(step)
  const ix=[]
  for(let j=0;j<64;j+=step)for(let i=0;i<64;i+=step){
    let a=i+j*65,b=a+step,c=a+step*65,d=c+step
    ix.push(a,c,b,c,d,b)
  }
  for(let e=0;e<4;e++)for(let i=0;i<64;i+=step){
    const a=[i,4160+i,i*65,64+i*65][e],b=a+step*(e<2?1:65),c=4225+65*e+i
    ix.push(a,b,c,b,c,c+step)
  }
  const attr=new T.Uint16BufferAttribute(ix,1)
  indexPool.set(step,attr)
  return attr
}
function patch(ox,oz,material){
  const g=new T.BufferGeometry(),a=new Float32Array(4485*3),b=new Float32Array(a.length)
  let max=-Infinity
  for(let j=0;j<=64;j++)for(let i=0;i<=64;i++){
    const x=i+ox,z=j+oz,k=(j*65+i)*3
    a[k]=(x-512)*32;a[k+1]=node(x,z);a[k+2]=(z-512)*32
    max=Math.max(max,a[k+1])
    const u=node(x-1,z)-node(x+1,z),v=node(x,z-1)-node(x,z+1)
    const l=Math.hypot(u,64,v)
    b[k]=u/l;b[k+1]=64/l;b[k+2]=v/l
  }
  if(max<0)return
  // Downward skirts overlap adjacent, coarser tiles. Never modify the actual surface height.
  for(let e=0;e<4;e++)for(let i=0;i<=64;i++){
    const k=(4225+65*e+i)*3,j=[i,i+4160,i*65,64+i*65][e]*3
    for(let c=0;c<3;c++){a[k+c]=a[j+c]-(c===1?310:0);b[k+c]=b[j+c]}
  }
  g.setAttribute('position',new T.BufferAttribute(a,3))
  g.setAttribute('normal',new T.BufferAttribute(b,3))
  g.setIndex(indices(4));g.computeBoundingSphere()
  return new T.Mesh(g,material)
}
export class World{
  patches=[]; low=false
  constructor(scene,light){
    this.light=light
    const terrain=light.material(rockVertex,rock)
    const depth=new Uint8Array(1025**2)
    for(let j=0;j<1025;j++)for(let i=0;i<1025;i++)depth[j*1025+i]=Math.max(0,Math.min(255,(node(i,j)+140)*255/140))
    for(let z=0;z<1024;z+=64)for(let x=0;x<1024;x+=64){
      const p=patch(x,z,terrain)
      if(p){this.patches.push(p);scene.add(p)}
    }
    const sea=new T.Mesh(new T.PlaneGeometry(60000,60000).rotateX(-Math.PI/2),light.material(pass,ocean,{uDepth:{value:tex(depth,1025,T.RedFormat)}}))
    sea.renderOrder=2;scene.add(sea)
    const sky=this.sky=new T.Mesh(new T.SphereGeometry(34000,40,28),light.material(pass,skyFrag,{}, {depthWrite:false,side:T.BackSide}))
    sky.renderOrder=3;scene.add(sky)
    const g=new T.InstancedBufferGeometry(),plane=new T.PlaneGeometry(1,1)
    g.index=plane.index;g.attributes=plane.attributes
    const rand=random(471)
    this.cloudData=[]
    for(let i=0;i<182;i++){
      const x=(rand()-.5)*46000,z=(rand()-.5)*46000
      let y=2410+rand()*1680,w=1750+rand()*4740
      if(i<58){ y=900+rand()*910;w=990+rand()*2080 }
      if(Math.hypot(x-740,z-1790)<4100 || y<ground(x,z)-220)continue
      this.cloudData.push({x,y,z,n:i%2,w,h:w*(.112+rand()*.23)})
    }
    this.cloudData.push({x:-2020,y:1170,z:740,n:1,w:3320,h:438},{x:-4250,y:1480,z:-3900,n:0,w:3990,h:715},{x:-1660,y:450,z:-3530,n:0,w:2150,h:279})
    const n=g.instanceCount=this.cloudData.length
    g.setAttribute('cloud',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    g.setAttribute('size',new T.InstancedBufferAttribute(new Float32Array(n*2),2))
    this.clouds=new T.Mesh(g,light.material('uniform float uTime;'+cloudVertex,cloudFrag,{uVapour:{value:tex(vapour,512,T.RGFormat)}},{transparent:true,depthWrite:false,side:T.FrontSide}))
    this.clouds.frustumCulled=false;this.clouds.renderOrder=4;scene.add(this.clouds)
  }
  update(eye){
    this.sky.position.copy(eye)
    for(const p of this.patches){
      const b=p.geometry.boundingSphere
      const d=Math.hypot(b.center.x-eye.x,b.center.z-eye.z)
      p.visible=d<17400
      if(p.visible)p.geometry.setIndex(indices(d<3000?1:d<(this.low?4250:6800)?2:d<10200?4:8))
    }
    const a=this.clouds.geometry.attributes
    for(const c of this.cloudData)c.d=(eye.x-c.x)**2+(eye.y-c.y)**2+(eye.z-c.z)**2
    this.cloudData.sort((p,q)=>q.d-p.d)
    this.cloudData.forEach((c,i)=>{a.cloud.setXYZW(i,c.x,c.y,c.z,c.n);a.size.setXY(i,c.w,c.h)})
    a.cloud.needsUpdate=a.size.needsUpdate=true
    this.clouds.visible=this.light.u.uClouds.value>.01
  }
}
