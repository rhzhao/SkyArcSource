import * as T from 'three'
import {detailLOD} from './livery-tooling.js'
import {panels} from './livery-panels.js'
import {machinery} from './livery-machining.js'
import {glazedTrim} from './livery-hinges.js'
import {wheelTrim} from './livery-wheels.js'

// Keep tiny trim off the expensive terrain reflection path. It still
// catches the same sky, shadow map, paint accents and exhaust illumination.
const finish=`
uniform float uStyle,uHeat,uBoost;
varying vec3 vP,vN,vLocal;
varying vec4 vC;
void main(){
  vec3 V=normalize(cameraPosition-vP);
  vec3 N=length(vN)>.001?normalize(vN):normalize(cross(dFdx(vP),dFdy(vP)));
  if(dot(N,V)<0.)N=-N;
  vec3 R=reflect(-V,N);
  float sun=sat(dot(N,uSun)),sky=.5+.5*N.y;
  float rim=pow(1.-sat(dot(N,V)),3.);
  float lit=1.-castShadow(vP+N*.024);
  float glint=pow(sat(dot(R,uSun)),79.);
  vec3 base=vC.rgb;
  if(vC.a>3.5&&vC.a<4.5&&uStyle>.5)base=vec3(1.,.734,.242);
  vec3 fill=mix(vec3(.36,.437,.54),vec3(.847,.882,.908),sky);
  vec3 col=base*(fill+.52*sun*uWarm*lit);
  if(vC.a<6.5){
    col+=uRadiance*lit*(glint*.73+.054*sun);
    col=mix(col,mix(vec3(.109,.158,.181),atmosphere(R),smoothstep(-.17,.1,R.y)),.142+.31*rim);
    col+=vec3(.089,.063,.037)*exp(-abs(R.y)*12.);
    if(vLocal.z>6.594)col+=vec3(.18,.283,.51)*uBoost*smoothstep(6.594,7.18,vLocal.z);
  }else if(vC.a>7.5){
    col=mix(base,vec3(.38,.68,1.),uBoost)*(.1+.51*uHeat+.736*uBoost);
  }else col+=vec3(.073,.085,.119)*rim;
  gl_FragColor=vec4(mix(col,vec3(.77,.845,.914),uMist*.23),1.);
}`

export function addCraftsmanship(plane,hull,light,vertex,uniforms){
  const m=light.material(vertex,finish,uniforms)
  const near=new T.Group(),mid=new T.Group()
  panels(hull,near,mid,m)
  machinery(near,mid,m)
  glazedTrim(near,m)
  wheelTrim(plane.gear,m,plane.root)
  return detailLOD(plane.root,m,near,mid)
}
