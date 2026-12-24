// Twilight360, visual study. Angles in radians except uSun (degrees).
// This part of the model operates in display colours, not spectral radiance.
precision highp float;
uniform sampler2D uNoise, uTown;
uniform vec2 uRatio; // tangent of horizontal/vertical half angle
uniform vec3 uRight, uUp, uLook;
uniform float uSun, uCloud, uHaze, uTime;
uniform int uScene, uPan;
varying vec2 coord;
const float PI=3.14159265359;
const float TAU=6.28318530718;
const mat2 rot=mat2(0.8,0.6,-0.6,0.8);
float sat(float x){return clamp(x,0.,1.);}
float sq(float x){return x*x;}
float bell(float x){return exp(-x*x);}
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
float n(vec2 p){vec2 f=fract(p);return texture2D(uNoise,(floor(p)+f*f*(3.-2.*f)+.5)/512.,-20.).r;}
float detail(vec2 p){
 float r=.51*n(p); p=rot*p*2.03+17.1;
 r+=.255*n(p);p=rot*p*2.08+7.1;
 r+=.13*n(p);p=rot*p*2.06;
 r+=.066*n(p);p=rot*p*2.1;
 return r+.039*n(p);
}
float billow(vec2 p){
 float r=.5*n(p); p=rot*p*2.03; r+=.29*n(p);p=rot*p*2.08+19.;
 return r+.15*n(p)+.06*n(rot*p*2.13);
}
vec3 stars(vec3 d,float z){
 // Tangent grids are projected on three planes, avoiding an azimuth seam.
 vec3 col=vec3(0.);
 vec3 k=d;
 for(int i=0;i<3;i++){
  vec2 q=k.xy*130.+103.7;
  vec2 g=floor(q);
  float h=hash(g+47.1*float(i));
  float r=length(fract(q)-.22-.56*vec2(hash(g+1.),hash(g-3.)));
  float b=smoothstep(.955,1.,h);
  col+=smoothstep(.4,.75,abs(k.z))*(.24+.7*b)*b*(bell(r/(.045+.09*b))+.10*bell(r/.34))*mix(vec3(.57,.70,1.),vec3(1.,.85,.74),hash(g+4.));
  k=k.zxy;
 }
 return col*smoothstep(.08,.5,z);
}
vec3 aurora(vec3 d,float y){
 // An independent light source at night; magnetic axis intentionally offset from sun.
 vec2 q=d.xz/(y+.065);
 float t=uTime*.022;
 float glow=0., core=0., strands=0.;
 for(int i=0;i<3;i++){
  float k=float(i);
  vec2 p=rot*q*(.61+.26*k);
  p.x+=.17*sin(p.y*3.+k);
  float f=p.y+1.12+.92*k+.38*sin(p.x*2.3+t+k)+.18*sin(p.x*4.6+k+t)+.09*sin(8.*p.x-t);
  float lace=.48+.36*n(vec2(p.x*15.+t,k))+.26*n(vec2(p.x*109.-t,20.+k));
  float fall=1./(1.+k);
  core+=bell(f/.17)*lace*fall;
  glow+=bell(f/.68)*lace*fall;
  strands+=bell((f-.31)/.53)*lace*n(vec2(p.x*57.-1.3*t,k))*fall;
  q=mat2(.957,.291,-.291,.957)*q;
 }
 return (vec3(.205,.013,.346)*glow+vec3(.19,.052,.33)*core+vec3(.22,.025,.284)*strands)*smoothstep(.01,.14,y);
}
vec3 sky(vec3 d, float water){
 float y=max(d.y,0.);
 float a=radians(uSun);
 vec3 light=vec3(0.,sin(a),-cos(a));
 float sunSep=length(d-light);
 float az=-d.z/max(length(d.xz),.00001);
 float pole=1.-smoothstep(.68,1.,y);
 float face=(az*.5+.5)*pole;
 float west=pow(max(face,0.),3.1);
 float back=pow(max(0.,-az),1.55)*pole;
 float day=smoothstep(-2.,5.,uSun);
 float rose=bell((uSun+2.9)/3.45);
 float dusk=1.-smoothstep(-7.,-1.,uSun);
 float night=1.-smoothstep(-12.,-5.5,uSun);
 float clear=1.-uHaze;
 float h=asin(min(.99999,y));
 // Shared base, then the solar sector and the antisolar sector diverge.
 vec3 zen=mix(vec3(.116,.141,.35),vec3(.19,.343,.65),day);
 zen=mix(zen,vec3(.032,.054,.163),dusk);
 vec3 c=mix(zen, mix(vec3(.54,.53,.77),vec3(.52,.65,.85),day),exp(-2.9*y));
 c=mix(c,mix(vec3(.81,.66,.78),vec3(.96,.809,.718),day),exp(-9.3*y)*(.90-.58*dusk));
 c*=1.-.48*dusk;
 // Blue-grey shadow, short-lived pink arc above it, tapering sideways.
 float dep=max(0.,-a);
 float edge=.018+dep*1.84;
 float anti=smoothstep(-.23,1.7,-uSun)*(1.-smoothstep(3.6,8.,-uSun))*back*(1.-.8*uHaze);
 float shadow=1.-smoothstep(edge*.46,edge+.034,h);
 c=mix(c,vec3(.256,.333,.51)+vec3(.072,.063,.08)*exp(-38.*h),shadow*anti*.97);
 c=mix(c,vec3(.996,.646,.728),anti*.79*bell((h-edge-.059)/(.055+.31*dep)));
 c+=vec3(.068,.018,.063)*back*bell((h-.27)/.20)*rose;
 // A rose-violet lobe above a progressively thinner warm horizon.
 float high=.30+uSun*.021;
 vec3 peach=mix(vec3(1.00,.282,.103),vec3(1.,.716,.45),day);
 vec3 pink=mix(vec3(.93,.415,.654),vec3(1.,.74,.75),day);
 vec3 warm=mix(peach,pink,smoothstep(.0,.17+.075*day,h));
 warm=mix(warm,mix(vec3(.538,.29,.695),vec3(.604,.61,.84),day),smoothstep(.104,.54+.07*day,h));
 warm=mix(warm,zen,smoothstep(.31,.95,h));
 warm*=1.-.35*dusk;
 float halo=pow(max(face,0.),1.62)*(.52+.48*rose);
 c=mix(c,warm,halo);
 c+=rose*vec3(.123,.046,.127)*west*bell((h-high)/.185);
 c+=vec3(.179,.185,.134)*exp(-2.9*sunSep)*west*(1.-dusk);
 c+=vec3(.192,.332,.154)*bell((h-.025)/(.043+.043*day))*pow(max(face,0.),8.)*(1.-.77*dusk);
 c+=vec3(.108,.214,.133)*bell((h-.108)/.071)*pow(max(face,0.),13.)*rose;
 c+=vec3(.22,.19,.10)*exp(-9.0*sunSep)*day;
 float streak=bell((h-.012)/.031)*(.46+.54*west)*rose*face;
 c=mix(c,vec3(.996,.295,.093),streak*.54);
 c+=vec3(.18,.245,.155)*bell((h-.095)/.074)*west*rose;
 c=mix(c,vec3(.245,.155,.463),.47*rose*smoothstep(.32,.83,h)*west);
 // Soft shoulders keep the solar sector bright but preserve distinctions in the glow.
 c=min(c,vec3(.87))+(1.-exp(-max(c-.87,vec3(0.))*6.4))*.13;
 if(uScene==2)c=mix(c,vec3(.95,.872,1.),.575*smoothstep(.11,.72,h)*(1.-dusk));
 c=mix(c,vec3(.017,.026,.086)+vec3(.141,.105,.18)*exp(-6.*y),night);
 c+=vec3(.145,.053,.021)*exp(-23.*y)*dusk*west*(1.-.88*night);
 c+=vec3(.06,.017,.064)*exp(-9.*y)*night;
 if(uScene==1){
  c+=smoothstep(3.,9.,-uSun)*vec3(.103,.006,.139);
  c+=aurora(d,y)*smoothstep(3.,9.,-uSun);
  c+=vec3(.44,.069,.355)*bell((h-.13)/.17)*smoothstep(4.,10.,-uSun);
 }
 if(night>.001)c+=stars(d,y)*night*(1.-water*.53);
 vec3 air=mix(vec3(.871,.758,.805),vec3(.986,.83,.728),west)*(1.-.51*dusk-.31*night);
 float veil=exp(-y*5.25)*uHaze;
 c=mix(c,air,veil*.54);
 // The disc vanishes across the waterline. The radiance lobe stays.
 float disc=(1.-smoothstep(.0041,.0053,sunSep))*smoothstep(-.34,.06,uSun);
 c+=vec3(1.,.871,.597)*disc*(1.-uHaze*.48);
 c+=vec3(.075,.113,.115)*bell(sunSep/.035)*smoothstep(-1.,2.,uSun);
 if(uCloud>.001 && y>.0003){
  // Direction to intersections with two rounded shells. Heights in km, Earth radius 6371 km.
  vec2 wind=vec2(0.);
  vec2 cir=d.xz*2./(y+sqrt(y*y+.00267));
  vec2 p=rot*cir*vec2(.68,2.19)+wind;
  float braid=billow(p*.63);
  float thread=detail(p+vec2(braid*.85,braid*1.24));
  float wisp=smoothstep(.28,.74,thread+.18*(braid-.50))*smoothstep(.012,.24,y);
  vec3 cirCol=mix(vec3(.69,.56,.82),vec3(1.08,.726,.81),west*.88+.10);
  float hiSun=uSun+degrees(dot(cir,vec2(0.,-1.))*8.5/6371.);
  float hiLit=smoothstep(-3.8,-2.1,hiSun);
  cirCol=mix(vec3(.51,.42,.665),cirCol,hiLit);
  cirCol=mix(cirCol,vec3(.28,.195,.39),dusk)* (1.-.61*night);
  c=mix(c,cirCol,wisp*(.49+.25*west)*uCloud*(1.-night*.6));
  vec2 shell=d.xz*2./(y+sqrt(y*y+.00094));
  vec2 q=rot*shell*vec2(1.12,.94)+wind*1.36;
  vec2 curl=vec2(billow(q*.64),billow(q*.56-17.))-.5;
  vec2 r=q+.45*curl;
  float coarse=billow(r*.7+6.9);
  float fine=detail(r*2.85+curl*1.6);
  float lines=0.;
  float mass=.58*coarse+.42*fine;
  if(uScene!=1){
   vec2 row=vec2(shell.x*1.42,shell.y*1.45+shell.x*.23)+wind;
   float ac=detail(row*2.04+curl*1.15);
   lines=sin(11.2*row.y+curl.y*3.9+1.9*coarse);
   // Fixed-world local cloud patches. shell * 3 is the horizontal offset in km.
   vec2 km=shell*3.;
   float localPatch=smoothstep(.32,.70,billow(.15*km+vec2(5.8,2.1)));
   float bank1=exp(-dot(km-vec2(-1.,-5.),km-vec2(-1.,-5.))/28.);
   float bank2=exp(-dot(km-vec2(5.,2.),km-vec2(5.,2.))/12.);
   float cover=max(localPatch*.68,max(bank1,bank2));
   mass=.47*ac+.30*fine+.23*coarse+.079*lines-(1.-cover)*(uScene==2?.14:.235);
  }
  float threshold=.668-.241*uCloud;
  float erosion=billow(11.8*r+curl*2.);
  mass+=.080*(erosion-.5);
  float opening=west*exp(-sq(h/.214))*.102;
  if(uScene==2)opening*=.19;
  float density=mass-threshold-opening;
  float shade=smoothstep(-.034,.19,density);
  float alpha=smoothstep(-.012,.080,density)*(.89+.11*shade)*smoothstep(.018,.122,y);
  alpha*=smoothstep(.003,.19,uCloud);
  float silver=smoothstep(-.02,.012,density)*(1.-smoothstep(.01,.078,density));
  float normal=clamp((fine-coarse)*1.25+.5,0.,1.);
  // Local geometric cut-off for direct sunlight, different on opposite sides of the sky.
  float localSun=uSun+degrees(dot(shell,vec2(0.,-1.))*3./6371.);
  float lit=smoothstep(-2.68,-.90,localSun);
  vec3 base=mix(vec3(.235,.182,.382),vec3(.13,.197,.35),day);
  base=mix(base,vec3(.064,.044,.148),dusk);
  vec3 edgeTint=mix(vec3(.523,.449,.635),vec3(.90,.49,.604),west);
  edgeTint=mix(edgeTint,vec3(.203,.126,.302),dusk);
  vec3 dark=mix(edgeTint,base,.18+.82*shade);
  dark+=vec3(.063,.039,.097)*(normal-.42);
  dark+=lit*vec3(.282,.109,.068)*(.15+.85*face)*(.23+.77*normal);
  dark+=silver*(.12+.88*lit)*mix(vec3(.152,.136,.134),vec3(.41,.222,.152),face);
  dark=mix(dark,vec3(.057,.016,.106)*(.58+.65*normal),night);
  dark=mix(dark,c,.49*(1.-smoothstep(.025,.245,y))+.03);
  if(uScene==2)dark=mix(dark,vec3(.24,.211,.391),.32*(1.-night));
  c=mix(c,dark,alpha*(.86+.14*shade));
  c+=vec3(.056,.045,.064)*silver*(.18+.82*lit)*smoothstep(.018,.12,y)*smoothstep(.04,.21,uCloud);
  // Slender lower banks in shadow, open toward the main afterglow.
  if(uScene==1){
  vec2 low=d.xz*2./(y+sqrt(y*y+.00034));
  float bank=billow(low*vec2(.83,1.42)+wind*3.2+13.);
  float b=smoothstep(.011,.04,y)*(1.-smoothstep(.10,.27,y))*smoothstep(.76-uCloud*.25,.87-uCloud*.28,bank-.115*west);
  c=mix(c,mix(vec3(.38,.275,.404),vec3(.055,.022,.105),night),b*.79);
  }
 }
 return mix(c,air,veil*.51);
}
vec3 land(vec3 d, vec3 c){
 float t=smoothstep(1.,10.,-uSun);
 float h=d.y;
 vec2 k=normalize(d.xz+vec2(1e-8));
 float distant=billow(k*6.8+25.)*.63+detail(k*23.8+2.)*.29+.08*n(k*155.);
 float nearHill=detail(k*8.9-10.9);
 float gain=uScene==1?.155:(uScene==2?.062:.032);
 float ridge=.006+gain*(.28+.72*smoothstep(-.9,.93,k.y))*(distant+.11);
 float front=.003+gain*.72*nearHill*(.48+.55*smoothstep(-.9,.9,k.y));
 if (uScene==1){
   ridge+=.063*bell((k.x-.66)/.25)+.048*bell((k.x+.42)/.33)+.016*n(k*8.);
   front+=.024*bell((k.x+.48)/.32)+.006*n(k*22.);
 }
 if(uScene==0){
   float island=smoothstep(-.81,.9,k.y);
   ridge*=island; front*=island;
 }
 vec3 dusk=mix(vec3(.283,.218,.329),vec3(.064,.043,.119),t);
 vec3 nearCol=mix(vec3(.108,.111,.213),vec3(.032,.022,.062),t);
 if(h<ridge)c=mix(dusk,c,.138+uHaze*.53);
 if(h<front)c=mix(nearCol,c,.064+uHaze*.3);
 if(uScene==1){
   float line=front*.79+.0035+.005*n(k*2150.)+.002*n(k*997.);
   if(h<line)c=mix(vec3(.021,.017,.047),c,uHaze*.14);
 }
 if(uScene==2 && h<.41){
  float angle=atan(k.x,-k.y);
  vec4 b=texture2D(uTown,vec2(angle/TAU+.5,h/.41));
  c=mix(c,b.rgb*(1.-.40*t)+vec3(.09,.082,.11)*uHaze,b.a);
 }
 return c;
}
void main(){
 float lon=(coord.x-.5)*TAU;
 float lat=coord.y*PI*.5;
 vec3 d=vec3(sin(lon)*cos(lat),sin(lat),-cos(lon)*cos(lat));
 gl_FragColor=vec4(land(d,sky(d,0.)),1.);
}
