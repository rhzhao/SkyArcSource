import {radianceGLSL} from './irradiance.js'
import {cityCover} from './urbanGround.js'
import * as T from 'three'
import {forestCover} from './meadow.js'
import tile from '../assets/noise.bin'
import mask from '../assets/shadow.bin'
export function tex(data,n,format=T.RGBAFormat,repeat=false){
  const t=new T.DataTexture(data,n,n,format)
  t.wrapS=t.wrapT=repeat?T.RepeatWrapping:T.ClampToEdgeWrapping
  t.magFilter=T.LinearFilter;t.minFilter=T.LinearMipmapLinearFilter
  t.generateMipmaps=true;t.needsUpdate=true
  return t
}
export const skies=[
  {name:'金色时分',sun:[-.36,.136,-.96],deep:[.085,.28,.49],horizon:[.84,.86,.87],radiance:[1,.68,.33],warm:[1,.828,.64],strength:1,air:.98},
  {name:'晴空正午',sun:[-.49,.77,-.63],deep:[.039,.3,.60],horizon:[.77,.865,.95],radiance:[1,.94,.87],warm:[1,.976,.925],strength:.64,air:.81},
  {name:'蓝调暮色',sun:[-.32,.069,-.96],deep:[.068,.122,.315],horizon:[.835,.59,.555],radiance:[1,.39,.13],warm:[1,.59,.34],strength:1.12,air:1.21}
]
export class Lighting{
  constructor(){
    this.u={uGI:{value:1},uHasField:{value:0},uRoofField:{value:null},uIrradiance:{value:null},uLow:{value:0},uFlow:{value:new T.Vector4()},uMist:{value:0},uTrace:{value:0},uTerrain:{value:null},uAirportDepth:{value:null},uAirportMatrix:{value:new T.Matrix4()},uCityDepth:{value:null},uCityMatrix:{value:new T.Matrix4()},uShadowOn:{value:0},uLightMatrix:{value:new T.Matrix4()},uOcclusion:{value:null},uTime:{value:0},uNoise:{value:tex(tile,512,T.RGBAFormat,true)},uShade:{value:tex(mask,1024,T.RedFormat)},
      uPlane:{value:new T.Vector3()},uClouds:{value:1}}
    this.u.uBayDepth={value:null};this.u.uBayMatrix={value:new T.Matrix4()}
    this.u.uCityLand={value:cityCover()}
    this.u.uForestCover={value:forestCover()}
    this.set(0)
  }
  set(index){
    this.index=index
    for(const [name,v] of Object.entries(skies[index])){
      if(name==='name')continue
      const key='u'+name[0].toUpperCase()+name.slice(1)
      const entry=this.u[key]??={value:0}
      entry.value=Array.isArray(v)?new T.Vector3(...v):v
    }
    this.u.uSun.value.normalize()
  }
  material(vertexShader,fragmentShader,uniforms={},options={}){
    return new T.ShaderMaterial({vertexShader,fragmentShader:common+fragmentShader,uniforms:{...this.u,...uniforms},side:T.DoubleSide,...options})
  }
}
export const common=`
uniform vec4 uFlow;
uniform float uLow,uTime,uStrength,uAir,uClouds,uMist;
uniform vec3 uDeep,uHorizon,uRadiance,uSun,uWarm,uPlane;
uniform sampler2D uNoise,uShade;
float sat(float x){return clamp(x,0.,1.);}
float pow5(float a){return a*a*a*a*a;}
float noise(vec2 p){return texture2D(uNoise,p).r;}
float shade(vec3 p){return texture2D(uShade,p.xz/32768.+.5).r;}
vec3 horizon(vec3 rd){
  float d=max(0.,dot(rd,uSun));
  vec3 c=mix(uHorizon,vec3(1.,.915,.76),.35*uStrength*d*d);
  c+=uRadiance*(.14*pow5(d)+.065*d*d)*uStrength;
  return c;
}
vec3 atmosphere(vec3 d);
vec3 cloudLight(vec3 d){
  return mix(vec3(.74,.807,.881),vec3(1.,.979,.934),.27+.56*pow5(max(0.,dot(d,uSun))));
}
vec3 air(vec3 col,vec3 p){
  vec3 ray=p-cameraPosition;
  float dist=length(ray);vec3 d=ray/max(dist,.0001);
  float dust=uAir*(.65+.85*exp(-max(0.,p.y)*.00155));
  float lowAir=exp(-max(0.,.42*cameraPosition.y+.58*p.y)*.0024);
  float valley=lowAir*(1.-smoothstep(.055,.39,abs(d.y)));
  float fog=1.-exp(-pow(max(0.,dist*.000086*dust),1.26)-.22*valley*smoothstep(620.,7350.,dist));
  vec3 haze=mix(mix(vec3(.363,.43,.592),vec3(.352,.546,.724),uWarm.b),horizon(d),smoothstep(1200.,14400.,dist));
  haze+=uRadiance*(.42*pow5(max(0.,dot(d,uSun))))*uStrength*(1.-smoothstep(3000.,15500.,dist));
  col=mix(col,haze,sat(fog));
  if(dist>11500.)col=mix(col,atmosphere(d),smoothstep(11500.,16100.,dist));
  if(uMist>.001)col=mix(col,cloudLight(d),uMist*(1.-exp(-dist*.0025)));
  return col;
}
vec3 atmosphere(vec3 d){
  float a=max(0.,dot(uSun,d));
  vec3 c=mix(horizon(d),uDeep,1.-exp(-max(0.,d.y)*5.1));
  c+=uRadiance*(.105*pow(a,14.)+.19*pow(a,72.)+.44*pow(a,650.))*uStrength;
  // Solar aureole with a sharp core and broad forward-scattering fringe.
  float lobe=max(.0,1.-a);
  c+=uRadiance*(.23*exp(-lobe*470.)+.47*exp(-lobe*5600.));
  c+=vec3(1.,.98,.815)*(1.-smoothstep(.000021,.000046,lobe))*1.9;
  float dusk=1.-smoothstep(.04,.28,uSun.y);
  c+=vec3(.116,.026,.012)*exp(-pow(abs(d.y-.055)*9.,2.))*dusk*(.35+.65*a);
  c*=1.-.115*dusk*smoothstep(.24,.79,d.y);
  return mix(c,cloudLight(d),uMist);
}
uniform sampler2D uTerrain;
uniform float uTrace;
float altitude(vec2 xz){
  return dot(textureLod(uTerrain,(xz/32.+512.5)/1025.,0.).rg,vec2(4080.,15.9375))-256.;
}
${radianceGLSL}
// One bounded reflection ray against the packed world height field. Linear
// interpolation of the two unorm bytes is linear in decoded elevation too.
vec3 bounce(vec3 start,vec3 ray,vec3 sky){
  if(uTrace<.5||ray.y>.68)return sky;
  vec4 urban=traceBlocks(start,ray);
  if(urban.a>.0)return mix(sky,urban.rgb,urban.a);
  float t=20.,lo=0.;
  vec3 p;
  bool hit=false;
  for(int i=0;i<26;i++){
    p=start+ray*t;
    if(p.y>4000.||max(abs(p.x),abs(p.z))>16360.||t>12500.)break;
    float gap=p.y-max(0.,altitude(p.xz));
    if(gap<0.){hit=true;break;}
    lo=t;t+=max(24.+t*.181,min(695.,gap*.48));
  }
  if(!hit)return sky;
  for(int i=0;i<4;i++){
    float mid=(lo+t)*.5;
    p=start+ray*mid;
    if(p.y<max(0.,altitude(p.xz)))t=mid;else lo=mid;
  }
  p=start+ray*t;
  vec3 ground=mix(vec3(.058,.15,.118),vec3(.335,.318,.28),smoothstep(240.,1120.,p.y));
  ground=mix(ground,vec3(.845,.91,.98),smoothstep(1040.,1650.,p.y+noise(p.xz*.0008)*340.));
  ground*=.93-.43*shade(p);
  if(p.y<0.)ground=vec3(.044,.215,.279);
  return mix(ground,sky,.085+.915*smoothstep(550.,12300.,t));
}
uniform sampler2D uCityDepth,uAirportDepth,uBayDepth;
uniform mat4 uCityMatrix,uAirportMatrix,uBayMatrix;
// Bias the lookup according to receiver slope, with sub-texel interpolation
// between neighbouring depth comparisons for stable shadows in motion.
float sunShadow(sampler2D atlas,vec3 l,float size,float bias){
  vec3 uv=l*.5+.5;
  if(any(greaterThan(abs(uv-.5),vec3(.498))))return 0.;
  vec2 f=fract(uv.xy*size-.5),t=(floor(uv.xy*size-.5)+.5)/size;
  float sum=0.;
  for(int j=-1;j<=2;j++)for(int i=-1;i<=2;i++){
    vec2 k=vec2(float(i),float(j));
    vec2 w=clamp(2.-abs(k-f),0.,1.);
    float delta=uv.z-texture2D(atlas,t+k/size).r;
    sum+=w.x*w.y*smoothstep(bias,bias*2.25,delta);
  }
  return sum/9.;
}
float cityShade(vec3 p){
  if(p.z> -530.){
    if(p.z>4660.||abs(p.x-2490.)>2000.)return 0.;
    return sunShadow(uBayDepth,(uBayMatrix*vec4(p,1.)).xyz,2048.,.000244);
  }
  if(any(greaterThan(abs(p.xz-vec2(2530.,-3000.)),vec2(1960.,2860.))))return 0.;
  return sunShadow(uCityDepth,(uCityMatrix*vec4(p,1.)).xyz,2560.,.000208);
}
float airportShade(vec3 p){
  if(any(greaterThan(abs(p.xz-vec2(1330.,6140.)),vec2(440.,1810.))))return 0.;
  return sunShadow(uAirportDepth,(uAirportMatrix*vec4(p,1.)).xyz,2048.,.000145);
}
uniform sampler2D uOcclusion;
uniform float uShadowOn;
uniform mat4 uLightMatrix;
float castShadow(vec3 p){
  if(uShadowOn<.5)return 0.;
  vec3 l=(uLightMatrix*vec4(p,1.)).xyz*.5+.5;
  if(any(greaterThan(abs(l-.5),vec3(.497))))return 0.;
  float shade=0.;
  for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
    float front=texture2D(uOcclusion,l.xy+vec2(float(i),float(j))*.00079).r;
    shade+=smoothstep(.00085,.0023,l.z-front);
  }
  return shade/9.;
}
float planeShadow(vec3 p){
  float dy=uPlane.y-p.y;
  vec2 q=p.xz-uPlane.xz+uSun.xz*dy/uSun.y;
  return castShadow(p)*.61+(1.-smoothstep(1.8,6.+dy*.08,length(q)))*.15*(1.-smoothstep(6.,125.,dy))*step(-.1,dy);
}
`
export const pass=`
varying vec3 vP;
void main(){vP=(modelMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);}
`
