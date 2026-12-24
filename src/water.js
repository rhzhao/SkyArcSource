import {passGLSL} from './seaPass.js'
import {surfGLSL} from './surf.js'
import {bottomGLSL} from './tide.js'
import {swellGLSL} from './swells.js'
// Ocean shading is evaluated in world metres. Reuse the terrain, weather,
// noise and height-field reflection. Low flybys also use the planar mirror.
export const ocean=bottomGLSL+swellGLSL+passGLSL+surfGLSL+`
uniform sampler2D uWindWaves,uReef;
uniform vec3 uReefOrigin;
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
  float bed=seaBed(q);
  float depth=max(0.,-bed);
  // The height and its two derivatives come from the same spectrum as the
  // mesh. Keep sampling this field past the end of the geometric wave grid.
  // Individual wavelengths (not camera distance) decide when a crest fades.
  float amp=smoothstep(1.45,12.,depth);
  vec3 swell=seaField(q,t,footprint)*(amp*seaScale);
  vec2 gustUV=s*vec2(.00034,.00019)-vec2(.00072,.00009)*t;
  vec3 gust=texture2D(uNoise,gustUV).rgb-vec3(.57,.41,.5);
  vec2 waveUV=s*vec2(.00567,.00289)-vec2(.0143,.00093)*t;
  vec3 chop=texture2D(uNoise,waveUV+gust.gr*.054).rgb-vec3(.57,.41,.5);
  vec2 bending=texture2D(uNoise,mat2(.0018,.00076,-.00094,.0014)*s+vec2(-.002,.0006)*t).rg-vec2(.57,.41);

  // World-anchored wave packets of different sizes travel at different
  // phase speeds. Explicit gradients preserve the long crest direction
  // under a grazing camera and integrate smaller capillaries into roughness.
  vec2 shear=17.*gust.gr+5.*bending+vec2(1.1,-2.7)*chop.g;
  // Open-ocean variation in fetch grows at coastline-map scales. Break
  // the very long wind trains into differently moving groups in the distance.
  float highView=smoothstep(80.,755.,dist);
  float fetch=clamp(.67+1.61*gust.g-1.3*bending.r+.7*chop.g,.12,1.);
  float resolveBody=mix(1.,.165+.52*fetch,highView);
  swell*=resolveBody;
  vec2 shelf=s+shear;
  mat2 crossSea=mat2(.851,-.526,.526,.851);
  vec4 mid=textureGrad(uWindWaves,(shelf-vec2(4.11,.17)*t)/184.,dx/184.,dy/184.)-.5;
  vec4 fineWave=textureGrad(uWindWaves,(crossSea*(s+.24*shear)-vec2(2.06,-.42)*t)/39.,
                           crossSea*dx/39.,crossSea*dy/39.)-.5;
  vec4 micro=vec4(0.);
  if(uLow<.5&&footprint<1.6){
    vec2 tilt=s+vec2(.092,-.068)*mid.a+.63*bending;
    micro=textureGrad(uWindWaves,(tilt-vec2(.95,.12)*t)/7.34,dx/7.34,dy/7.34)-.5;
    micro*=1.-smoothstep(.35,1.6,footprint);
  }
  float residual=.82*mid.a+.51*fineWave.a+.24*micro.a;
  float breaking=.61*mid.b+.38*fineWave.b+.22*micro.b;
  // Shorter intersecting wave trains split the tops of the longer swells.
  // Distort the phase slowly in world space to avoid rigid parallel bands.
  vec3 kx=vec3(.318,.471,.824),kz=vec3(.073,-.166,.371);
  vec3 phase=s.x*kx+s.y*kz-t*vec3(1.79,2.21,2.98)
             +vec3(bending.x,bending.y,7.*gust.x)*vec3(9.4,14.6,1.)
             +vec3(4.2*gust.y,3.7*gust.x,8.3*chop.g);
  vec3 resolved=1.-smoothstep(vec3(.91),vec3(2.86),fwidth(phase));
  vec3 windSea=sin(phase)*resolved;
  vec3 stepSlope=cos(phase)*resolved*vec3(.147,.084,.037);
  vec2 facets=vec2(dot(kx,stepSlope),dot(kz,stepSlope));
  float gustPower=clamp(1.+1.26*gust.r+.81*bending.y,.48,1.56);
  vec2 largeSlope=facets*gustPower*resolveBody+.054*gust.rg+.045*bending;
  vec2 ripple=vec2(.226,.142)*chop.rg;
  vec2 flutter=(.188*mid.rg+.168*(fineWave.rg*crossSea)+.112*micro.rg);
  ripple=.49*ripple+flutter*(.64+.42*gustPower);
  float grain=chop.b+residual*.76+breaking*.42;
  if(uLow<.5 && footprint<2.5){
    mat2 scale=mat2(.034,-.019,.008,.016);
    vec2 uv=scale*(s-vec2(.97,-.17)*t)+chop.gr*.035;
    vec3 cap=textureGrad(uNoise,uv,scale*dx,scale*dy).rgb-vec3(.57,.41,.5);
    float fine=1.-smoothstep(.35,2.5,footprint);
    ripple+=fine*vec2(.078,.058)*cap.rg;
    grain+=fine*(cap.b+.41*cap.r);
  }
  // Use the actual depth contour for refraction on the shelf. A single
  // crest moves onto the beach, spills and then drains into the backwash.
  // Filter it on steep shores where a pixel spans several depth bands.
  float shoreTime=onshore(q,depth,t);
  float shoreFilter=1.-smoothstep(.80,2.91,fwidth(shoreTime));
  float shore=(1.-smoothstep(5.,16.,depth))*shoreFilter;
  float lipHeight=sin(shoreTime)*shore;
  vec2 breakerSlope=vec2(0.);
  if(shore>.001){
    vec2 seaDir=textureLod(uTerrain,(q/32.+512.5)/1025.,0.).ba*2.-1.;
    seaDir/=max(.035,length(seaDir));
    breakerSlope=seaDir*(.171*cos(shoreTime)*(1.+sin(shoreTime))*shore*smoothstep(.28,2.6,depth));
  }
  float detail=mix(.19,1.,smoothstep(.18,3.8,depth));
  vec4 passField=seaPass(q,t)*smoothstep(1.,4.,depth);
  vec2 bodySlope=swell.yz+breakerSlope+passField.yz;
  vec2 slope=bodySlope+detail*wind*(largeSlope+ripple*(.69+.51*gust.g));
  // Broaden the sun glint over unresolved normal variations instead of
  // letting a high exponent switch individual pixels on and off.
  // Estimate before any distance filtering. Differentiating the filtered
  // normal again would require undefined second derivatives on WebGL.
  vec2 sigma=fwidth(chop.rg)*vec2(.226,.142);
  vec3 waveWidth=min(vec3(1.),fwidth(phase))*vec3(.049,.042,.031)*resolved;
  float variance=dot(sigma,sigma)+dot(waveWidth,waveWidth)
      +.0046*smoothstep(.1,2.9,footprint)+.004*smoothstep(1.7,13.,footprint);
  float cutOff=1.-smoothstep(1.3,9.,footprint);
  float shoreWidth=min(2.4,fwidth(depth)*.55);
  // Keep derivatives above the dry-pixel test. A fixed ownership rule on
  // the original shoreline prevents depth ties even with the long far clip.
  if(bed>=0.)discard;
  vec3 normalSea=normalize(vec3(-slope.x,1.,-slope.y));
  float nv=sat(dot(eye,normalSea));
  float grazing=1.-smoothstep(.02,.175,eye.y);
  float fresnel=pow5(1.-mix(nv,max(.057,eye.y),.67*grazing));

  // Depth-dependent blue/green attenuation and patches of cloud shadow.
  float sand=exp(-depth*.032);
  vec3 water=mix(vec3(.009,.085,.149),vec3(.023,.391,.425),sand);
  water+=vec3(.019,.081,.093)*(gust.r+.54*chop.g);
  water*=.58+.44*uWarm.b;
  float plume=smoothstep(-.23,.24,gust.r+.45*bending.y-.24*gust.g);
  water+=vec3(.012,.061,.047)*plume+vec3(.023,.086,.074)*residual;
  float cloud=1.-.19*uClouds*smoothstep(.54,.79,noise(q*.000115+uTime*.00049));
  // A wind-facing facet catches more light, while the trough is shaded
  // by the neighbouring crest. This remains visible away from the sun path.
  float relief=.62*swell.x+.54*passField.x+.56*residual+amp*gustPower*resolveBody*dot(windSea,vec3(.128,.071,.026))+.213*lipHeight;
  float windLight=dot(-bodySlope-detail*wind*largeSlope,uSun.xz);
  water*=cloud*clamp(1.+.282*relief+1.65*windLight,.46,1.56);
  float transmitted=smoothstep(.035,.74,relief+.34*windLight);
  water+=vec3(.011,.058,.053)*transmitted*cloud*(.61+.39*uWarm.b);
  float shoal=(1.-smoothstep(.1,7.2,depth))*(.7+.29*chop.g);
  vec3 bedColour=mix(vec3(.69,.605,.436),vec3(.214,.618,.561),smoothstep(.06,4.8,depth));
  water=diffuseGI(p,vec3(0.,1.,0.),water)*.86+.14*water;
  water=mix(water,bedColour*(.46+.54*uWarm)*cloud,shoal);

  // Filter the reflected horizon more strongly than the small bright
  // glints, so distant coastlines don't shimmer on individual ripples.
  vec2 slopeR=bodySlope+detail*wind*(largeSlope*.74+ripple*.47);
  vec3 ray=reflect(-eye,normalize(vec3(-slopeR.x,1.,-slopeR.y)));
  float skyAngle=max(.0,ray.y);
  vec3 reflection=mix(horizon(ray),uDeep,1.-exp(-skyAngle*4.8));
  reflection=mix(reflection,cloudLight(ray),.72*uMist);
  float traceWeight=smoothstep(.024,.122,ray.y)*(1.-grazing*.84)*(1.-smoothstep(6500.,10500.,dist));
  if(uTrace>.5 && traceWeight>.01 && ray.y<.68){
    vec3 traced=bounce(p+vec3(0.,2.,0.),ray,reflection);
    reflection=mix(reflection,traced,traceWeight);
  }
  // Project the mirror onto the mean sea plane, not a second distorted
  // plane. Let the slope, not a discontinuous height test, move its image.
  float closeSea=1.-smoothstep(55.,450.,dist);
  reflection=mix(reflection,reflectScene(vec3(q.x,0.,q.y),slopeR*(1.+1.54*closeSea),reflection),
                 1.-closeSea*(.145+.17*grazing));
  reflection=mix(reflection,horizon(ray)*.81,grazing*(.39+.52*sat(footprint*.046)));
  vec3 col=mix(water,reflection,.107+.73*fresnel+.069*(1.-sand));
  // A broader, lower sun lobe represents unresolved waves in distant water.
  vec3 H=normalize(eye+uSun);
  float broad=sat(dot(ray,uSun));
  float spec=sat(dot(H,normalSea));
  float blur=smoothstep(.15,7.,footprint);
  float power=mix(760.,238.,blur);
  float broadening=1./(1.+power*.113*variance);
  float highlight=pow(spec,power*max(.21,broadening))*mix(1.62,.57,blur)*sqrt(broadening);
  float glow=.142*pow(broad,18.)+.425*pow(broad,102.);
  col+=uRadiance*(glow+highlight*(1.-.76*grazing))*cloud*(1.-uMist);

  // Foam at the front of the breaker and a wider, patchy spent wake
  // behind it. The narrow edge stays wet between passing breakers.
  float grainMask=smoothstep(-.27,.31,grain+.55*chop.g+.18*gust.r);
  float lip=1.-smoothstep(.09,1.1+shoreWidth,depth);
  float spilling=smoothstep(.44,.985,sin(shoreTime+.32))*(.76+.51*chop.r);
  float receding=smoothstep(-.34,.916,sin(shoreTime-1.14));
  float group=smoothstep(-.42,.22,.52*bending.y+.85*chop.g+.62*grain+.19*mid.r);
  float kettle=washHeight(q,arrival(q,t));
  float wash=shore*(spilling*(.29+.80*grainMask)+.46*receding*grainMask)*(.45+.68*group);
  wash+=lip*(.24+.59*grainMask)*(.52+.38*kettle);
  wash*=1.-.91*smoothstep(.52,3.65,footprint);
  vec2 tile=(q-uReefOrigin.xy)/512.;
  if(uReefOrigin.z>.5&&dist<211.){
    float edge=textureLod(uReef,tile+(chop.rg+mid.rg)*.008,0.).r;
    float spray=sin(arrival(q,t)+1.41*(1.-edge));
    float extent=1.-smoothstep(139.,211.,dist);
    float collar=smoothstep(.052,.89,edge+grain*.26-.091+.19*spray);
    wash+=extent*collar*(.29+.77*grainMask)*(.7+.35*spray);
    col+=vec3(.055,.164,.146)*extent*edge;
  }
  // A high swell alone never produces a band of white water. Only local
  // convergence of steep facets, breaking chop and a gust sheds aerated
  // water. Integrate short-lived bubbles out before the top-down view.
  float facing=-dot(bodySlope,wind[0]);
  float shearBreak=smoothstep(.05,.189,facing+.038*gust.r);
  float collapse=smoothstep(.055,.337,breaking+.22*chop.g+.25*residual+.19*grain);
  float steep=smoothstep(.15,1.19,relief+.33*chop.g);
  float aerated=collapse*steep*shearBreak*(.30+.88*grainMask)*amp;
  aerated*=1.-smoothstep(.26,1.67,footprint);
  aerated*=1.-smoothstep(153.,862.,dist);
  float streak=smoothstep(-.14,.24,grain+.31*mid.a+.19*residual);
  float plumeWhite=passField.w*(.21+.93*streak+.28*grainMask);
  wash+=plumeWhite*cutOff;
  col+=vec3(.019,.14,.137)*min(1.,passField.w);
  float sunlight=1.-.38*cityShade(vec3(q.x,0.,q.y));
  col*=sunlight;
  vec3 froth=vec3(.853,.949,.974)*(.48+.5*uWarm)*cloud;
  col=mix(col,froth,sat(wash*(.7+.43*grainMask)+aerated*cutOff));
  col*=1.-planeShadow(p);
  gl_FragColor=vec4(air(col,p),1.);
}
`
