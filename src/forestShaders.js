import {radii} from './forestModels.js'

const header=`
attribute vec4 tree,traits;
uniform vec3 uSun;
uniform float uTime;
uniform vec4 uForest;
float crownRadius(float k){
  return k<.5?${radii[0]}:k<1.5?${radii[1]}:k<2.5?${radii[2]}:${radii[3]};
}
vec2 tile(vec2 uv,float layer){
  return (vec2(traits.x,3.-layer)+.012+.976*uv)*.25;
}
`
const vertex=header+`
attribute vec4 surface;
varying vec3 vP,vColor;
varying vec4 vSample;
varying vec2 vLight;
void main(){
  float k=traits.x,h=tree.w,angle=abs(traits.w);
  float tip=clamp(position.y,0.,1.);
  vec3 p=position,n=normal;
  float row=surface.z,ao=surface.w;
  vec2 uv=surface.xy;
  #ifdef DISTANT
    vec3 eye=cameraPosition-tree.xyz;
    vec2 look=normalize(eye.xz+vec2(.0001,0.));
    vec2 right=vec2(look.y,-look.x);
    float radius=traits.y*crownRadius(k);
    p.xz=right*p.x*radius;
    if(row>.5){
      p.xz+=look*radius*position.z;
      p.y=k<.5?.47:k<1.5?.58:.68;
      tip=p.y;
      n=vec3(p.x,.56,position.z);
      ao=1.13;
    }else{
      n=vec3(p.xz.x/radius,.19+tip*.47,p.xz.y/radius);
      p.y=tip*1.056-.043;
      ao=.61+.61*tip;
    }
  #else
    mat2 rotate=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
    p.xz=rotate*p.xz*traits.y;
    n.xz=rotate*n.xz;
    if(row>4.5){
      if(traits.w<0.)p=vec3(0.);
      row=3.;
    }else ao*=.76+.42*tip;
  #endif
  vP=tree.xyz+h*p;
  vP.xz+=tip*tip*vec2(.18,.075)*sin(tree.z*.084+uTime*1.41+angle);
  float t=traits.z;
  if(k<.5)vColor=mix(vec3(.048,.132,.117),vec3(.187,.326,.207),t);
  else if(k<1.5)vColor=mix(vec3(.092,.183,.115),vec3(.277,.378,.153),t);
  else if(k<2.5)vColor=mix(mix(vec3(.104,.241,.109),vec3(.376,.447,.168),t),
      vec3(.686,.244,.072),smoothstep(.72,.99,t));
  else vColor=mix(vec3(.164,.284,.123),vec3(.713,.562,.136),t*t);
  if(surface.z>4.5)vColor=vec3(.144,.247,.081);
  float sun=max(0.,dot(normalize(n),uSun));
  vLight=vec2(sun,ao);
  vSample=vec4(tile(uv,min(3.,row)),row,k);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  #ifdef DISTANT
    float d=distance(tree.xyz,uForest.xyz);
    if(d<uForest.w*(.63+.017*h))gl_Position=vec4(2.,2.,2.,1.);
  #endif
}`
const fragment=`
varying vec3 vP,vColor;
varying vec4 vSample;
varying vec2 vLight;
uniform sampler2D uLeaves;
void main(){
  bool bark=vSample.z>3.5;
  vec4 leaf=texture2D(uLeaves,vSample.xy);
  if(bark)leaf=vec4(.64,1.,0.,1.);
  if(leaf.a<.21)discard;
  float shadow=shade(vP);
  vec3 wood=vSample.w>2.5?vec3(.54,.50,.41):vec3(.212,.131,.071);
  float grain=1.;
  #ifndef DISTANT
    vec2 q=vec2(vP.x+vP.z*.63,vP.y);
    if(bark)grain=.62+.67*noise(q*vec2(.087,.012));
    else grain=.78+.46*noise(q*.067+vP.z*.04);
    if(vP.z<0.&&vP.x>1000.)shadow=max(shadow,cityShade(vP));
  #endif
  vec3 albedo=mix(vColor,wood,leaf.g)*(.48+.99*leaf.r)*grain;
  vec3 col=albedo*vLight.y*(vec3(.58,.65,.72)+uWarm*(.22+.66*vLight.x)*(1.-.68*shadow));
  col+=uRadiance*max(0.,vLight.y-.89)*.16*(1.-leaf.g);
  gl_FragColor=vec4(air(col,vP),smoothstep(.2,.67,leaf.a));
}`

// Sample the exact triangle of the 32 m grid. Bilinear heights leave the
// footprint visibly floating above sharp diagonal creases.
const cast=header+`
uniform sampler2D uTerrain;
varying vec2 vUv;
varying float vFade;
float heightAt(ivec2 p){
  return dot(texelFetch(uTerrain,p,0).rg,vec2(4080.,15.9375))-256.;
}
float floorAt(vec2 p){
  vec2 q=p/32.+512.,st=fract(q);
  ivec2 i=ivec2(floor(q));
  float x=heightAt(i+ivec2(1,0)),z=heightAt(i+ivec2(0,1));
  float k=1.-st.x-st.y;
  return k>0.?dot(vec2(x,z),st)+k*heightAt(i):dot(vec2(z,x),1.-st)-k*heightAt(i+ivec2(1));
}
void main(){
  vec3 p=tree.xyz;
  float radius=tree.w*crownRadius(traits.x)*traits.y;
  vec2 dir=-normalize(uSun.xz);
  vec2 reach=dir*tree.w*min(.7,.31/uSun.y);
  p.xz+=vec2(dir.y,-dir.x)*position.x*radius*1.28+dir*position.y*radius*1.28+reach*uv.y;
  p.y=(traits.w<0.?tree.y+.12:floorAt(p.xz)+.085);
  vUv=uv;
  vFade=1.-smoothstep(.55,1.,distance(tree.xyz,uForest.xyz)/(uForest.w*(.63+.017*tree.w)));
  gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
}`
const shadow=`
varying vec2 vUv;
varying float vFade;
void main(){
  float edge=length(vec2(vUv.x-.5,(vUv.y-.5)*1.02));
  float penumbra=(1.-smoothstep(.19,.5,edge))*.45;
  float base=(1.-smoothstep(.016,.154,length(vUv-vec2(.5,.29))))*.38;
  gl_FragColor=vec4(.014,.026,.019,(penumbra+base)*vFade);
}`
export function forestMaterials(light,atlas,focus){
  const uniforms={uLeaves:{value:atlas},uForest:{value:focus}}
  const options={alphaToCoverage:true}
  return {
    far:light.material(vertex,fragment,uniforms,{...options,defines:{DISTANT:1}}),
    near:light.material(vertex,fragment,uniforms,options),
    shadow:light.material(cast,shadow,uniforms,{transparent:true,depthWrite:false,
      polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2})
  }
}
