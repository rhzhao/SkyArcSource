import * as T from 'three'

// A closed cylinder bounds each luminous volume. Coordinates are local to
// the nozzle, with Y stretched into a circular cross-section for integration.
// Both the chase camera and mirrored/side views see the same 3D shape.
const vertex=`
uniform float uReach;
varying vec3 vEye,vEntry;
void main(){
  const vec3 circle=vec3(1.,1.215,1.);
  vEye=((cameraPosition-modelMatrix[3].xyz)*mat3(modelMatrix))*circle;
  vEntry=position*vec3(1.34,1.34,uReach);
  gl_Position=projectionMatrix*modelViewMatrix*vec4(vEntry/circle,1.);
}`

const fragment=`
uniform float uHeat,uBoost,uFlash,uReach,uSide;
varying vec3 vEye,vEntry;
void main(){
  vec3 ray=normalize(vEntry-vEye);
  float a=dot(ray.xy,ray.xy),b=dot(vEntry.xy,ray.xy);
  float c=dot(vEntry.xy,vEntry.xy)-1.34*1.34;
  float radial=a>.000001?(-b+sqrt(max(0.,b*b-a*c)))/a:1.e4;
  float cap=ray.z>0.?uReach:0.;
  float axial=abs(cap-vEntry.z)/max(.000001,abs(ray.z));
  float span=min(radial,axial);
  if(span<.002)discard;

  float ab=uBoost;
  float push=uHeat*uHeat;
  float seed=uSide*.347;
  float flicker=1.+.034*sin(19.*uTime+seed*9.)+.018*sin(41.*uTime+seed*11.);
  float count=(uLow>.5?9.:13.)+floor(ab*(uLow>.5?5.:13.));
  float stepSize=span/count;
  // A static sub-step offset breaks up axial bands without temporal sparkle.
  float jitter=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  vec3 p=vEntry+ray*stepSize*(.418+.164*jitter);
  vec4 total=vec4(0.);
  for(int i=0;i<26;i++){
    if(float(i)>=count)break;
    float t=sat(p.z/uReach);
    // Two independent advected scales bend the centre line and break up
    // the boundary. The two outlets have different phases, never a mirror.
    vec2 drift=textureLod(uNoise,vec2(.173*p.z-.842*uTime,seed+.056*uTime),0.).rg-vec2(.57,.407);
    vec2 q=p.xy-drift*(.028+t*(.18+.29*ab)+.084*uFlash);
    float eddy=textureLod(uNoise,vec2(.051*p.z-.323*uTime+q.x*.038,
      seed+q.y*.074+.017*p.z),0.).b-.5;
    float wave=.101+p.z*(.597+.064*t)+.051*drift.x+.032*eddy;
    float phase=abs(fract(wave)-.5)*2.;
    float width=.546*(1.-.34*t)+ab*(.08-.123*phase);
    width*=1.+eddy*(.087+.367*t)+.062*uFlash;
    float r=length(q)/width;
    float feather=1.-smoothstep(.98,1.31,length(p.xy));
    p+=ray*stepSize;
    if(r>2.52)continue;

    float fade=feather*(1.-smoothstep(.10,1.,t))*(1.-.36*t);
    float base=push*(1.-smoothstep(.03,.39,t))*(1.-.74*ab);
    float wall=exp(-1.54*r*r);
    float core=exp(-4.9*r*r);
    float rim=exp(-7.*abs(r-.78));
    // Nested luminous fronts meet the stream axis in a fading train of
    // diamonds. Their intersections remain soft at grazing angles.
    float edge=phase+1.19*r;
    float cell=1.-smoothstep(.39,1.04,edge);
    float fold=1.-smoothstep(.04,.265,abs(edge-.80));
    float knots=ab*(1.92*cell+.68*fold)*(.99+.22*eddy);
    float spine=ab*(.56*core+.094*wall)*(1.+.59*eddy);
    float veil=ab*(.435*wall+.19*rim)*(1.+.64*eddy);
    float root=(.056+.37*uHeat+.17*ab)*exp(-t*13.)*exp(-.86*r*r);
    float jet=base*(.72*core+.269*wall);
    vec3 amber=vec3(1.,.37,.082);
    vec3 blue=mix(vec3(.16,.56,1.),vec3(.54,.27,.96),smoothstep(.0,.67,t));
    vec3 ivory=mix(vec3(1.,.91,.73),vec3(1.,.56,.246),smoothstep(.1,.75,t));
    vec3 light=amber*(jet+root)+blue*veil+vec3(.52,.67,1.)*spine+ivory*knots;
    float opacity=.37*(jet+root)+.71*veil+.51*spine+.89*knots;
    total+=vec4(light,opacity)*fade;
  }
  // Bound long end-on sightlines and feather to zero before the proxy.
  total*=stepSize*(flicker+.16*uFlash)*(1.-.20*uMist)/(1.+.176*max(0.,span-1.25));
  if(total.a<.001)discard;
  vec3 emission=1.105*(1.-exp(-1.30*total.rgb));
  gl_FragColor=vec4(emission,1.-exp(-total.a));
}`

export function exhaust(light,uniforms){
  const shell=new T.CylinderGeometry(1,1,1,32,1,false)
  shell.rotateX(Math.PI/2).translate(0,0,.5)
  return [-1,1].map(side=>{
    // Premultiplied emission keeps the inner colour even over cloud or
    // bright snow. Nearly transparent margins contribute only a faint glow.
    const material=light.material(vertex,fragment,{...uniforms,uSide:{value:side}},{
      side:T.FrontSide,transparent:true,depthWrite:false,depthTest:true,
      blending:T.CustomBlending,blendSrc:T.OneFactor,blendDst:T.OneMinusSrcAlphaFactor
    })
    const mesh=new T.Mesh(shell,material)
    mesh.name=side<0?'SA-07 port plume':'SA-07 starboard plume'
    mesh.position.set(side,0,7.097)
    mesh.renderOrder=9
    mesh.frustumCulled=false
    return mesh
  })
}
