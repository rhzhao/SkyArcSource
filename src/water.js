// Ocean shading is evaluated in world metres. Reuse the terrain, weather,
// noise and height-field reflection. Low flybys also use the planar mirror.
export const ocean=`
varying vec3 vP;

void main(){
  vec3 p=vP,delta=cameraPosition-p;
  float dist=length(delta);
  vec3 eye=delta/max(dist,.001);
  vec2 q=p.xz;
  float t=uTime;
  // Wind coordinates. The longer waves travel faster. Fade each band
  // before its wavelength drops below the screen sampling limit.
  mat2 wind=mat2(.894427,.447214,-.447214,.894427);
  vec2 s=q*wind,dx=dFdx(s),dy=dFdy(s);
  float footprint=max(length(dx),length(dy));
  float depth=max(0.,-altitude(q));
  float shoreWidth=min(3.,fwidth(depth)*.55);
  vec2 gustUV=s*vec2(.00034,.00019)-vec2(.00072,.00009)*t;
  vec3 gust=texture2D(uNoise,gustUV).rgb-vec3(.57,.41,.5);
  vec2 waveUV=s*vec2(.00567,.00289)-vec2(.0143,.00093)*t;
  vec3 chop=texture2D(uNoise,waveUV+gust.gr*.054).rgb-vec3(.57,.41,.5);
  // A second wave train cuts across the prevailing wind. Distortion by
  // the much larger gust pattern prevents parallel stripes across the bay.
  vec2 phase=vec2(dot(s,vec2(.095,.036)),dot(s,vec2(.242,-.132)))
             -vec2(1.,1.647)*t+gust.rg*vec2(10.,16.);
  vec2 resolved=1.-smoothstep(vec2(6.,2.),vec2(30.,11.),vec2(footprint));
  vec2 bending=texture2D(uNoise,mat2(.0018,.00076,-.00094,.0014)*s+vec2(-.002,.0006)*t).rg-vec2(.57,.41);
  vec2 swell=cos(phase+vec2(6.8,9.4)*bending)*resolved;
  vec2 largeSlope=vec2(.022,.009)*swell.x+vec2(.018,-.010)*swell.y;
  largeSlope+=.085*gust.rg+.089*bending;
  vec2 ripple=vec2(.25,.16)*chop.rg;
  float grain=chop.b;
  if(uLow<.5 && footprint<2.5){
    mat2 scale=mat2(.034,-.019,.008,.016);
    vec2 uv=scale*(s-vec2(.97,-.17)*t)+chop.gr*.035;
    vec3 cap=textureGrad(uNoise,uv,scale*dx,scale*dy).rgb-vec3(.57,.41,.5);
    float fine=1.-smoothstep(.35,2.5,footprint);
    ripple+=fine*vec2(.213,.133)*cap.rg;
    grain+=fine*(cap.b+.41*cap.r);
  }
  vec2 slope=wind*(largeSlope+ripple*(.68+.46*gust.g));
  vec3 normalSea=normalize(vec3(-slope.x,1.,-slope.y));
  float nv=sat(dot(eye,normalSea));
  float grazing=1.-smoothstep(.02,.175,eye.y);
  float fresnel=pow5(1.-mix(nv,max(.057,eye.y),.67*grazing));

  // Depth-dependent blue/green attenuation and patches of cloud shadow.
  float sand=exp(-depth*.032);
  vec3 water=mix(vec3(.021,.195,.285),vec3(.05,.545,.526),sand);
  water+=vec3(.019,.081,.093)*(gust.r+.54*chop.g);
  water*=.58+.44*uWarm.b;
  float cloud=1.-.19*uClouds*smoothstep(.54,.79,noise(q*.000115+uTime*.00049));
  water*=cloud;

  // Filter the reflected horizon more strongly than the small bright
  // glints, so distant coastlines don't shimmer on individual ripples.
  vec2 slopeR=wind*(largeSlope+ripple*.22);
  vec3 ray=reflect(-eye,normalize(vec3(-slopeR.x,1.,-slopeR.y)));
  float skyAngle=max(.0,ray.y);
  vec3 reflection=mix(horizon(ray),uDeep,1.-exp(-skyAngle*4.8));
  reflection=mix(reflection,cloudLight(ray),.72*uMist);
  float traceWeight=smoothstep(.024,.122,ray.y)*(1.-grazing*.84)*(1.-smoothstep(6500.,10500.,dist));
  if(uTrace>.5 && traceWeight>.01 && ray.y<.68){
    vec3 traced=bounce(p+vec3(0.,2.,0.),ray,reflection);
    reflection=mix(reflection,traced,traceWeight);
  }
  reflection=reflectScene(p,slope,reflection);
  reflection=mix(reflection,horizon(ray)*.81,grazing*(.39+.52*sat(footprint*.046)));
  vec3 col=mix(water,reflection,.107+.73*fresnel+.069*(1.-sand));
  // A broader, lower sun lobe represents unresolved waves in distant water.
  vec3 H=normalize(eye+uSun);
  float broad=sat(dot(ray,uSun));
  float spec=sat(dot(H,normalSea));
  float blur=smoothstep(.15,7.,footprint);
  float highlight=pow(spec,mix(760.,238.,blur))*mix(1.62,.57,blur);
  float glow=.142*pow(broad,18.)+.425*pow(broad,102.);
  col+=uRadiance*(glow+highlight*(1.-.76*grazing))*cloud*(1.-uMist);

  // An advancing line of broken foam follows the submerged contour,
  // with a thin veil draining behind it. Reduce contrast at grazing angles.
  float nearShore=1.-smoothstep(3.,12.,depth);
  if(nearShore>.0){
    float breaker=.5+.5*cos(depth*1.12+t*1.38+chop.g*5.+gust.r*8.);
    float patches=smoothstep(-.18,.27,grain+.53*chop.r+.27*gust.b);
    float lip=1.-smoothstep(.15,1.85+shoreWidth,depth);
    float foam=lip*(.17+.46*patches)+nearShore*patches*(.21+.37*breaker);
    foam*=1.-.67*smoothstep(1.,14.,footprint);
    col=mix(col,vec3(.82,.924,.933)*(.58+.42*uWarm)*cloud,sat(foam));
  }
  col*=1.-planeShadow(p);
  gl_FragColor=vec4(air(col,p),1.);
}
`
