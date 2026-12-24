import * as T from 'three'

// Independent, periodic channels give a rolling contour and softer filaments.
// Filtering happens in object space. No frame noise or screen-space grain.
export function field(){
  const n=32,values=new Uint8Array(n**3*4)
  let seed=928234
  for(let i=0;i<values.length;i++){
    seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5
    values[i]=seed&255
  }
  // Rotated gradient of one smooth periodic potential per slice.
  // Its two transverse derivatives cancel in the discrete divergence.
  const point=(x,y,z)=>4*((x&31)+n*((y&31)+n*(z&31)))
  const potential=(x,y,z)=>values[point(x,y,z)]+values[point(x,y,z+1)]
  for(let z=0;z<n;z++)for(let y=0;y<n;y++)for(let x=0;x<n;x++){
    const i=point(x,y,z)
    values[i+2]=128+.249*(potential(x,y+1,z)-potential(x,y-1,z))
    values[i+3]=128-.249*(potential(x+1,y,z)-potential(x-1,y,z))
  }
  const t=new T.Data3DTexture(values,n,n,n)
  t.wrapS=t.wrapT=t.wrapR=T.RepeatWrapping
  t.format=T.RGBAFormat;t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true
  return t
}

export const vertex=`
uniform vec3 extents,uSun;
varying vec3 eye,entry,lightDir;
void main(){
  entry=position*extents;
  eye=(cameraPosition-modelMatrix[3].xyz)*mat3(modelMatrix);
  lightDir=uSun*mat3(modelMatrix);
  gl_Position=projectionMatrix*modelViewMatrix*vec4(entry,1.);
}`

export const fragment=`
uniform vec3 extents,amount;
uniform vec4 weather,surge;
uniform mat3 stream;
uniform float polarity;
uniform highp sampler3D eddies;
varying vec3 eye,entry,lightDir;

// End the integration at the first airframe surface. All dimensions are
// local to the fictional SA-07, including the swept roots of the two fins.
float hull(vec3 d,vec3 centre,vec3 size){
  vec3 o=(eye-centre)/size,rd=d/size;
  float a=dot(rd,rd),b=dot(o,rd),det=b*b-a*(dot(o,o)-1.);
  return det>0.?(-b-sqrt(det))/a:1e4;
}
float surfaceHit(vec3 d,float side){
  vec3 e=vec3(side*eye.x,eye.yz);
  d.x*=side;
  // Tapered wing. Its midplane drops from y=.14 to -.18 at the tip.
  float t=(.19-e.y-.048*e.x)/(d.y+.048*d.x+1.e-8);
  vec3 p=e+t*d;
  float s=(p.x-1.04)/6.94;
  float hit=1.e4;
  if(t>0.&&s>0.&&s<1.&&p.z>-4.30+5.97*s&&p.z<4.52-1.03*s&&
     p.x<7.98-.33*max(0.,p.z-1.67))hit=t;
  // Tailplane and outward-leaning fin.
  t=(.05-e.y-.032*e.x)/(d.y+.032*d.x+1.e-8);
  p=e+t*d;
  if(t>0.&&p.x>1.37&&p.x<4.77&&p.z>2.54+.76*p.x&&
     p.z<6.44+.29*p.x&&p.x+.37*(p.z-6.14)<4.82)hit=min(hit,t);
  t=(1.29+.55*e.y-e.x)/(d.x-.55*d.y+1.e-8);
  p=e+t*d;
  if(t>0.&&p.y>.44&&p.y<3.36&&p.z>-.02+1.34*p.y&&p.z<5.82+.15*p.y)hit=min(hit,t);
  return hit;
}

// This separate thin lens follows the arch of the forward canopy. Integrate
// its soft profile analytically to keep it continuous even at grazing angles.
float brow(vec3 d,float nearT,float farT){
  const vec3 centre=vec3(0.,1.93,-4.24);
  const vec3 radii=vec3(1.35,.255,.87);
  vec3 o=eye-centre;
  vec3 ray=d;
  ray.y-=.25*d.z;
  o.y-=.25*o.z;
  float t=clamp(-dot(o/radii,ray/radii)/dot(ray/radii,ray/radii),nearT,farT);
  vec3 p=o+t*ray;
  o.y+=.29*p.x*p.x;
  t=clamp(-dot(o/radii,ray/radii)/dot(ray/radii,ray/radii),nearT,farT);
  p=(o+t*ray)/radii;
  float h=max(0.,1.-dot(p,p));
  return h*h*min(1.45,1.6/length(ray/radii));
}

void main(){
  vec3 d=normalize(entry-eye);
  vec3 outT=(extents-sign(d)*eye)/max(abs(d),vec3(1.e-8));
  float start=length(entry-eye);
  float end=min(outT.x,min(outT.y,outT.z));
  end=min(end,hull(d,vec3(0.,.06,-6.16),vec3(.665,.62,4.12)));
  end=min(end,hull(d,vec3(0.,.11,-.48),vec3(1.31,.84,7.52)));
  end=min(end,hull(d,vec3(0.,.62,-3.29),vec3(.797,1.18,3.12)));
  end=min(end,hull(d,vec3(1.,0.,2.71),vec3(.91,.827,4.73)));
  end=min(end,hull(d,vec3(-1.,0.,2.71),vec3(.91,.827,4.73)));
  end=min(end,min(surfaceHit(d,1.),surfaceHit(d,-1.)));
  if(end<=start)discard;
  float collar=amount.x>.01?.52*amount.x*brow(d,start,end):0.;
  float steps=uLow>.5?17.:32.;
  float stride=(end-start)/steps;
  vec3 pos=entry+d*stride*.5;
  float trans=1.,illum=0.;
  float frontLight=pow5(max(0.,dot(d,lightDir)));
  // The shoulder stays attached to the canopy. The broad outer skirt
  // tilts with the relative wind, bounded during a tumble or a rapid skid.
  float tilt=min(.92,.20/max(.01,length(stream[2].xy)));
  float unfold=smoothstep(.0,.29,surge.x);
  float tear=surge.y;
  float radiusLimit=3.28+3.56*unfold+.7*weather.x+.69*tear;
  float spin=surge.x*14.5+surge.w;
  float sweep=1.42*tear-.29*(1.-unfold);
  for(int i=0;i<32;i++){
    if(float(i)>=steps||trans<.018)break;
    vec3 p=pos;
    pos+=d*stride;
    float x=abs(p.x),z=p.z;
    vec3 q=p+vec3(0.,-.11,1.55);
    q=mix(q,q*stream,tilt);
    q.z-=1.55;
    float radius=length(q.xy*vec2(.954,1.112));
    float sheet=0.,lip=0.,wing=0.;
    if(amount.x>.003&&radius<radiusLimit+.65&&z>-4.45&&z<4.79){
      // A rounded leading arc and a dense inner fold open into a broad
      // bell at the rear half of the wing. The aft fringe breaks up first.
      float upper=smoothstep(-1.3,1.65,q.y);
      float flare=smoothstep(1.6,7.9,radius);
      // Advect the outer fold into paired rolls. The envelope drifts
      // downstream while the filaments roll up along the detached lip.
      vec2 a=q.xy/max(.18,radius);
      float theta=spin+.59*q.z-1.82*radius+.87*a.x;
      float twist=.53*sin(theta+1.75*a.y)+.32*sin(.65*theta+3.7*a.x-1.25*a.y);
      float billow=twist*(.21+.81*flare+tear*.48);
      float front=-3.11+.734*radius+.004*radius*radius+.34*weather.z
        +sweep+(.23+.54*tear)*billow;
      front+=.17-.33*upper;
      float back=1.54+2.05*flare+.54*upper+.42*billow+.41*unfold;
      vec3 curved=q;
      curved.xy+=a*billow*1.05+vec2(-a.y,a.x)*.69*sin(theta*.81);
      curved.z+=.7*billow;
      vec3 uv=curved*vec3(.029,.029,.021)-vec3(.009,-.009,.153)*weather.w;
      // Two non-aligned scales, with a faster downstream flow away from
      // the axis. A collapsing cone erodes into individual patches.
      uv.z-=surge.x*(.052+.083*flare);
      vec4 sampleFlow=textureLod(eddies,uv,0.)-.5;
      vec2 roll=sampleFlow.rg;
      uv.xy-=sampleFlow.ba*(.047+.142*tear+.057*flare);
      vec2 fine=vec2(0.);
      if(uLow<.5)fine=textureLod(eddies,uv*2.49+vec3(.106,.32,.069*weather.w),0.).rg-.5;
      float cut=1.74*roll.x+1.18*fine.y+.83*dot(sampleFlow.ba,a)+.45*billow;
      float holes=smoothstep(-.63+tear*.86,.04+tear*.57,
          .27*roll.x+.8*roll.y+.68*fine.x+.43*twist+.16);
      float feather=smoothstep(.08,1.,(q.z-front)/max(.3,back-front));
      float edge=q.z-front+.24*roll.y+.11*fine.x;
      float rear=back-q.z+cut*(.55+.68*flare);
      float lead=smoothstep(-.38,.25,edge);
      lip=lead*(1.-smoothstep(.02,1.24,edge));
      float skirt=(1.-smoothstep(radiusLimit-1.09,radiusLimit+.36,radius-.96*cut-.49*billow))
         *smoothstep(.99,1.81,radius);
      float fade=smoothstep(-.52,1.08,rear)*(1.-smoothstep(3.73,4.79,z));
      float body=lead*(.55-.35*feather)+.78*lip;
      float erosion=1.+(.33+.85*feather)*roll.y+(.15+.38*feather)*fine.x;
      float ribbons=.71+.45*smoothstep(-.46,.49,roll.x+.62*fine.y);
      sheet=amount.x*body*skirt*fade*max(.06,erosion)*(.82+.34*upper)*ribbons*mix(1.,holes,.43+.57*tear);
      // Wisps join the swept shoulders to the main envelope.
      float seam=z+4.30-.86*(x-1.04)-sweep;
      float arch=.58-.048*x+.18*seam+.19*twist;
      float crest=1.-smoothstep(.08,.71,abs(p.y-arch));
      sheet+=.55*amount.x*crest*smoothstep(1.25,2.1,x)*(1.-smoothstep(5.9,7.96,x))
         *smoothstep(-.12,.5,seam)*(1.-smoothstep(.79,2.46,seam))*(1.+roll.y);
    }
    if(amount.y>.004){
      float span=sat((x-1.04)/6.94);
      float lead=-4.30+5.97*span,tail=4.52-1.03*span;
      float chord=sat((z-lead)/(tail-lead));
      float upper=.14-.32*span+polarity*(.12+.22*(1.-span));
      float height=(p.y-upper)*polarity;
      float core=.24+(.44+.42*amount.y)*sin(chord*2.54)*(1.-.6*span);
      float thick=.34+smoothstep(0.,.75,chord)*(1.25-.64*span);
      float spanMask=smoothstep(.79,1.98,x)*(1.-smoothstep(6.45,8.11,x));
      float w=smoothstep(lead-.44,lead+.28,z)*(1.-smoothstep(tail-1.1,tail+2.55,z));
      float cap=(1.-smoothstep(.16,1.,abs(height-core)/thick))*smoothstep(-.05,.22,height);
      float swirl=textureLod(eddies,p*.043-vec3(0.,0.,.23*weather.w),0.).r;
      wing=amount.y*spanMask*w*cap*(.49+.43*swirl);
    }
    // A tangential view crosses a much longer column than a frontal view.
    // Keep enough transmission to see the livery beneath the wing mist.
    float density=sheet*weather.y*(.48+.23*abs(d.z))+wing;
    if(density<.001)continue;
    float optical=trans*(1.-exp(-density*stride));
    vec3 normal=normalize(vec3(q.xy/max(radius,.1),-1.13));
    float sunlight=sat(.5+.5*dot(normal,lightDir));
    float lit=.214+.34*sunlight+.228*smoothstep(-4.9,4.9,p.y)+.24*lip;
    lit+=.095*min(1.,sheet)-.093*smoothstep(.35,3.8,q.z);
    illum+=optical*lit;
    trans-=optical;
  }
  float opacity=1.-trans;
  float lighting=illum/max(opacity,.001);
  vec3 shade=mix(vec3(.532,.622,.72),vec3(.976,.984,.997),sat(lighting));
  shade+=uRadiance*(.021+.081*frontLight)*(.51+.49*trans);
  shade*=mix(vec3(.989,.946,.89),vec3(1.),smoothstep(.04,.68,uSun.y));
  shade=min(shade,vec3(.926,.935,.952));
  float wisp=collar*weather.y*trans;
  opacity+=wisp;
  if(opacity<.004)discard;
  shade=mix(shade,vec3(1.,.995,.978),wisp/opacity);
  gl_FragColor=vec4(shade,opacity*.898);
}`
