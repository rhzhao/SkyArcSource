import {mirrorShader} from './mirror.js'
import * as T from 'three'
import {basins} from './lakebeds.js'
import {lakeshore} from './lakeshore.js'

// Terrain writes depth first. A level water disk buried under a continuous
// dry rim gives exact intersection with the LOD currently being displayed.
const vertex=`
varying vec3 vP;
void main(){
  vP=(modelMatrix*vec4(position,1.)).xyz;
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const water=`
varying vec3 vP;
uniform float uIce;

// The low-cost reflection samples the local skyline even when full world
// tracing is disabled. At grazing angles this keeps the mountains in view.
vec3 lakeReflection(vec3 p,vec3 ray,vec3 sky,float footprint){
  if(ray.y>.67 || footprint>64.)return sky;
  if(uTrace>.5&&uLow<.5)return bounce(p+vec3(0.,.8,0.),ray,sky);
  float coverage=0.,height=0.,t=85.;
  for(int i=0;i<8;i++){
    vec3 q=p+ray*t;
    float h=altitude(q.xz);
    float hit=smoothstep(-.017,.024,(h-q.y)/t)*(1.-coverage);
    height+=hit*h;coverage+=hit;t=t*1.69+14.;
  }
  vec3 m=mix(vec3(.053,.136,.124),vec3(.237,.238,.246),smoothstep(750.,1190.,height));
  m=mix(m,vec3(.717,.813,.908),smoothstep(1200.,1900.,height));
  return mix(sky,m,coverage*.88*(1.-smoothstep(16.,64.,footprint)));
}
void main(){
  vec3 p=vP,eye=cameraPosition-p;
  float dist=length(eye);eye/=max(dist,.001);
  vec2 q=p.xz;
  float depth=max(0.,p.y-altitude(q));
  float footprint=max(length(dFdx(q)),length(dFdy(q)));
  vec2 wind=vec2(.826,-.563);
  vec2 s=vec2(dot(q,wind),dot(q,vec2(-wind.y,wind.x)));
  float t=uTime;
  vec3 gust=texture2D(uNoise,s*vec2(.00066,.00042)-vec2(.0012,.0003)*t).rgb-vec3(.57,.41,.5);
  vec3 ripple=texture2D(uNoise,s*vec2(.0092,.0032)-vec2(.012,.001)*t+gust.rg*.062).rgb-vec3(.57,.41,.5);
  float resolved=1.-smoothstep(.26,4.7,footprint);
  vec2 waves=vec2(.062,.031)*gust.rg+vec2(.106,.061)*ripple.gr;
  if(resolved>.0&&uLow<.5){
    vec2 cap=texture2D(uNoise,s*vec2(.041,.021)-vec2(.017,-.004)*t+ripple.gb*.05).gr-vec2(.41,.57);
    waves+=cap*vec2(.098,.047)*resolved;
  }
  waves*=1.+.65*gust.b-.28*uIce;
  vec3 normalLake=normalize(vec3(waves.x,1.,waves.y));
  vec3 ray=reflect(-eye,normalize(vec3(waves.x*.61,1.,waves.y*.61)));
  ray.y=max(.003,ray.y);
  vec3 sky=mix(horizon(ray),uDeep,1.-exp(-ray.y*5.5));
  float localMirror=abs(p.y-uMirrorHeight)<.4?uMirrorAmount:0.;
  vec3 landscape=localMirror<.99?lakeReflection(p,ray,sky,footprint):sky;
  vec3 refl=reflectScene(p,waves,landscape);
  float fresnel=pow5(1.-sat(dot(eye,normalLake)));
  // Rock flour gives meltwater a brighter blue body. The warm lagoon has
  // clearer water with submerged sandbars visible in the first few metres.
  float clarity=exp(-depth*mix(.055,.032,uIce));
  vec3 deep=mix(vec3(.012,.232,.254),vec3(.025,.274,.451),uIce);
  vec3 shelf=mix(vec3(.101,.669,.536),vec3(.269,.797,.833),uIce);
  vec3 col=mix(deep,shelf,clarity);
  float bottom=texture2D(uNoise,q*.00172).g;
  col+=vec3(.022,.097,.113)*(gust.g+.42*ripple.r+bottom-.44);
  float beach=exp(-depth*.22)*(.85+.43*bottom);
  col=mix(col,mix(vec3(.711,.792,.567),vec3(.721,.875,.922),uIce),beach*.79);
  float overcast=1.-.21*uClouds*smoothstep(.54,.79,noise(q*.000115+t*.00049));
  col*=overcast*(.60+.40*uWarm.b)*(1.-.22*shade(p));
  col=mix(col,refl,(.20+.61*fresnel)*(1.-beach*.41));
  float spec=sat(dot(normalize(eye+uSun),normalLake));
  float blur=smoothstep(.4,9.,footprint);
  float sun=.22*pow(sat(dot(ray,uSun)),78.)+mix(1.7,.49,blur)*pow(spec,mix(1670.,440.,blur));
  col+=uRadiance*sun*overcast*(1.-uMist);
  // Broken wavelets at the intersected contour, attenuated at distance.
  float lip=1.-smoothstep(.24,2.4,depth);
  float runup=.5+.5*sin(depth*2.6+t*1.6+gust.g*13.+ripple.r*5.);
  col=mix(col,vec3(.878,.944,.918),lip*(.27+.34*runup)*(.41+.59*resolved));
  gl_FragColor=vec4(air(col*(1.-planeShadow(p)),p),1.);
}
`

export class Lakes{
  constructor(scene,light,ground,random,mirror={}){
    this.time=light.u.uTime
    this.sites=basins.map((l,i)=>{
      const disk=new T.CircleGeometry(1,80).rotateX(-Math.PI/2).scale(l.a,1,l.b)
      const surface=new T.Mesh(disk,light.material(vertex,mirrorShader+water,{...mirror,uIce:{value:+l.cold}},{side:T.FrontSide}))
      surface.position.set(l.x,l.y,l.z);surface.rotation.y=Math.atan2(l.s,l.c)
      surface.renderOrder=1
      surface.updateMatrix();surface.matrixAutoUpdate=false;scene.add(surface)
      const detail=lakeshore(l,ground,random(3517+i),light)
      scene.add(detail)
      return {l,surface,detail}
    })
  }
  update(eye,low){
    for(const {l,surface,detail} of this.sites){
      const d=Math.hypot(eye.x-l.x,eye.y-l.y,eye.z-l.z)
      surface.visible=d<17200
      detail.visible=d<(low?4350:6250)
      if(detail.visible)detail.updateShore(eye,low,this.time.value)
    }
  }
}
