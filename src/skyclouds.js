// The low bit reverses a profile. Higher bits select a density field, shared
// with the lit volume pass so that the transition uses the same proportions.
export function extraClouds(list,rand){
  // Keep the crossing and the hand-placed banks in their original fields.
  for(const c of list)if(c.w>3550||c.y>2350){
    const form=c.h/c.w>.26?1:rand()<.60?2:0
    c.n+=2*form
    c.yaw=(rand()-.5)*.83
  }
  // Condensation bases at different levels above the two sides of the bay.
  // The central race gates, runway centreline and the corridor stay clear.
  const formations=[
    // x, y, z, width, height, mirrored profile, yaw
    [4590,2440,-2750,3310,2100,2,-.28],
    [3320,1810,-3170,2150,688,5,.22],
    [5570,2040,-2020,1920,880,3,.12],
    [-2360,2230,-2550,2670,1190,3,.34],
    [-3430,2060,-2690,2200,438,4,-.24],
    [-6310,3100,520,3410,2640,2,.12],
    [-6430,2770,2150,2840,920,5,-.32],
    [-3710,2560,-8420,4570,2390,3,.26],
    [1880,2940,-8490,2900,1390,2,-.48],
    [7030,2520,7450,3030,2080,3,-.33],
    [-3770,2150,8390,3850,2280,2,.15],
    [-1600,1360,7810,2420,429,4,-.36],
    [2230,1090,1380,1380,278,5,.41],
    [-3620,1230,3080,1870,604,4,.22],
    [-780,750,-2620,920,173,5,.37],
    [1230,1290,-4830,2600,383,4,.08]
  ]
  for(const [x,y,z,w,h,n,yaw] of formations)list.push({x,y,z,w,h,n,yaw})
}

// Keep the low, cool light in the shadowed core. Diffuse skylight and sunlight
// escaping through the ragged edge have different colours and phase responses.
export const cloudLighting=`
vec3 scatterCloud(vec3 ray,float skylight,float sunlit,float height,float opacity,float range){
  float mu=max(0.,dot(ray,uSun));
  float forward=pow5(mu);
  float day=smoothstep(.09,.65,uSun.y);
  vec3 base=mix(vec3(.30,.34,.466),vec3(.455,.547,.683),smoothstep(.30,.95,uWarm.b));
  vec3 upper=mix(vec3(.76,.743,.813),vec3(.872,.928,.995),day);
  float indirect=sat(.085+.43*height+.56*skylight);
  vec3 diffuse=mix(base,upper,indirect);
  vec3 direct=mix(vec3(1.12,.89,.704),vec3(1.055,1.05,1.018),day);
  direct=mix(vec3(1.07,.694,.54),direct,smoothstep(.05,.15,uSun.y));
  float exposure=smoothstep(.025,.96,.87*sunlit+.19*skylight);
  vec3 col=mix(diffuse,direct,exposure);
  float edge=1.-opacity;
  col+=uRadiance*(.063*sunlit+forward*(.054+.18*sunlit+.42*edge)
      +pow5(forward)*(.15+.38*edge))*uStrength;
  float haze=smoothstep(1350.,21600.,range*uAir);
  col=mix(col,mix(uHorizon,horizon(ray),.73),.76*haze);
  // Compress the rim as a single luminance, keeping neutral highlights
  // when the red and green channels reach display white together.
  float excess=max(0.,max(max(col.x,col.y),col.z)-.97);
  col=col/(1.+.78*excess)+min(.15,excess*.17);
  return mix(col,cloudLight(ray),uMist*.85);
}
`

// Only used beyond 8.3 km. Use centre distance for both fade weights and
// compensate for the reduced horizontal span of a bank seen end-on.
export const cloudVertex=`
varying vec3 vP;
varying vec2 vUv;
varying vec4 vProfile;
attribute vec4 cloud;
attribute vec2 size;
void main(){
  vec3 eye=cameraPosition-cloud.xyz;
  vec3 look=normalize(eye);
  vec3 right=normalize(cross(vec3(0.,1.,0.),look)+vec3(1.e-7,0.,0.));
  vec3 up=cross(look,right);
  float form=floor(cloud.w*.5);
  float flip=mod(cloud.w,2.);
  float span=length(right.xz*vec2(1.,.64));
  vP=cloud.xyz+right*position.x*size.x*span+up*position.y*size.y*1.22;
  vUv=vec2(mix(uv.x,1.-uv.x,flip),uv.y);
  vProfile=vec4(length(eye),form,fract(size.x*.017),flip);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
export const cloudFrag=cloudLighting+`
uniform sampler2D uVapour;
varying vec2 vUv;
varying vec3 vP;
varying vec4 vProfile;
void main(){
  float range=vProfile.x;
  float fade=smoothstep(8300.,11200.,range)*(1.-smoothstep(16000.,23700.,range));
  if(fade<.005)discard;
  vec2 uv=vUv;
  vec2 wind=vec2(vProfile.z+uTime*.00064,-uTime*.00034);
  vec3 churn=texture2D(uNoise,uv*vec2(.64,.37)+wind).rgb;
  float broken=step(1.5,vProfile.y);
  float lift=(churn.r-.57)*(.14+broken*.12);
  uv.y-=lift*smoothstep(.08,.82,uv.y);
  uv.x+=(churn.g-.41)*.043+(vProfile.z-.5)*(uv.y-.4)*.12;
  float row=mix(vProfile.w,1.,step(.5,vProfile.y));
  vec2 lookup=vec2(uv.x,(clamp(uv.y,.007,.993)+row)*.5);
  vec2 cell=texture2D(uVapour,lookup).rg;
  float alpha=smoothstep(.015,.98,cell.y+(churn.b-.5)*.085-broken*.25*churn.g);
  alpha*=smoothstep(0.,.055,min(vUv.y,1.-vUv.y));
  if(alpha<.008)discard;
  float light=sat(cell.x+(churn.r-.57)*.23+(churn.g-.41)*.13);
  vec3 ray=normalize(vP-cameraPosition);
  float sky=sat(.58*light+.6*uv.y-.04);
  vec3 col=scatterCloud(ray,sky,light,uv.y,alpha,range);
  gl_FragColor=vec4(col,alpha*fade*uClouds*(1.-uMist)*mix(.74,1.,smoothstep(820.,2070.,vP.y)));
}
`
