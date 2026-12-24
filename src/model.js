import {fittings,lettering} from './airframe.js'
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
 vLocal=position;
 vec3 p=position;
 float side=sign(p.x),w=abs(p.x);
 if(w>2.23&&abs(p.y)<.4){
   float edge=4.52-(w-1.33)*.17,hinge=edge-(1.-.112*(w-1.3))*1.97;
   if(p.z<edge+.15)p.y+=max(0.,p.z-hinge)*(.16*side*uStick.x-.082*uStick.z);
   else if(p.z>5.3)p.y+=max(0.,p.z-5.3-(w-1.3)*.352)*uStick.y*.19;
 }
 vP=(modelMatrix*vec4(p,1.)).xyz;
 vN=mat3(modelMatrix)*normal;
 vC=paint;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vN,vLocal;
varying vec4 vC;
uniform float uHeat;
uniform sampler2D uLetters;
vec3 label(vec3 base,vec2 uv,float row){
  if(min(uv.x,uv.y)<.0||max(uv.x,uv.y)>1.)return base;
  vec4 ink=texture2D(uLetters,vec2(uv.x,(uv.y+row)*.5));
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
  if(albedo.r>.82&&albedo.g<.33)albedo=vec3(1.,.324,.046);
  float seam=0.;
  if(vC.a<2.5){
    vec2 uv=vec2((s+p.y*.7)*1.54+.29,z*.76+.11);
    if(s>2.09&&p.y<.45){
      float t=clamp((s-1.24)/6.43,0.,1.);
      float chord=(z+4.30-t*5.97)/(8.82-7.*t);
      uv=vec2(t*6.1+.22,chord*4.37+.13);
      if(z>4.72)uv=vec2(s*1.83,(z-.52*s)*1.33);
      float access=edgeBox(vec2(s-3.02,z-1.21),vec2(.29,.43),.056);
      seam+=access*.45;
      seam+=.34*edgeBox(vec2(s-5.05,z-2.33),vec2(.26,.21),.068);
      seam+=.28*band(uv.y*2.,.006)*step(.79,chord);
      if(p.y>-.19&&z<3.9){
        vec2 tag=vec2((s-4.1)/1.91,(2.476-z)/.53)+.5;
        if(p.x<0.)tag.x=1.-tag.x;
        albedo=label(albedo,tag,0.);
      }
    }else if(s>1.88&&p.y>1.35){
      uv=vec2(p.y*1.82+.47,(z-.55*p.y)*1.053+.16);
      albedo=label(albedo,vec2((5.16-z)*sign(p.x*(s-1.52-1.62*(p.y-.24)/3.10))/1.67,(p.y-2.895)/.47)+.5,1.);
    }else if(z< -3.8&&s>.34){
      albedo=label(albedo,vec2((-6.4-z)*sign(p.x)/1.83,(p.y-.32)/.354)+.5,1.);
      seam+=.31*edgeBox(vec2(z+7.78,p.y-.18),vec2(.219,.114),.039);
    }
    float line=max(band(uv.x,.0029),band(uv.y,.0033));
    float rivet=band(uv.x+.028,.009)*band(uv.y*10.,.071)+band(uv.y+.022,.008)*band(uv.x*13.,.068);
    seam+=.111*line+.16*rivet;
    float pixels=max(fwidth(uv.x),fwidth(uv.y));
    seam*=1.-smoothstep(.046,.21,pixels);
    albedo*=1.-seam;
    albedo*=.947+.098*noise(uv*.35)+.085*(noise(floor(uv)*.21)-.47);
    albedo+=.051*(noise(vLocal.xz*1.56)-.51);
    albedo+=.034*band(uv.y+.009,.005);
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
  vec3 colour=albedo*(ambient*occ*(.93+.07*lit)+uWarm*(lit*nl*.53+.028))*(.84+.21*uWarm.z);
  colour+=lit*uWarm*(nl*.06+spec*(.47+.53*metal));
  float gloss=pow(H,412.)*.36+pow(H,29.)*.074;
  colour+=lit*uRadiance*gloss;
  colour=mix(colour,reflection,.062+.245*metal+.36*fres);
  if(metal>.5&&z>5.41&&s<1.87){
    float hot=smoothstep(5.52,7.08,z);
    colour*=mix(vec3(.879,.91,1.),vec3(1.16,.943,.793),hot);
    colour+=.103*(noise(vec2(atan(p.y,s-1.),p.z)*vec2(.14,.81))-.51);
  }
  colour+=vec3(1.,.85,.64)*.17*fres*max(dot(N,L)+.4,0.);
  if(glass>.5){
    vec3 tint=mix(vec3(.012,.051,.066),vec3(.09,.198,.23),sky);
    vec3 coating=mix(vec3(.64,.861,.91),vec3(1.18,.797,.435),smoothstep(.065,.7,fres+.26*(R.y+.4)));
    colour=mix(tint,reflection*coating,.42+.54*fres);
    colour+=lit*uWarm*(spec*.87+pow(sat(dot(R,L)),62.));
    colour+=vec3(.33,.163,.054)*pow(1.-abs(R.y),8.);
    colour+=vec3(.09,.14,.184)*noise(R.xy*.57)*smoothstep(.05,.22,R.y);
  }else if(vC.a>4.5&&vC.a<5.5){
    float radius=length(vec2((s-1.)/.50,p.y/.40));
    colour=mix(vec3(.093,.035,.027),vec3(1.,.223,.025),.37+uHeat*.61);
    colour+=vec3(1.,.58,.16)*pow(sat(1.-radius),2.)*(.55+uHeat*2.);
    colour+=vec3(.55,.38,.14)*smoothstep(.77,.94,radius);
    float angle=atan(p.y,s-1.);
    colour*=.68+.32*abs(cos(angle*19.+radius*2.))*smoothstep(.29,.9,radius);
    colour+=vec3(.63,.176,.04)*exp(-abs(radius-.77)*37.);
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
  gl_FragColor=vec4(colour,glass>.5?.49+.49*fres:1.);
}`
function streak(light,side){
  const g=new T.PlaneGeometry(1,1,2,48)
  const pos=g.attributes.position,uv=g.attributes.uv
  for(let i=0;i<pos.count;i++){
    const t=uv.getY(i),x=uv.getX(i)-.5
    pos.setXYZ(i,side*(7.44-.64*t)+x*(.045+t*.86),-.21-.58*t-2.9*t*t,3.3+t*43)
  }
  g.computeBoundingSphere()
  const mat=light.material(`
    varying vec2 vUv;
    void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
  `,`
    varying vec2 vUv;
    uniform float strength;
    void main(){
      float t=vUv.y;
      float a=pow(max(0.,sin(vUv.x*3.141593)),2.)*pow(1.-t,2.)*(.39+noise(vec2(t*.84-uTime*.23,vUv.x*.3)));
      gl_FragColor=vec4(1.,.962,.9,a*strength);
    }
  `,{strength:{value:0}},{transparent:true,depthWrite:false})
  const mesh=new T.Mesh(g,mat);mesh.renderOrder=7;return mesh
}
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
    const uniforms={uHeat:{value:.5},uStick:{value:new T.Vector3()},uLetters:{value:lettering()}}
    const m=this.material=light.material(vertex,fragment,uniforms)
    const hull=convert(arc),window=splitGlass(hull)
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
    this.gear=new T.Mesh(convert(gear),m)
    this.trails=[-1,1].map(s=>streak(light,s))
    this.root.add(this.model,this.gear,...this.trails)
    const n=96,img=new Uint8Array(n*n)
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
      let d=Math.hypot(i-47.5,j-47.5)/48
      img[j*n+i]=255*Math.max(0,Math.exp(-d*d*7)-.001)
    }
    const t=new T.DataTexture(img,n,n,T.RedFormat);t.needsUpdate=true;t.magFilter=T.LinearFilter
    this.glows=[]
    for(const s of [-1,1]){
      const glow=new T.Mesh(new T.PlaneGeometry(4.9,4.2),light.material(`
        varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
        `,`uniform sampler2D aura;uniform float power;varying vec2 vUv;
        void main(){gl_FragColor=vec4(1.,.276,.036,texture2D(aura,vUv).r*power);}`,
      {aura:{value:t},power:{value:1}},{blending:T.AdditiveBlending,depthWrite:false,transparent:true,side:T.FrontSide}))
      glow.position.set(s,0,7.15);glow.renderOrder=9;this.root.add(glow)
      this.glows.push(glow)
    }
    scene.add(this.root)
  }
  pose(f,preview,blend=1){
    const obj=this.root
    obj.position.copy(f.p);obj.quaternion.copy(f.q)
    if(preview&&!f.ground){
      obj.rotateZ((f.route===1?.31:-.33)*blend)
      obj.rotateX(.122*blend)
    }
    const heat=f.power*(f.ground?.17:1)
    this.material.uniforms.uHeat.value=heat
    this.material.uniforms.uStick.value.set(f.stickRoll,f.stickPitch,+f.airbrake)
    if(this.vectors.visible){
      for(let i=0;i<2;i++){
        const arrow=this.vectors.children[i]
        const force=i?f.rightLift:f.leftLift
        arrow.setLength(.35+Math.min(6,Math.abs(force)*.000072),.55,.25)
        arrow.rotation.z=force<0?Math.PI:0
      }
      this.drag.setLength(.35+Math.min(7,Math.abs(f.dragForce)*.00015),.65,.34)
    }
    for(const g of this.glows)g.material.uniforms.power.value=.14+heat*.92
    for(const w of this.trails)w.material.uniforms.strength.value=f.ground?0:preview?.77:Math.min(1,.14+Math.abs(f.bank)*.78)
    this.gear.visible=f.gear>.01
    this.gear.scale.y=Math.max(.01,f.gear)
    this.gear.position.y=-.24*(1-f.gear)
  }
}
