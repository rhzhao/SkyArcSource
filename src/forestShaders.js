import {radii} from './forestModels.js'

const header=`
attribute vec4 tree,traits;
uniform vec3 uSun;
uniform float uTime;
uniform vec4 uForest;
float crownRadius(float k){
  const float radii[${radii.length}]=float[${radii.length}](${radii.join(',')});
  return radii[int(k)];
}
vec2 tile(vec2 uv,float layer){
  return (vec2(traits.x,3.-layer)+.012+.976*uv)*vec2(${1/radii.length},.25);
}
`
const vertex=header+`
attribute vec4 surface;
varying vec3 vP,vColor;
varying vec4 vSample;
varying vec2 vLight;
varying float vCoverage;
void main(){
  float k=traits.x,h=tree.w,angle=abs(traits.w);
  float tip=clamp(position.y,0.,1.);
  float dist=distance(tree.xyz,uForest.xyz);
  float edge=dist/(uForest.w*(.63+.017*h));
  #ifdef DISTANT
    // Same rank as the CPU buckets. Feather the last few hundred metres
    // for each tree independently and overlap the near mesh transition.
    float fade=(uForest.w>260.?5600.:3400.)-1650.*fract(angle*17.);
    vCoverage=smoothstep(.79,.96,edge)*(1.-smoothstep(fade-480.,fade,dist));
  #else
    vCoverage=1.-smoothstep(.88,1.,edge);
  #endif
  if(vCoverage<.005){gl_Position=vec4(2.,2.,2.,1.);return;}
  vec3 p=position,n=normal;
  float row=surface.z,ao=surface.w;
  vec2 uv=surface.xy;
  float age=fract(h*3.857+angle*1.311);
  float exposed=traits.w<0.?.28:1.;
  vec2 axis=vec2(cos(angle),sin(angle));
  float aspect=fract(angle*7.519);
  #ifdef DISTANT
    vec3 eye=cameraPosition-tree.xyz;
    vec2 look=normalize(eye.xz+vec2(.0001,0.));
    float facing=(row>.5?abs(eye.y):length(eye.xz))/max(length(eye),.001);
    vCoverage*=smoothstep(.035,.24,facing);
    vec2 right=vec2(look.y,-look.x);
    float radius=traits.y*crownRadius(k)*(.9+.2*aspect);
    p.xz=right*p.x*radius;
    if(row>.5){
      // Anchor the plan view to the tree rather than rotating every
      // overhead crown as the aircraft passes directly above its trunk.
      p.xz=radius*mat2(axis.x,axis.y,-axis.y,axis.x)*position.xz;
      p.y=mod(k,4.)<.5?.47:mod(k,4.)<1.5?.58:.68;
      tip=p.y;
      n=vec3(.31*p.x/radius,.82,.31*p.z/radius);
      ao=1.06;
    }else{
      n=vec3(p.xz.x/radius,.19+tip*.47,p.xz.y/radius);
      p.y=tip*1.056-.043;
      ao=.61+.61*tip;
    }
  #else
    mat2 rotate=mat2(axis.x,axis.y,-axis.y,axis.x);
    // Local growth direction changes with age. Apply the same continuous
    // deformation to forks, needles and leaf clusters so they stay joined.
    float twist=sin(tip*12.+angle*3.);
    vec2 breadth=vec2(.77+.42*aspect,1.13-.24*aspect);
    float reach=1.+.081*twist+exposed*.48*dot(p.xz,axis);
    p.y+=exposed*.166*dot(p.xz,axis)*(.58+.42*twist);
    p.xz=rotate*(p.xz*breadth)*traits.y*reach;
    n.xz=rotate*n.xz;
    if(row>4.5&&row<5.5){
      if(traits.w<0.)p=vec3(0.);
      row=3.;
    }else ao*=.76+.42*tip;
  #endif
  p.y+=tip*(1.-tip)*(.49*age-.245);
  p.xz+=exposed*axis*(.156*(age-.5)*tip*tip);
  vP=tree.xyz+h*p;
  float breeze=sin(dot(tree.xz,vec2(.027,.044))+uTime*1.27);
  vP.xz+=tip*tip*vec2(.23,.075)*(breeze+.28*sin(tree.z*.13+uTime*2.35+angle));
  float t=traits.z;
  if(k<.5)vColor=mix(vec3(.048,.132,.117),vec3(.187,.326,.207),t);
  else if(k<1.5)vColor=mix(vec3(.092,.183,.115),vec3(.277,.378,.153),t);
  else if(k<2.5)vColor=mix(mix(vec3(.104,.241,.109),vec3(.376,.447,.168),t),
      vec3(.686,.244,.072),smoothstep(.72,.99,t));
  else if(k<3.5)vColor=mix(vec3(.164,.284,.123),vec3(.713,.562,.136),t*t);
  else if(k<4.5)vColor=mix(vec3(.053,.142,.151),vec3(.213,.374,.321),t);
  else if(k<5.5)vColor=mix(vec3(.254,.336,.108),vec3(.84,.493,.069),t);
  else if(k<6.5)vColor=mix(vec3(.082,.202,.083),vec3(.462,.356,.081),t*t);
  else vColor=mix(vec3(.132,.305,.164),vec3(.461,.545,.179),t);
  if(surface.z>4.5&&surface.z<5.5)vColor=vec3(.144,.247,.081);
  if(row>6.5)vColor=vec3(.341,.183,.068);
  vColor*=mix(vec3(.888,.944,1.036),vec3(1.115,1.046,.909),age);
  float sun=max(0.,dot(normalize(n),uSun));
  vLight=vec2(sun,ao);
  vSample=vec4(tile(uv,min(3.,row)),row,k);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP,vColor;
varying vec4 vSample;
varying vec2 vLight;
varying float vCoverage;
uniform sampler2D uLeaves;
void main(){
  bool bark=vSample.z>3.5&&vSample.z<4.5;
  vec4 leaf=texture2D(uLeaves,vSample.xy);
  if(bark)leaf=vec4(.64,1.,0.,1.);
  if(vSample.z>5.5)leaf=vec4(.66,0.,0.,1.);
  float coverage=vCoverage*smoothstep(.17,.69,leaf.a);
  if(coverage<.10)discard;
  float shadow=shade(vP);
  vec3 wood=vSample.w>2.5&&vSample.w<3.5?vec3(.54,.50,.41):vec3(.212,.131,.071);
  float grain=1.;
  #ifndef DISTANT
    vec2 q=vec2(vP.x+vP.z*.63,vP.y);
    if(bark){
      vec4 ridges=texture2D(uNoise,q*vec2(.107,.014));
      float groove=smoothstep(.49,.72,.82*ridges.r+.18*ridges.g);
      grain=.72+.52*ridges.g-.32*groove;
      float lichen=smoothstep(.57,.81,ridges.b+.21*ridges.a);
      wood=mix(wood,vec3(.304,.342,.183),lichen*.38);
    }else{
      vec4 tips=texture2D(uNoise,q*.067+vP.z*.04);
      grain=.72+.51*tips.r+.16*tips.g;
      float backlight=pow5(max(0.,dot(normalize(vP-cameraPosition),uSun)));
      grain+=.44*backlight*(1.-shadow);
      // A narrow midrib and a sunlit rim on resolved leaves, filtered
      // down to their mean colour when a blade is smaller than a pixel.
      vec2 local=vec2(8.,4.)*vSample.xy;
      float span=fwidth(local.x)+fwidth(local.y);
      float ridge=abs(fract(local.x)-.5);
      float pattern=sin(29.*local.y+17.*ridge);
      float blade=1.-smoothstep(.035,.21,span);
      if(vSample.z>5.5&&vSample.z<6.5){
        grain+=blade*(.14*(1.-smoothstep(.008,.058,ridge))+.047*pattern);
      }
    }
    if(vP.z<0.&&vP.x>1000.)shadow=max(shadow,cityShade(vP));
  #endif
  vec3 albedo=mix(vColor,wood,leaf.g)*(.48+.99*leaf.r)*grain;
  vec3 col=albedo*vLight.y*(vec3(.58,.65,.72)+uWarm*(.22+.66*vLight.x)*(1.-.68*shadow));
  col+=uRadiance*max(0.,vLight.y-.89)*.16*(1.-leaf.g);
  gl_FragColor=vec4(air(col,vP),coverage);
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
