precision highp float;
uniform sampler2D uNoise, uSky;
uniform vec2 uRatio;
uniform vec3 uRight,uUp,uLook;
uniform float uTime, uSun, uHaze, uPixel;
uniform int uScene, uPan;
varying vec2 coord;
const float PI=3.14159265359;
const float TAU=6.28318530718;
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec2 rip(vec2 p){
 vec2 f=fract(p);return texture2D(uNoise,(floor(p)+f*f*(3.-2.*f)+.5)/512.,-16.).rg-.5;
}
vec3 environment(vec3 d,float blur){
 float az=atan(d.x,-d.z)/TAU+.5;
 float h=asin(clamp(abs(d.y),0.,1.))*2./PI;
 return textureLod(uSky,vec2(az,h),blur).rgb;
}
vec3 water(vec3 ray){
 float y=-ray.y;
 float calm=uScene==1?.18:(uScene==2?.45:1.);
 // Intersect the eye ray with a water plane. Advect independent capillary and swell scales.
 vec2 sea=ray.xz/(y+.00038);
 float t=uTime;
 vec2 a=vec2(1.12,-.1),b=vec2(.07,1.31);
 vec2 p=vec2(dot(sea,a),dot(sea,b));
 vec2 slope=vec2(0.);
 float scale=1.5;
 float amp=.28;
 float footprint=uPixel/(y*y+.0000001);
 vec2 motion=vec2(.094,.24)*t;
 for(int k=0;k<6;k++){
  
  float attenuation=1.-smoothstep(.63,2.0,footprint*scale);
  vec2 q=p*vec2(.84,1.27)*scale+motion;
  slope+=amp*rip(q)*attenuation;
  p=mat2(.980,-.199,.199,.980)*p;
  scale*=2.28;amp*=.80;motion=motion.yx*1.28*vec2(-1.,1.);
 }
 float fade=smoothstep(.005,.156,y);
 // Coarser far-field ripples in angular coordinates. Smooth near/far transition.
 vec2 ring=ray.xz/max(.08,length(ray.xz));
 vec2 uv=ring*(92.+5.9*y)+vec2(.82,-.14)*t;
 vec2 angular=rip(uv+vec2(27.,230.)*y)+.52*rip(uv*1.7+vec2(-19.,222.)*y-motion*.017);
 slope+=angular*(.070+.058*(1.-fade))*smoothstep(.0,.050,y);
 // Fine rings taper before the horizon. Angle is embedded in xz to keep the seam continuous.
 float fineMix=smoothstep(.0,.06,y);
 slope+=fineMix*(.069*rip(ring*105.+vec2(113.,247.)*y+.878*t )+.057*rip(ring*147.+vec2(320.,415.)*y-.65*t));
 slope+=.077*smoothstep(.0,.075,y)*rip(ring*194.+vec2(92.,375.)*y+t*.41);
 slope*=calm*(.073+.096*fade);
 vec3 normal=normalize(vec3(slope.x,1.,slope.y));
 vec3 reflec=reflect(ray,normal);
 reflec.y=abs(reflec.y);
 float rough=.62+1.91*calm+.5*fade;
 vec3 sunDir=vec3(0.,sin(radians(uSun)),-cos(radians(uSun)));
 float l=length(reflec-sunDir);
 vec3 tint=mix(vec3(.072,.085,.165),vec3(.013,.025,.063),smoothstep(0.,10.,-uSun));
 vec3 c=environment(reflec,rough);
 // Compress low-angle highlights and tint the light returned by the deeper water.
 float flicker=dot(slope,vec2(.54,1.23));
 float fres=pow(1.-clamp(dot(-ray,normal),0.,1.),2.2);
 float reflectance=.30+.59*fres;
 if(uScene==1)reflectance=.45+.48*fres;
 c=mix(tint,c,reflectance)+flicker*vec3(1.11,.82,1.20);
 c+=vec3(1.,.73,.37)*(1.-smoothstep(.001,.035,l))*smoothstep(-.2,1.,uSun);
 c+=vec3(.12,.051,.019)*exp(-12.*length(reflec.xz-vec2(0.,-1.)))*fres*smoothstep(-6.,1.,uSun);
 if(uScene==0){
  float w=pow(max(0.,-ray.z),5.);
  float after=exp(-pow(abs(uSun+2.55)/3.7,2.));
  c=mix(c,c*vec3(1.106,.873,.762)+vec3(.032,.0,.005),w*after);
 }
 c=mix(c,environment(normalize(vec3(ray.x,.003,ray.z)),1.4),.33*uHaze*exp(-y*9.8));
 return c;
}
void main(){
 vec2 s=coord*2.-1.;
 vec3 d=normalize(uLook+uRight*s.x*uRatio.x+uUp*s.y*uRatio.y);
 if(uPan==1){
  float a=PI*s.x;float h=s.y*PI*.5;
  d=vec3(sin(a)*cos(h),sin(h),-cos(a)*cos(h));
 }
 vec3 color;
 if(d.y<0.)color=water(d);else color=environment(d,0.);
 color+=(hash(gl_FragCoord.xy)-.5)*.004;
 gl_FragColor=vec4(color,1.);
}
