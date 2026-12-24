import {mirrorShader} from './mirror.js'
import * as T from 'three'
import {basins} from './lakebeds.js'
import {lakeshore} from './lakeshore.js'
import {lakeGLSL} from './swells.js'
import {bottomGLSL,shoreGuardGLSL} from './tide.js'

// The wet contour follows the same terrain triangles as the lake floor.
// At close range a 2 m world-anchored grid replaces the flat disk. Its rim
// reaches the lake bounds, with all displacement gone before the rim starts.
const shared=lakeGLSL+bottomGLSL+`
varying vec3 vP;
varying vec2 vBasin;
uniform float uIce;
uniform vec3 uLake;
float amplitude(float depth){
  return smoothstep(.72,5.1,depth)*(1.-.33*uIce);
}
`
const vertex='uniform sampler2D uTerrain;\n'+shared+shoreGuardGLSL+`
uniform float uTime,uDetailed;
uniform mat2 uBasin;
uniform vec2 uExtent;
void main(){
  if(uDetailed<.5){
    vP=(modelMatrix*vec4(position,1.)).xyz;
  }else{
    vec2 local=position.xz;
    vec2 q=clamp(local+2.*floor(cameraPosition.xz*.5),uLake.xz-uExtent,uLake.xz+uExtent);
    // Connect the last row/column directly to the dry perimeter. Unlike
    // stretching a static disk this keeps the inner samples fixed on turns.
    q=mix(q,uLake.xz+sign(local)*uExtent,step(vec2(255.),abs(local)));
    float fade=1.-smoothstep(156.,244.,distance(q,cameraPosition.xz));
    float height=0.;
    if(fade>0.){
      float depth=uLake.y-seaBed(q);
      height=fade*amplitude(depth)*shoreGuard(q,uLake.y,depth,2.)*lakeHeight(q,uTime);
    }
    vP=vec3(q.x,uLake.y+height,q.y);
  }
  vBasin=uBasin*(vP.xz-uLake.xz);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const water=shared+`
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
  // Reflect the landscape at mean elevation as on the sea. Tiny crest
  // heights must not change which mirrored plane owns the pixel.
  vec3 level=vec3(q.x,uLake.y,q.y);
  float depth=max(0.,uLake.y-seaBed(q));
  float footprint=max(length(dFdx(q)),length(dFdy(q)));
  mat2 wind=mat2(.826,-.563,.563,.826);
  vec2 s=q*wind;
  float t=uTime;
  vec3 gust=texture2D(uNoise,s*vec2(.00066,.00042)-vec2(.0012,.0003)*t).rgb-vec3(.57,.41,.5);
  vec3 ripple=texture2D(uNoise,s*vec2(.0092,.0032)-vec2(.012,.001)*t+gust.rg*.062).rgb-vec3(.57,.41,.5);
  float resolved=1.-smoothstep(.26,4.7,footprint);
  vec3 train=lakeField(q,t,footprint)*amplitude(depth);
  vec2 phase=vec2(.682*s.x+.196*s.y,.994*s.x-.386*s.y)
            -t*vec2(2.64,3.24)+gust.rg*vec2(7.8,11.4)+ripple.gb*1.73;
  vec2 waveFilter=1.-smoothstep(vec2(.8),vec2(2.72),fwidth(phase));
  vec2 chop=cos(phase)*waveFilter;
  vec2 shortWave=vec2(.036,.010)*chop.x+vec2(.024,-.009)*chop.y;
  vec2 windSlope=.039*gust.rg+vec2(.128,.073)*ripple.gr+shortWave;
  vec2 texel=s*vec2(.041,.021)-vec2(.017,-.004)*t;
  vec2 dx=dFdx(texel),dy=dFdy(texel);
  if(resolved>.0&&uLow<.5){
    vec2 cap=textureGrad(uNoise,texel+ripple.gb*.05,dx,dy).gr-vec2(.41,.57);
    windSlope+=cap*vec2(.114,.064)*resolved;
  }
  float strength=(1.+.82*gust.b-.28*uIce)*mix(.23,1.,smoothstep(.09,1.7,depth));
  vec2 waves=train.yz+wind*windSlope*strength;
  vec2 broad=train.yz+wind*mix(shortWave,windSlope,.45)*strength;
  float runup=depth*2.55+t*1.68+gust.g*8.+ripple.r*2.;
  float runupQuality=1.-smoothstep(.86,2.94,fwidth(runup));
  if(dot(vBasin,vBasin)>1.)discard;
  vec3 normalLake=normalize(vec3(-waves.x,1.,-waves.y));
  vec3 ray=reflect(-eye,normalize(vec3(-broad.x,1.,-broad.y)));
  ray.y=max(.003,ray.y);
  vec3 sky=mix(horizon(ray),uDeep,1.-exp(-ray.y*5.5));
  float localMirror=abs(level.y-uMirrorHeight)<.4?uMirrorAmount:0.;
  vec3 landscape=localMirror<.99?lakeReflection(level,ray,sky,footprint):sky;
  vec3 refl=reflectScene(level,waves,landscape);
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
  float crest=train.x+dot(sin(phase)*waveFilter,vec2(.043,.023))*strength;
  float lightFacing=dot(-broad,uSun.xz);
  col*=clamp(1.+.61*crest+1.63*lightFacing,.68,1.34);
  col=mix(col,refl,(.20+.61*fresnel)*(1.-beach*.41));
  float spec=sat(dot(normalize(eye+uSun),normalLake));
  float blur=smoothstep(.095,3.25,footprint);
  float sun=.22*pow(sat(dot(ray,uSun)),78.)+mix(1.43,.43,blur)*pow(spec,mix(862.,253.,blur));
  col+=uRadiance*sun*overcast*(1.-uMist);
  // Broken wavelets at the intersected contour, attenuated at distance.
  float lip=1.-smoothstep(.24,2.4,depth);
  float wavelets=.5+.5*runupQuality*sin(runup);
  float caps=smoothstep(.148,.267,crest+.087*ripple.g)*smoothstep(-.23,.3,ripple.b);
  float foam=lip*(.27+.34*wavelets)*(.41+.59*resolved)+.38*resolved*caps;
  col=mix(col,vec3(.878,.944,.918)*(.63+.37*uWarm),foam);
  gl_FragColor=vec4(air(col*(1.-planeShadow(p)),p),1.);
}
`

export class Lakes{
  constructor(scene,light,ground,random,mirror={}){
    this.time=light.u.uTime
    const grid=this.grid=new T.PlaneGeometry(512,512,256,256).rotateX(-Math.PI/2)
    grid.boundingSphere=new T.Sphere(new T.Vector3(),Math.max(...basins.map(b=>b.a))+.5)
    this.sites=basins.map((l,i)=>{
      const disk=new T.CircleGeometry(1,80).rotateX(-Math.PI/2).scale(l.a,1,l.b)
      const extent=new T.Vector2(Math.hypot(l.c*l.a,l.s*l.b),Math.hypot(l.s*l.a,l.c*l.b))
      const uniforms={...mirror,uIce:{value:+l.cold},uLake:{value:new T.Vector3(l.x,l.y,l.z)},
        uDetailed:{value:0},uExtent:{value:extent},uBasin:{value:new Float32Array([l.c/l.a,l.s/l.b,-l.s/l.a,l.c/l.b])}}
      const surface=new T.Mesh(disk,light.material(vertex,mirrorShader+water,uniforms,{side:T.FrontSide}))
      surface.position.set(l.x,l.y,l.z);surface.rotation.y=Math.atan2(l.s,l.c)
      surface.renderOrder=1
      surface.updateMatrix();surface.matrixAutoUpdate=false;scene.add(surface)
      const detail=lakeshore(l,ground,random(3517+i),light)
      scene.add(detail)
      return {l,surface,detail,disk,extent,uniforms}
    })
  }
  update(eye,low){
    for(const {l,surface,detail,disk,extent,uniforms} of this.sites){
      const d=Math.hypot(eye.x-l.x,eye.y-l.y,eye.z-l.z)
      // Swap only when every displaced vertex is outside the camera grid.
      const close=Math.abs(eye.x-l.x)<extent.x+260&&Math.abs(eye.z-l.z)<extent.y+260
      uniforms.uDetailed.value=+close
      surface.geometry=close?this.grid:disk
      surface.visible=d<17200
      detail.visible=d<(low?4350:6250)
      if(detail.visible)detail.updateShore(eye,low,this.time.value)
    }
  }
}
