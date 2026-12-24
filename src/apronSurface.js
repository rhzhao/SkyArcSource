import * as T from 'three'
import {pavement} from './apronPavement.js'
import {touchdownMap} from './apronRubber.js'
import {gold,frame,white,red,alum,steel,ink,tau} from './apronKit.js'

// The runway and apron are holes in the terrain shader. Use single-depth
// paint, including text, to keep it stable at shallow approach angles.
const vertex=`
varying vec3 vP;
void main(){
 vP=position;gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
export function surface(group,light){
  const triangles=[]
  function rect(x1,z1,x2,z2){
    const a=[x1,24.032,z1],b=[x1,24.032,z2],c=[x2,24.032,z2],d=[x2,24.032,z1]
    triangles.push(...a,...b,...c,...a,...c,...d)
  }
  rect(951,5790,1053,6550);rect(1053,6124,1101,6156)
  rect(1101,4570,1219,7830);rect(1224,5210,1418,7070)
  for(const z of [5300,6140,7000])rect(1219,z-33.5,1224,z+33.5)
  const shape=new T.BufferGeometry()
  shape.setAttribute('position',new T.Float32BufferAttribute(triangles,3))
  group.add(new T.Mesh(shape,light.material(vertex,pavement,{uTreads:{value:touchdownMap()}})))
}

// Signal x is the approach direction along Z, y is the cutoff or phase,
// z selects the optical behaviour. A single point batch covers the field.
const flareVertex=`
attribute vec3 tint,signal;
attribute float size;
uniform float uTime;
varying vec3 vTint;
void main(){
 vec4 eye=viewMatrix*vec4(position,1.);
 vec3 look=cameraPosition-position;
 float along=signal.x*look.z;
 float forward=smoothstep(-.17,.35,along/max(1.,length(look.xz)));
 vec3 light=tint;
 vec3 stopColor=vec3(1.42,.058,.022);
 float kind=signal.z;
 float power=1.;
 if(kind==1.){
   light=mix(stopColor,tint,forward);
 }else if(kind==2.){
   float slope=look.y/max(1.,along);
   light=mix(stopColor,tint,smoothstep(signal.y-.00096,signal.y+.00096,slope));
   power=1.88*forward;
 }else if(kind==3.){
   float flash=fract(uTime*1.12+signal.y);
   power=forward*(.37+2.9*exp(-61.*flash));
 }else if(kind==4.){
   power=.26+1.16*pow(max(0.,sin(uTime*4.1+signal.y)),9.);
 }else if(kind==5.){
   light=mix(tint,stopColor,1.-forward);
 }else if(kind==6.){
   power=.08+forward;
 }
 gl_Position=projectionMatrix*eye;
 gl_PointSize=clamp(3.8+size*1450./max(1.,-eye.z),3.,60.);
 vTint=light*(1.-smoothstep(1800.,4500.,-eye.z))*power;
}
`
const flareFragment=`
varying vec3 vTint;
void main(){
 vec2 p=gl_PointCoord*2.-1.;
 float r=dot(p,p);
 float glow=1.28*exp(-26.*r)+.34*exp(-5.8*r)+.066*(1.-smoothstep(.25,1.,r));
 glow+=.145*exp(-121.*p.y*p.y)*(1.-smoothstep(.09,.94,abs(p.x)));
 gl_FragColor=vec4(vTint*glow*(1.32-.76*uWarm.g),1.);
}
`
export function fieldLights(group,light,kit,ground){
  const p=[],rgb=[],sizes=[],signals=[],b=kit.box
  const warm=[1,.92,.71],green=[.13,1,.58],blue=[.06,.38,1.3]
  function lamp(x,y,z,c,size=.72,kind=0,direction=0,value=0){
    p.push(x,y,z);rgb.push(...c);sizes.push(size);signals.push(direction,value,kind)
  }
  const exits=[5300,6140,7000]
  for(const s of [-1,1]){
    for(let i=0;i<=108;i++){
      const z=4580+i*30,x=1160+s*57
      if(s<0&&Math.abs(z-6140)<16)continue
      if(s>0&&exits.some(k=>Math.abs(k-z)<31))continue
      kit.modules.place('runwayOptic',x,24,z,172)
      b(x,24.31,z,.139,.52,.139,gold)
      b(x,24.1,z,.66,.14,.66,frame)
      b(x,24.61,z,.182,.139,.182,white)
      lamp(x,24.76,z,i<18||i>90?gold:warm)
    }
    // Flush, two-colour threshold fixtures and touchdown zone lights.
    for(let i=-10;i<=10;i++)lamp(1160+5*i,24.17,6200+s*1588,green,.91,1,s)
    for(let j=0;j<12;j++)for(const side of [-1,1])for(let k=0;k<3;k++){
      lamp(1160+side*(12+k*1.45),24.11,6200+s*(1511-60*j),warm,.42,6,s)
    }
    // Stepped approach arrays follow the slope off each end of the island.
    for(let i=0;i<8;i++){
      const z=6200+s*(1645+30*i),y=Math.max(24.83,ground(1160,z)+.89)
      const width=i===4?21:4.7
      const row=Math.floor(width/2)
      for(let j=-row;j<=row;j++){
        const x=1160+j*2
        b(x,y,z,.63,.51,.46,white)
        lamp(x,y+.31,z,warm,.95,6,s)
      }
      b(1160,y-.38,z,2*width,.28,.32,red)
      if(i>1)lamp(1160,y+.51,z,[1,.99,.89],2.26,3,s,i*.092)
      for(let j=-width+1.9;j<width;j+=5.6){
        const x=1160+j,floor=ground(x,z),h=y-floor-.44
        if(h>.01)b(x,floor+h*.5,z,.19,h,.19,steel)
        if(h>2.41){
          for(const dir of [-1,1])kit.beam([x,floor,z+dir*2.51],[x,y-.52,z],.13,.14,red)
        }
      }
    }
    for(let i=0;i<60;i++){
      const x=1245+s*16.8,z=5240+i*30
      if(s<0&&exits.some(k=>Math.abs(k-z)<24))continue
      lamp(x,24.48,z,blue,.73)
      b(x,24.19,z,.27,.29,.27,gold)
      b(x,24.35,z,.21,.15,.21,blue)
    }
    // Each directional optic has its own transition angle. The two bars
    // read two red and two white near the nominal 3 degree glide path.
    for(let j=0;j<4;j++){
      const x=1160-s*(72+j*7),z=6200+s*1260,h=ground(x,z)
      b(x,h+.81,z,2.5,.92,1.47,alum)
      for(const dx of [-.87,.87])b(x+dx,h+.26,z,.18,.5,.25,steel)
      b(x,h+.84,z+s*.77,2.34,.67,.096,ink)
      b(x,h+1.27,z+s*.44,2.67,.096,1.47,white)
      for(const dx of [-.7,0,.7])b(x+dx,h+.84,z+s*.85,.5,.38,.1,white)
      lamp(x,h+.84,z+s*.96,warm,1.85,2,s,Math.tan((2.49+j*.34)*Math.PI/180))
    }
  }
  for(let z=4620;z<7800;z+=30){
    const ahead=Math.abs(z-6200)
    const warn=ahead>1330||ahead>760&&z%60===0
    lamp(1160,24.109,z,warm,.44,warn?5:0,Math.sign(z-6200))
  }
  for(let z=5800;z<6540;z+=20){
    lamp(1039,24.125,z,green,.44)
    for(const x of [1028,1050])if(Math.abs(z-6140)>14)lamp(x,24.31,z,blue,.45)
  }
  for(let x=1051;x<1131;x+=10)lamp(x,24.13,6140,green,.48)
  for(let z=5240;z<=7040;z+=15)lamp(1245,24.124,z,green,.51)
  for(const z of exits){
    for(let x=1192;x<1230;x+=7.5)lamp(x,24.13,z,green,.54)
    for(const side of [-1,1]){
      for(let j=1;j<6;j++){
        const a=j*tau/24
        lamp(1230+15*Math.sin(a),24.13,z+side*15*(1-Math.cos(a)),green,.52)
      }
      for(let j=0;j<3;j++)lamp(1223.21,24.132,z+side*(12+j*1.8),gold,.65,4,0,j*1.4)
    }
  }
  for(const z of [5374,5540,5764,5855,6015,6105,6290,6380,6560,6650,6830,6960]){
    kit.modules.place('lampAccess',1318,24,z,310)
    b(1318,34.4,z,.42,21,.42,frame)
    b(1318,45,z,1.1,1.48,5,frame)
    for(const s of [-1,0,1]){
      b(1317.42,45,z+1.52*s,.35,1.25,1.29,white)
      lamp(1317.14,45,z+1.52*s,[.94,1,1.3],2.16)
    }
  }
  for(let i=0;i<6;i++)lamp(1297+17.69*Math.sin(i*tau/6),104.05,6204+17.69*Math.cos(i*tau/6),red,1.68,4)
  lamp(1297,124.7,6204,red,2.34,4,0,.75)
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setAttribute('tint',new T.Float32BufferAttribute(rgb,3))
  g.setAttribute('size',new T.Float32BufferAttribute(sizes,1))
  g.setAttribute('signal',new T.Float32BufferAttribute(signals,3))
  const material=light.material(flareVertex,flareFragment,{},{
    depthWrite:false,transparent:true,blending:T.AdditiveBlending
  })
  const points=new T.Points(g,material)
  points.renderOrder=6
  group.add(points)
}
