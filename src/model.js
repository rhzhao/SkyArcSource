import {paintScheme,planeStyles} from './livery.js'
export {planeStyles}
import {addCraftsmanship} from './livery-detail.js'
import {exhaust} from './plume.js'
import {curvedSurface} from './livery-curves.js'
import {fittings,lettering,wheels} from './airframe.js'
import * as T from 'three'
import arc from '../assets/arc.mesh'
import gear from '../assets/gear.mesh'
// Original SkyArc 0.7 mesh. Reflect Z into the web simulation's local frame.
// pos.w contains octahedral normals. paint.w selects a finish.
function convert(bytes){
  const [count,ni]=new Uint32Array(bytes.buffer,bytes.byteOffset,2)
  const src=new Float32Array(bytes.buffer,bytes.byteOffset+8,count*8)
  const pos=new Float32Array(count*3),paint=new Float32Array(count*4),normal=new Float32Array(count*3)
  for(let i=0;i<count;i++){
    const k=i*8,j=i*3,n=src[k+3]-2
    pos[j]=src[k];pos[j+1]=src[k+1];pos[j+2]=-src[k+2]
    if(n>=0){
      const a=(n%4096)/2047-1,b=Math.floor(n/4096)/2047-1,c=1-Math.abs(a)-Math.abs(b)
      const x=c<0?(1-Math.abs(b))*Math.sign(a):a,y=c<0?(1-Math.abs(a))*Math.sign(b):b
      const r=Math.hypot(x,y,c)
      normal[j]=x/r;normal[j+1]=y/r;normal[j+2]=-c/r
    }
    paint.set(src.subarray(k+4,k+8),i*4)
  }
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.BufferAttribute(pos,3))
  geo.setAttribute('paint',new T.BufferAttribute(paint,4))
  geo.setAttribute('normal',new T.BufferAttribute(normal,3))
  geo.setIndex(new T.BufferAttribute(new Uint16Array(bytes.buffer,bytes.byteOffset+8+count*32,ni),1))
  return geo
}
const vertex=`
attribute vec4 paint;
uniform vec3 uStick;
varying vec3 vP,vN,vLocal;varying vec4 vC;
void main(){
 vec3 p=position,n=normal;
 #ifdef USE_INSTANCING
   p=(instanceMatrix*vec4(p,1.)).xyz;
   mat3 frame=mat3(instanceMatrix);
   n=frame*(n/vec3(dot(frame[0],frame[0]),dot(frame[1],frame[1]),dot(frame[2],frame[2])));
 #endif
 vLocal=p;
 float side=sign(p.x),w=abs(p.x);
 if(w>2.23&&abs(p.y)<.4){
   float edge=4.52-(w-1.33)*.17,hinge=edge-(1.-.112*(w-1.3))*1.97;
   float slope=.16*side*uStick.x-.082*uStick.z;
   if(p.z>edge+.15){
     hinge=5.3+(w-1.3)*.352;
     slope=uStick.y*.19;
   }
   if(p.z>hinge){
     float a=smoothstep(2.23,2.86,w)*slope;
     p.y+=(p.z-hinge)*a;
     n.z-=a*n.y;
   }
 }
 vP=(modelMatrix*vec4(p,1.)).xyz;
 vN=mat3(modelMatrix)*n;
 vC=paint;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vN,vLocal;
varying vec4 vC;
uniform float uHeat,uBoost,uFlash;
uniform sampler2D uLetters;
${paintScheme}
vec3 label(vec3 base,vec2 uv,float row){
  if(min(uv.x,uv.y)<.0||max(uv.x,uv.y)>1.)return base;
  vec4 ink=texture2D(uLetters,vec2(uv.x,(1.-uv.y+row)*.25));
  return mix(base,ink.rgb,ink.a*.95);
}
float edgeBox(vec2 p,vec2 size,float r){
  vec2 t=abs(p)-size+r;
  float d=min(max(t.x,t.y),0.)+length(max(t,0.))-r;
  return 1.-smoothstep(.004,.004+max(.002,fwidth(d)),abs(d));
}
float band(float x,float width){
  return 1.-smoothstep(width,width+max(.0005,fwidth(x)),abs(fract(x+.5)-.5));
}
void main(){
  vec3 V=normalize(cameraPosition-vP);
  vec3 N=length(vN)<.1 ? normalize(cross(dFdx(vP),dFdy(vP))):normalize(vN);
  if(dot(V,N)<0.) N=-N;
  vec3 L=uSun,R=reflect(-V,N),p=vLocal;
  float s=abs(p.x),h=abs(p.y),z=p.z;
  float nv=sat(dot(N,V)),nl=sat(dot(N,L));
  float metal=1.-step(.35,abs(vC.a-2.)),glass=1.-step(.35,abs(vC.a-3.));
  vec3 albedo=vC.rgb;
  if(vC.a<2.5&&albedo.r>.82&&albedo.g<.33)albedo=vec3(1.,.363,.042);
  if(vC.a<1.5&&(albedo.r>.46||abs(albedo.r-.035)<.001))albedo=racingPaint(p,albedo);
  float seam=0.;
  if(vC.a<2.5){
    vec2 uv=vec2((s+p.y*.7)*1.54+.29,z*.76+.11);
    if(s>2.09&&p.y<.45){
      float leading=-4.30+(s-1.04)*.86;
      float trailing=4.52-(s-1.33)*.17;
      float chord=(z-leading)/(trailing-leading);
      uv=vec2((s-1.04)*.99+.27*chord,chord*4.37+.13);
      if(z>4.72){
        uv=vec2(s*1.83,(z-.52*s)*1.33);
        seam+=.37*edgeBox(vec2(s-2.788,z-5.864),vec2(.263,.129),.041);
      }else{
        seam+=.4*edgeBox(vec2(s-3.02,z-1.21),vec2(.29,.43),.056);
        seam+=.32*edgeBox(vec2(s-5.36,z-1.96),vec2(.21,.29),.068);
        seam+=.28*band(uv.y*2.,.006)*step(.79,chord);
        // One registration on the port wing, one wordmark to starboard.
        if(p.y>-.055*(s-3.8)-.055){
          vec2 tag=vec2((s-4.195)*sign(p.x)/2.13,(2.245-z)/.59)+.5;
          albedo=label(albedo,tag,step(p.x,0.));
        }
        float pin=abs(z-leading-.102*(trailing-leading));
        float hairline=1.-smoothstep(.008,.012+fwidth(pin)*.6,pin);
        albedo=mix(albedo,vec3(.984,.471,.108),hairline*.78*step(s,5.85)*(1.-step(.5,uStyle)));
      }
    }else if(s>1.88&&p.y>1.35){
      uv=vec2(p.y*1.82+.47,(z-.55*p.y)*1.053+.16);
      float face=sign(p.x*(s-1.52-1.62*(p.y-.24)/3.10));
      albedo=label(albedo,vec2((5.155-z)*face/1.63,(p.y-2.891)/.479)+.5,1.);
      albedo=label(albedo,vec2((5.598-z)*face/1.38,(p.y-1.959)/.59)+.5,2.);
    }else if(z< -3.8&&s>.34){
      albedo=label(albedo,vec2((-6.45-z)*sign(p.x)/1.956,(p.y-.364)/.417)+.5,3.);
      seam+=.31*edgeBox(vec2(z+7.78,p.y-.18),vec2(.219,.114),.039);
    }else if(z>-.8&&s<1.89&&p.y>.53){
      uv=vec2(s*1.91+.23,z*1.26+.32);
      seam+=.35*edgeBox(vec2(s-1.14,z-2.28),vec2(.285,.728),.18);
      seam+=.4*edgeBox(vec2(s-1.094,z-3.973),vec2(.279,.442),.083);
      seam+=.36*edgeBox(vec2(s,z-3.41),vec2(.24,.264),.076);
      float cap=length(vec2(s-1.11,z-3.956));
      seam+=.33*(1.-smoothstep(.006,.009+fwidth(cap),abs(cap-.119)));
    }
    float line=max(band(uv.x,.0029),band(uv.y,.0033));
    float rivet=band(uv.x+.028,.009)*band(uv.y*10.,.071)+band(uv.y+.022,.008)*band(uv.x*13.,.068);
    float pixels=max(fwidth(uv.x),fwidth(uv.y));
    float detail=1.-smoothstep(.038,.155,pixels);
    seam=sat((seam+.131*line+.235*rivet)*detail);
    albedo*=1.-.81*seam;
    albedo*=1.+.056*(noise(floor(uv)*.21)-.5);
    albedo+=.021*(noise(vLocal.xz*1.56)-.51);
    albedo+=.039*band(uv.y+.013,.004)*detail;
  }
  float fres=pow(1.-nv,3.);
  float H=sat(dot(normalize(V+L),N));
  float lit=1.-castShadow(vP+N*.022);
  float spec=pow(H,mix(82.,265.,metal))*.78+pow(H,20.)*.12;
  vec3 reflection=mix(vec3(.095,.17,.18),atmosphere(R),smoothstep(-.18,.09,R.y));
  if(glass>.5||metal>.5&&z>5.49&&nv<.45)reflection=bounce(vP,R,reflection);
  float sky=.52+.48*N.y;
  float occ=1.-.24*exp(-abs(s-1.55)*3.)*smoothstep(.6,2.5,z)*(1.-smoothstep(.24,1.1,h));
  occ*=1.-.28*exp(-abs(s-.89)*5.)*smoothstep(1.,3.,z)*(1.-smoothstep(.26,.86,h));
  vec3 ambient=mix(vec3(.26,.34,.42),vec3(.851,.886,.89),sky);
  ambient=diffuseGI(vP,N,ambient);
  vec3 colour=albedo*(ambient*occ*(.93+.07*lit)+uWarm*(lit*nl*.53+.028))*(.84+.21*uWarm.z);
  colour+=lit*uWarm*(nl*.06+spec*(.47+.53*metal));
  // Dual-width clear coat. The broad lobe carries the sky gradient through
  // a bank while the fine highlight breaks at a recessed panel border.
  float gloss=pow(H,416.)*.46+pow(H,30.)*.062;
  float polish=1.-.87*seam;
  colour+=lit*uRadiance*gloss*polish;
  colour=mix(colour,reflection,polish*(.068+.205*metal+.36*fres));
  colour+=vec3(.031,.045,.069)*polish*(1.-metal)*smoothstep(.18,.91,R.y);
  if(metal>.5&&z>5.41&&s<1.87){
    float hot=smoothstep(5.52,7.08,z);
    colour*=mix(vec3(.879,.91,1.),vec3(1.16,.943,.793),hot);
    vec2 q=vec2((s-1.)/.663,p.y/.54);
    float rim=length(q);
    float bore=(1.-smoothstep(.948,1.025,rim))*smoothstep(6.41,6.7,z);
    colour*=1.-.51*bore;
    vec3 glow=mix(vec3(1.,.315,.046),vec3(.47,.671,1.),uBoost);
    colour+=glow*(.085+.612*uHeat+.429*uBoost)*bore;
    // Cool reflected light grazes the lip and the back of each rib.
    float spill=exp(-abs(rim-1.01)*7.)*smoothstep(6.45,7.16,z);
    colour+=glow*spill*(.126*uHeat+.38*uBoost+.09*uFlash);
    float azimuth=atan(p.y,s-1.);
    float stria=texture2D(uNoise,vec2(azimuth*.058,p.z*.427)).b-.5;
    colour+=.066*stria*(.35+.65*hot);
    vec3 temper=mix(vec3(.034,.023,-.015),vec3(-.039,.005,.058),smoothstep(6.08,6.78,z));
    colour+=temper*(1.-bore)*smoothstep(5.58,5.79,z);
  }
  if(z>5.62&&s>1.85&&s<3.22){
    float tailLight=smoothstep(5.62,7.27,z)*exp(-1.91*(s-1.85));
    colour+=tailLight*mix(vec3(.127,.037,.015)*uHeat,vec3(.108,.142,.278),uBoost);
  }
  colour+=vec3(1.,.85,.64)*.17*fres*max(dot(N,L)+.4,0.);
  if(glass>.5){
    vec3 tint=mix(vec3(.012,.051,.066),vec3(.09,.198,.23),sky);
    vec3 coating=mix(vec3(.64,.861,.91),vec3(1.18,.797,.435),smoothstep(.065,.7,fres+.26*(R.y+.4)));
    float crown=smoothstep(.832,1.81,p.y);
    vec3 laminate=mix(vec3(.82,.937,1.13),vec3(1.05,.962,.883),crown);
    // Layered windscreen coating and a second narrow reflection at the
    // grazing angle. The raised frame has a matching dark perimeter seal.
    vec3 iridescence=vec3(.86,.952,1.074)+vec3(.166,.057,-.127)*smoothstep(.11,.74,1.-nv);
    float rail=1.-smoothstep(.009,.044,min(abs(z+3.5),abs(z+1.22)));
    colour=mix(tint,reflection*coating*laminate*iridescence,.42+.54*fres);
    colour+=vec3(.134,.206,.224)*exp(-abs(R.y-.046)*38.)*(.47+.53*crown);
    colour=mix(colour,vec3(.027,.042,.051),.63*rail);
    colour+=lit*uWarm*(spec*.87+pow(sat(dot(R,L)),62.));
    colour+=vec3(.33,.163,.054)*pow(sat(1.-abs(R.y)),8.);
    colour+=vec3(.09,.14,.184)*noise(R.xy*.57)*smoothstep(.05,.22,R.y);
  }else if(vC.a>4.5&&vC.a<5.5){
    vec2 q=vec2((s-1.)/.506,p.y/.409);
    float radius=length(q);
    float angle=atan(q.y,q.x);
    float pulse=1.+.039*sin(uTime*24.+p.x*6.)+.012*sin(uTime*31.);
    float core=exp(-abs(radius-.47)*12.)+.74*exp(-abs(radius-.833)*29.);
    float energy=(.121+.829*uHeat+.43*uBoost+.067*uFlash)*pulse;
    float ribs=.79+.21*cos(32.*angle+radius*3.);
    vec3 liner=mix(vec3(1.,.288,.059),vec3(.416,.568,1.),uBoost);
    colour=vec3(.107,.045,.033)+liner*energy*(.75+core)*ribs;
    colour+=vec3(1.,.855,.44)*energy*energy*core;
  }else if(vC.a>7.5){
    vec3 arc=mix(albedo,vec3(.36,.705,1.),uBoost);
    colour=vec3(.092,.07,.055)+arc*(.051+.421*uHeat+.819*uBoost+.142*uFlash);
  }else if(vC.a>6.5){
    colour=albedo*(.75+.618*sky+.65*lit*nl)+vec3(.108,.124,.136)*fres;
  }else if(vC.a>5.5){
    colour=albedo*(.55+2.1*step(.925,fract(uTime*.94)));
  }else if(vC.a>3.5&&vC.a<4.5){
    colour=albedo*2.5;
  }
  // Gentle highlight rolloff preserves the white lacquer in midday sun.
  if(vC.a<3.5){
    colour+=vec3(.154,.108,.062)*pow(1.-nv,2.)*(.34+.66*lit);
    colour+=vec3(.093,.047,.016)*exp(-abs(R.y)*9.4)*(.45+max(0.,dot(R,L)));
    colour=min(colour,vec3(.795)+.225*(1.-exp(-max(vec3(0.),colour-.795)*4.44)));
  }
  colour=mix(colour,vec3(.77,.845,.914),uMist*.23);
  gl_FragColor=vec4(colour,glass>.5?.49+.49*fres:1.);
}`
function splitGlass(hull){
  const paint=hull.attributes.paint,ix=hull.index.array
  const panes=[],solid=[]
  for(let i=0;i<ix.length;i+=3){
    const a=ix[i],b=ix[i+1],c=ix[i+2]
    const part=Math.abs(paint.getW(a)-3)<.3?panes:solid
    part.push(a,b,c)
  }
  const glass=new T.BufferGeometry()
  glass.attributes={...hull.attributes}
  glass.setIndex(panes);hull.setIndex(solid)
  return glass
}
export class Plane {
  root=new T.Group()
  constructor(scene,light){
    const output={uHeat:{value:.5},uBoost:{value:0},uFlash:{value:0},uReach:{value:.82}}
    const uniforms={...output,uStyle:{value:0},uStick:{value:new T.Vector3()},uLetters:{value:lettering()}}
    const m=this.material=light.material(vertex,fragment,uniforms)
    const hull=curvedSurface(convert(arc),true),window=splitGlass(hull)
    this.model=new T.Mesh(hull,m)
    const glazing=new T.Mesh(window,light.material(vertex,fragment,uniforms,{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true}))
    glazing.renderOrder=6
    this.details=new T.Mesh(fittings(),m)
    this.details.layers.enable(1)
    this.vectors=new T.Group();this.vectors.visible=false
    for(const side of [-1,1]){
      const a=new T.ArrowHelper(new T.Vector3(0,1,0),new T.Vector3(side*4,.1,.4),3.6,0x52e4d5,.8,.37)
      this.vectors.add(a)
    }
    this.drag=new T.ArrowHelper(new T.Vector3(0,0,1),new T.Vector3(0,.51,6.45),4,0xffb22f,.72,.42)
    this.vectors.add(this.drag)
    this.root.add(glazing,this.details,this.vectors)
    this.gear=wheels(convert(gear),m)
    this.lastTime=0
    this.root.add(this.model,this.gear)
    this.finishLOD=addCraftsmanship(this,hull,light,vertex,uniforms)
    this.glows=exhaust(light,output)
    this.root.add(...this.glows)
    this.effectTime=0
    scene.add(this.root)
  }
  setStyle(index){
    const u=this.material.uniforms
    const next=Math.max(0,Math.min(planeStyles.length-1,Math.trunc(Number(index)||0)))
    if(next!==u.uStyle.value){
      lettering(next,u.uLetters.value)
      u.uStyle.value=next
    }
    return next
  }
  pose(f,preview,blend=1){
    const obj=this.root
    obj.position.copy(f.p);obj.quaternion.copy(f.q)
    if(preview&&!f.ground){
      obj.rotateZ((f.route===1?.31:-.33)*blend)
      obj.rotateX(.122*blend)
    }
    const u=this.material.uniforms
    const heat=T.MathUtils.clamp(f.power,0,1)
    const boost=T.MathUtils.clamp(f.afterburn??0,0,1)
    const clock=u.uTime?.value??f.time
    const elapsed=Math.max(0,clock-this.effectTime)
    // A brief shimmer on ignition. The shared light clock freezes when paused.
    const rise=Math.max(0,boost-u.uBoost.value)
    const flash=f.time<this.lastTime?0:Math.min(1,u.uFlash.value*Math.exp(-elapsed*7.7)+rise*1.72)
    this.effectTime=clock
    u.uFlash.value=flash
    u.uHeat.value=heat
    u.uBoost.value=boost
    u.uReach.value=.48+1.21*heat*heat+boost*(5.31+.49*flash+.058*Math.sin(clock*19.))
    u.uStick.value.set(f.stickRoll,f.stickPitch,f.brakeRatio)
    if(this.vectors.visible){
      for(let i=0;i<2;i++){
        const arrow=this.vectors.children[i]
        const force=i?f.rightLift:f.leftLift
        arrow.setLength(.35+Math.min(6,Math.abs(force)*.000072),.55,.25)
        arrow.rotation.z=force<0?Math.PI:0
      }
      this.drag.setLength(.35+Math.min(7,Math.abs(f.dragForce)*.00015),.65,.34)
    }
    // Compress the oleo independently from the tire. Both parts then swing
    // around the upper pin. Driving this from gear travel also handles reversal.
    this.gear.visible=f.gear>.01
    const dt=T.MathUtils.clamp(f.time-this.lastTime,0,.08)
    this.lastTime=f.time
    const fold=1-T.MathUtils.smoothstep(f.gear,.015,.985)
    if(this.gear.visible)for(let i=0;i<3;i++){
      const leg=this.gear.children[i],[strut,wheel]=leg.children
      const length=i?1.33:1.43
      // Shorten at the end of travel so the paired hubs clear each other.
      const stroke=f.compression[i]-(i?0:.10)+.213*fold*fold
      strut.scale.y=1-stroke/length
      wheel.position.y=-length+stroke
      if(f.ground)wheel.rotation.x=(wheel.rotation.x-dt*f.speed/(i?.4:.3))%(2*Math.PI)
      leg.position.y=-.27+(i?.087:.204)*fold
      if(i)leg.rotation.z=(i===1?1:-1)*1.89*fold
      else leg.rotation.x=1.74*fold
    }
  }
}
