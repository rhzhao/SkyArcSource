// The low bit reverses a profile. Higher bits select a density field, shared
// with the lit volume pass so that the transition uses the same proportions.
export function extraClouds(list,rand){
  // Preserve the seeded positions and yaw. Use the initial width and
  // location to vary the profile without consuming more random samples.
  for(const c of list){
    let form=0
    if(c.w>3550||c.y>2350){
      form=c.h/c.w>.26?1:rand()<.60?2:0
      c.yaw=(rand()-.5)*.83
    }
    // The corridor and the hand-placed low banks retain their volumes.
    const lowCell=c.y>800&&c.y<1900&&c.w<3100
    if(c.y>2350||lowCell){
      const pick=((Math.floor(c.w*37)^Math.floor(c.z*13))>>>0)%100
      if(pick<51)form=form===1?3:form===2?5:4
    }
    c.n+=2*form
  }
  // Condensation bases at different levels above the two sides of the bay.
  // The central race gates, runway centreline and the corridor stay clear.
  const formations=[
    // x, y, z, width, height, mirrored profile, yaw
    [4590,2440,-2750,3310,2100,6,-.28],
    [3320,1810,-3170,2150,688,11,.22],
    [5570,2040,-2020,1920,880,3,.12],
    [-2360,2230,-2550,2670,1190,3,.34],
    [-3430,2060,-2690,2200,438,8,-.24],
    [-6310,3100,520,3410,2640,6,.12],
    [-6430,2770,2150,2840,920,11,-.32],
    [-3710,2560,-8420,4570,2390,7,.26],
    [1880,2940,-8490,2900,1390,2,-.48],
    [7030,2520,7450,3030,2080,7,-.33],
    [-3770,2150,8390,3850,2280,2,.15],
    [-1600,1360,7810,2420,429,4,-.36],
    [2230,1090,1380,1380,278,11,.41],
    [-3620,1230,3080,1870,604,8,.22],
    [-780,750,-2620,920,173,11,.37],
    [1230,1290,-4830,2600,383,8,.08]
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
  // Broad sky fill in the core, warm second-order light on the rim.
  float spill=sqrt(max(sunlit,0.))*(1.-exposure)*(.24+.76*skylight);
  vec3 col=mix(diffuse*(.87+.13*indirect),direct,exposure);
  col+=.21*spill*mix(upper,uRadiance,.54)*uStrength;
  float edge=1.-opacity;
  float rim=pow5(forward)*smoothstep(.06,.61,skylight+sunlit)*edge;
  col+=rim*uRadiance*.59*uStrength;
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
varying vec3 vLight;
uniform vec3 uSun;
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
  vec3 sun=normalize(uSun/vec3(size.x,size.y*1.38,size.x*.61));
  float above=smoothstep(.17,1.12,sun.y);
  float side=clamp(.5+1.78*sun.x*(1.-2.*flip),0.,1.);
  vLight=vec3(above,(1.-above)*vec2(1.-side,side));
  vP=cloud.xyz+right*position.x*size.x*span+up*position.y*size.y*1.38;
  vUv=vec2(mix(uv.x,1.-uv.x,flip),uv.y);
  vProfile=vec4(length(eye),form,fract(size.x*.017),flip);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
export const cloudFrag=cloudLighting+`
uniform sampler2D uVapour,uCloudSheets;
varying vec2 vUv;
varying vec3 vP,vLight;
varying vec4 vProfile;
void main(){
  float range=vProfile.x;
  float fade=smoothstep(8300.,11200.,range)*(1.-smoothstep(16000.,23700.,range));
  if(fade<.005)discard;
  vec3 ray=normalize(vP-cameraPosition);
  vec2 uv=vUv;
  vec2 wind=vec2(vProfile.z+uTime*.00064,-uTime*.00034);
  vec3 churn=texture2D(uNoise,uv*vec2(.64,.37)+wind).rgb;
  float broken=step(2.,mod(vProfile.y+.25,3.));
  uv.y-=(churn.r-.57)*(.097+broken*.052)*smoothstep(.08,.82,uv.y);
  uv.x+=(churn.g-.41)*.042+(vProfile.z-.5)*(uv.y-.4)*.089;
  uv=clamp(uv,.009,.991);
  // Blend the views near the ends of the bank. Flip the horizontal
  // coordinate when looking through the same cloud from behind.
  float row=2.*vProfile.y;
  vec4 a=texture2D(uCloudSheets,vec2(uv.x,(uv.y+row)/12.));
  vec4 b=texture2D(uCloudSheets,vec2(1.-uv.x,(uv.y+row+1.)/12.));
  vec4 cell=mix(a,b,smoothstep(-.32,.32,ray.z));
  float alpha=sat(cell.r*1.055-.032+(churn.b-.5)*.075);
  float lighting=dot(cell.gba,vLight);
  if(vProfile.y<.5){
    // Keep the higher-frequency original contour on the horizon.
    vec2 texel=texture2D(uVapour,vec2(uv.x,(uv.y+vProfile.w)*.5)).rg;
    float distanceBlend=.48*smoothstep(11200.,18300.,range);
    alpha=mix(alpha,texel.y,distanceBlend);
    lighting=mix(lighting,texel.x,distanceBlend);
  }
  alpha*=smoothstep(0.,.042,min(min(vUv.y,1.-vUv.y),min(vUv.x,1.-vUv.x)));
  if(alpha<.008)discard;
  float sun=sat(mix(.427,lighting,.78)+(churn.r-.57)*.16+(churn.g-.41)*.12);
  float sky=sat(.78*cell.g+.25*uv.y+.055);
  vec3 col=scatterCloud(ray,sky,sun,uv.y,alpha,range);
  gl_FragColor=vec4(col,alpha*fade*uClouds*(1.-uMist)*mix(.74,1.,smoothstep(820.,2070.,vP.y)));
}
`

