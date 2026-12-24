import * as T from 'three'
import {gold,frame,white,red,alum,tau} from './apronKit.js'

// The runway and apron are holes in the terrain shader. Use single-depth
// paint, including text, to keep it stable at shallow approach angles.
const vertex=`
varying vec3 vP;
void main(){
 vP=position;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const pavement=`
varying vec3 vP;
float line(float x,float r,float aa){
 return 1.-smoothstep(r-aa,r+aa,abs(x));
}
float repeatAt(float x,float w){
 return mod(x+.5*w,w)-.5*w;
}
float designation(vec2 uv,float aa){
 bool south=uv.y>0.;
 uv*=south?1.:-1.;
 bool leftHand=uv.x<0.;
 vec2 q=vec2(uv.x+(leftHand?9.:-9.),uv.y-1415.);
 vec2 a=abs(q);
 if(!south&&leftHand){
   return max(line(q.x,1.8,aa)*line(q.y,15.,aa),
     line(q.x+2.2,2.9,aa)*line(q.y+12.6,2.4,aa));
 }
 float ends=line(a.y-13.,1.9,aa);
 float h=max(ends,line(q.y,1.75,aa))*line(q.x,6.5,aa);
 float v=line(a.x-5.,1.55,aa)*line(q.y,13.,aa);
 if(south&&leftHand&&q.x<0.)v=0.;
 if(south&&!leftHand&&q.x>0.&&q.y<0.)v=0.;
 return max(h,v);
}
void main(){
 vec2 p=vP.xz;
 vec2 q=p-vec2(1160.,6200.);
 vec2 a=abs(q);
 float dist=distance(vP,cameraPosition);
 float nearDetail=1.-smoothstep(380.,1250.,dist);
 float aa=clamp(length(fwidth(p))*.39,.012,.93);
 vec4 grit=texture2D(uNoise,p*.087);
 vec4 coarse=texture2D(uNoise,p*.0028);
 vec3 c;
 float yellow=0.,paint=0.;
 float join=min(abs(p.y-6140.),min(abs(p.y-5300.),abs(p.y-7000.)));
 if(p.x<=1219.){
   float age=noise(floor(vec2((q.x+3.)/6.,q.y/38.))*.018);
   c=vec3(.161,.178,.198)*(.85+.18*age+.18*coarse.g);
   c+=vec3(.026,.022,.018)*step(54.,a.x);
   c*=1.-.15*line(repeatAt(p.y,37.),.032,aa)*nearDetail;
   paint=line(a.x-53.,.58,aa);
   if(q.x>0.&&join<28.)paint=0.;
   paint=max(paint,line(q.x,.96,aa)*line(repeatAt(q.y,54.),13.,aa)*step(a.y,1360.));
   float bars=line(repeatAt(a.x-5.,7.5),2.24,aa)*step(a.x,45.);
   paint=max(paint,bars*line(a.y-1520.,43.,aa));
   paint=max(paint,line(a.y-1584.,2.1,aa)*line(q.x,53.,aa));
   if(a.y>1390.&&a.y<1440.&&a.x<22.)paint=max(paint,designation(q,aa));
   float parallel=line(a.x-24.,5.1,aa)*line(a.y-1164.,30.,aa);
   float touch=line(repeatAt(a.y-1344.,90.),16.,aa)*step(943.,a.y)*step(a.y,1362.);
   float count=step(1020.,a.y)+step(1210.,a.y);
   float dash=line(repeatAt(a.x-20.,6.),1.9,aa)*step(17.,a.x)*step(a.x,23.+6.*count);
   paint=max(paint,max(parallel,dash*touch));
   yellow=line(join,.35,aa)*step(28.,q.x);
   yellow=max(yellow,line(length(vec2(q.x-28.,join-28.))-28.,.34,aa)*step(q.x,28.)*step(join,28.));
   vec2 skidUV=vec2(p.x*.14,p.y*.0017);
   float run=mix(.27,.82,smoothstep(810.,1230.,a.y))*(1.-smoothstep(1330.,1540.,a.y));
   float rubber=(1.-smoothstep(1.1,7.1,abs(a.x-4.7)))*run;
   float tire=.28+.39*noise(skidUV)+.28*noise(skidUV*3.7);
   c=mix(c,vec3(.91,.907,.867),paint*.94);
   c*=1.-rubber*tire;
 }else{
   float dx=p.x-1245.;
   float d1=abs(repeatAt(p.y-5815.,80.));
   float d2=abs(repeatAt(p.y-6335.,90.));
   float gate=p.y<6200.?d1:d2;
   bool ramp=(p.y>5775.&&p.y<6095.)||(p.y>6290.&&p.y<6650.);
   vec2 slab=vec2(repeatAt(p.x,7.4),repeatAt(p.y,7.4));
   float tile=noise(floor((p+3.7)/7.4)*.091);
   c=vec3(.405,.423,.434)*(.78+.25*tile+.17*coarse.r);
   c*=1.-.28*line(min(abs(slab.x),abs(slab.y)),.064,aa)*nearDetail;
   float route=max(line(dx,17.,aa),line(join,22.,aa)*step(dx,0.));
   c*=1.-.38*route;
   c*=1.-.069*line(abs(dx)-4.5,2.,aa);
   yellow=max(line(dx,.39,aa)*step(5220.,p.y)*step(p.y,7060.),
              line(join,.37,aa)*step(dx,-15.));
   yellow=max(yellow,line(length(vec2(dx+15.,join-15.))-15.,.36,aa)
                   *step(-15.,dx)*step(dx,.5)*step(join,15.));
   paint=line(abs(dx)-15.,.23,aa)*step(18.,join);
   if(ramp){
     float stand=line(gate,.28,aa)*step(1.,dx)*step(dx,70.);
     stand=max(stand,line(dx-69.,.38,aa)*step(gate,4.));
     yellow=max(yellow,stand);
     float boundary=max(line(gate-30.,.27,aa)*step(19.,dx)*step(dx,76.),
        line(dx-19.,.25,aa)*step(gate,30.));
     c=mix(c,vec3(.93,.18,.092),boundary*.95);
     paint=max(paint,line(gate-27.,.17,aa)*step(50.,dx)*step(dx,76.));
     float hatch=line(repeatAt(gate+p.x,3.8),.26,aa)*step(gate,30.)*step(27.,gate)*step(50.,dx)*step(dx,76.);
     paint=max(paint,hatch);
   }
   float road=line(p.x-1325.,5.3,aa);
   c*=1.-.4*road;
   paint=max(paint,max(line(abs(p.x-1325.)-4.8,.23,aa),line(p.x-1325.,.15,aa)*step(.49,fract(p.y*.108))));
   c=mix(c,vec3(.88,.89,.84),paint*(.39+.56*nearDetail));
 }
 c=mix(c,vec3(1.,.68,.055),yellow*.94);
 c*=.917+.117*grit.g+.066*(grit.a-.19)+.066*(coarse.b-.5);
 c*=.665+.56*uWarm*uSun.y;
 c*=1.-.51*airportShade(vP)-planeShadow(vP);
 gl_FragColor=vec4(air(c,vP),1.);
}
`

export function surface(group,light){
  const triangles=[]
  function rect(x1,z1,x2,z2){
    const a=[x1,24.032,z1],b=[x1,24.032,z2],c=[x2,24.032,z2],d=[x2,24.032,z1]
    triangles.push(...a,...b,...c,...a,...c,...d)
  }
  rect(1101,4570,1219,7830);rect(1224,5210,1418,7070)
  for(const z of [5300,6140,7000])rect(1219,z-33.5,1224,z+33.5)
  const shape=new T.BufferGeometry()
  shape.setAttribute('position',new T.Float32BufferAttribute(triangles,3))
  group.add(new T.Mesh(shape,light.material(vertex,pavement)))
}

const flareVertex=`
attribute vec3 tint;
attribute float size;
varying vec3 vTint;
void main(){
 vec4 eye=viewMatrix*vec4(position,1.);
 gl_Position=projectionMatrix*eye;
 gl_PointSize=clamp(3.7+size*1330./max(1.,-eye.z),3.,54.);
 vTint=tint*(1.-smoothstep(1600.,4300.,-eye.z));
}
`
const flareFragment=`
varying vec3 vTint;
void main(){
 vec2 p=gl_PointCoord*2.-1.;
 float r=dot(p,p);
 float glow=1.12*exp(-32.*r)+.39*exp(-5.1*r)+.073*(1.-smoothstep(.25,1.,r));
 gl_FragColor=vec4(vTint*glow*(1.27-.69*uWarm.g),1.);
}
`
export function fieldLights(group,light,kit,ground){
  const p=[],rgb=[],sizes=[],b=kit.box
  const warm=[1,.92,.71],green=[.13,1,.58],blue=[.06,.38,1.3]
  function lamp(x,y,z,c,size=.72){
    p.push(x,y,z);rgb.push(...c);sizes.push(size)
  }
  for(const s of [-1,1]){
    for(let i=0;i<=108;i++){
      const z=4580+i*30,x=1160+s*57
      if(s>0&&[5300,6140,7000].some(k=>Math.abs(k-z)<31))continue
      b(x,24.31,z,.37,.52,.37,gold)
      b(x,24.61,z,.49,.18,.49,white)
      lamp(x,24.76,z,i<18||i>90?gold:warm)
    }
    for(let i=-10;i<=10;i++)lamp(1160+5*i,24.17,6200+s*1588,green,.91)
    for(let i=0;i<6;i++){
      const z=6200+s*(1645+30*i),y=ground(1160,z)
      for(let j=-2;j<=2;j++)lamp(1160+j*2,y+.6,z,warm,.92)
      b(1160,y+.3,z,9,.39,.43,red)
    }
    for(let i=0;i<60;i++)lamp(1245+s*16.8,24.29,5240+i*30,blue,.73)
    // Two lighted precision approach bars on the grass, outside the strip.
    for(let j=0;j<4;j++){
      const x=1160-s*(72+j*7),z=6200+s*1260
      b(x,24.52,z,2.5,.84,1.5,alum)
      lamp(x,24.81,z+s*.86,j<2?warm:red,1.38)
    }
  }
  for(let z=4620;z<7800;z+=30)lamp(1160,24.108,z,z<4830||z>7570?red:warm,.38)
  for(const z of [5374,5540,5764,5855,6015,6105,6290,6380,6560,6650,6830,6960]){
    b(1318,34.4,z,.42,21,.42,frame)
    b(1318,45,z,1.1,1.48,5,frame)
    for(const s of [-1,0,1]){
      b(1317.42,45,z+1.52*s,.35,1.25,1.29,white)
      lamp(1317.14,45,z+1.52*s,[.94,1,1.3],2.16)
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setAttribute('tint',new T.Float32BufferAttribute(rgb,3))
  g.setAttribute('size',new T.Float32BufferAttribute(sizes,1))
  const material=light.material(flareVertex,flareFragment,{},{
    depthWrite:false,transparent:true,blending:T.AdditiveBlending
  })
  const points=new T.Points(g,material)
  points.renderOrder=6
  group.add(points)
}
