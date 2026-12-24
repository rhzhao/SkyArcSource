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
varying vec3 vP,vN,vLocal;varying vec4 vC;
void main(){
 vLocal=position; vP=(modelMatrix*vec4(position,1.)).xyz;
 vN=mat3(modelMatrix)*normal;
 vC=paint;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vN,vLocal;
varying vec4 vC;
uniform float uHeat;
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
    vec2 uv=vec2(s+z*.05,z-p.y*.37);
    float chord=z-s*.56;
    if(s>2.15&&p.y<.45){
      uv=vec2(s*.64+.15,chord*.47);
    }else{uv=vec2((s+p.y*.7)*1.54+.29,z*.76+.11);}
    float line=max(band(uv.x,.0015),band(uv.y,.001));
    float rivet=band(uv.x+.023,.004)*band(uv.y*10.,.026);
    seam=.108*line+.12*rivet;
    albedo*=1.-seam*.65;
    albedo*=.969+.053*noise(uv*.35);
  }
  float fres=pow(1.-nv,3.);
  float H=sat(dot(normalize(V+L),N));
  float lit=1.-castShadow(vP+N*.022);
  float spec=pow(H,mix(82.,265.,metal))*.78+pow(H,20.)*.12;
  vec3 reflection=mix(vec3(.095,.17,.18),atmosphere(R),smoothstep(-.18,.09,R.y));
  float sky=.52+.48*N.y;
  float occ=1.-.24*exp(-abs(s-1.55)*3.)*smoothstep(.6,2.5,z)*(1.-smoothstep(.24,1.1,h));
  occ*=1.-.28*exp(-abs(s-.89)*5.)*smoothstep(1.,3.,z)*(1.-smoothstep(.26,.86,h));
  vec3 ambient=mix(vec3(.26,.34,.42),vec3(.851,.886,.89),sky);
  vec3 colour=albedo*(ambient*occ*(.93+.07*lit)+uWarm*(lit*nl*.53+.028))*(.84+.21*uWarm.z);
  colour+=lit*uWarm*(nl*.06+spec*(.47+.53*metal));
  colour=mix(colour,reflection,.04+.16*metal+.245*fres);
  colour+=vec3(1.,.85,.64)*.17*fres*max(dot(N,L)+.4,0.);
  if(glass>.5){
    vec3 tint=mix(vec3(.019,.051,.087),vec3(.122,.257,.36),sky);
    colour=mix(tint,reflection*vec3(.85,.91,1.),.17+.63*fres);
    colour+=vec3(1.,.638,.22)*(.39*fres+.24*smoothstep(-.2,.35,R.y)*(.65+R.x*.52));
    colour+=lit*uWarm*(spec*.61+pow(sat(dot(R,L)),42.));
    colour+=vec3(.38,.22,.085)*pow(1.-abs(R.y),7.);
    colour+=vec3(.21,.25,.285)*noise(R.xy*.57)*smoothstep(.05,.22,R.y);
    colour*=.94+.06*smoothstep(-.12,.39,R.y);
  }else if(vC.a>4.5&&vC.a<5.5){
    float radius=length(vec2((s-1.)/.50,p.y/.40));
    colour=mix(vec3(.093,.035,.027),vec3(1.,.223,.025),.37+uHeat*.61);
    colour+=vec3(1.,.58,.16)*pow(sat(1.-radius),2.)*(.55+uHeat*2.);
    colour+=vec3(.55,.38,.14)*smoothstep(.77,.94,radius);
  }else if(vC.a>3.5&&vC.a<4.5){
    colour=albedo*2.5;
  }
  // Gentle highlight rolloff preserves the white lacquer in midday sun.
  if(vC.a<3.5){
    colour+=vec3(.154,.108,.062)*pow(1.-nv,2.)*(.34+.66*lit);
    colour+=vec3(.093,.047,.016)*exp(-abs(R.y)*9.4)*(.45+max(0.,dot(R,L)));
    colour=min(colour,vec3(.795)+.225*(1.-exp(-max(vec3(0.),colour-.795)*4.44)));
  }
  gl_FragColor=vec4(colour,1.);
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
export class Plane {
  root=new T.Group()
  constructor(scene,light){
    const m=this.material=light.material(vertex,fragment,{uHeat:{value:.5}})
    this.model=new T.Mesh(convert(arc),m)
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
    for(const g of this.glows)g.material.uniforms.power.value=.14+heat*.92
    for(const w of this.trails)w.material.uniforms.strength.value=f.ground?0:preview?.77:Math.min(1,.14+Math.abs(f.bank)*.78)
    this.gear.visible=f.gear>.01
    this.gear.scale.y=Math.max(.01,f.gear)
    this.gear.position.y=-.24*(1-f.gear)
  }
}
