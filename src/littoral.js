import {tidalCove} from './tidalCove.js'
// One sparse coastal height atlas. A page only exists where the 32 m
// terrain intersects the intertidal strip. Samples on a page are 4 m apart.
// Both ends of a shared edge are sampled by global coordinate, including
// the apron around 2 km terrain chunks. The interior keeps the old mesh.
const size=2048,columns=Math.floor(size/9)
const ease=t=>t<0?0:t>=1?1:t*t*(3-2*t)
export function littoral(node,coarse){
  const index=new Uint16Array(1024*1024),cells=[]
  for(let j=0;j<1024;j++)for(let i=0;i<1024;i++){
    const a=node(i,j),b=node(i+1,j),c=node(i,j+1),d=node(i+1,j+1)
    if(Math.min(a,b,c,d)>13||Math.max(a,b,c,d)<-13)continue
    cells.push(j*1024+i)
    index[j*1024+i]=cells.length
  }
  if(cells.length>=65536)throw Error('Shore page table exhausted')
  const rows=512+9*Math.ceil(cells.length/columns)
  const bytes=new Uint8Array(size*rows*2)
  const at=(page,u,v)=>2*((512+Math.floor(page/columns)*9+v)*size+(page%columns)*9+u)
  function correction(x,z){
    const h=coarse(x,z),blend=ease((13-Math.abs(h))/8)
    if(blend===0)return 0
    const east=coarse(x+12,z),west=coarse(x-12,z),south=coarse(x,z+12),north=coarse(x,z-12)
    // Round out sharp triangle diagonals. Add tide pools, oblique ridges
    // and scallops in metres of horizontal retreat rather than altitude.
    const slope=Math.hypot(east-west,south-north)/24
    const a=.027*x+.019*z,b=.011*x-.047*z
    const bars=5.4*Math.sin(a+.79*Math.cos(b*.67))+3.16*Math.cos(b+.8*Math.sin(a*1.7))
    const pools=1.93*Math.sin(.128*x-.081*z+.58*Math.sin(.14*z))+
      1.28*Math.cos(.094*x+.156*z)+.69*Math.sin(.271*x-.23*z)*Math.cos(.07*z)
    const round=.43*((east+west+south+north)*.25-h)
    const shift=(bars+pools)*Math.min(.43,slope*.81)
    const bed=h+Math.max(-3.5,Math.min(3.5,round+shift))
    return Math.round(512*blend*(tidalCove(x,z,bed)-h))
  }
  for(const [n,cell] of cells.entries()){
    const x=(cell%1024-512)*32,z=(Math.floor(cell/1024)-512)*32
    bytes[cell*2]=(n+1)>>8;bytes[cell*2+1]=(n+1)&255
    for(let v=0;v<=8;v++)for(let u=0;u<=8;u++){
      const k=at(n,u,v),h=32768+correction(x+4*u,z+4*v)
      bytes[k]=h>>8;bytes[k+1]=h&255
    }
  }
  const displacement=k=>(bytes[k]*256+bytes[k+1]-32768)/512
  function delta(page,u,v){
    const i=Math.floor(u),j=Math.floor(v),k=at(page,i,j)
    const a=u-i,b=v-j
    if(a+b<1)return displacement(k)*(1-a-b)+a*displacement(k+2)+b*displacement(k+size*2)
    return displacement(k+size*2+2)*(a+b-1)+(1-b)*displacement(k+2)+(1-a)*displacement(k+size*2)
  }
  function ground(x,z){
    const h=coarse(x,z)
    if(x< -16384||x>=16384||z< -16384||z>=16384)return h
    const i=Math.floor(x/32),j=Math.floor(z/32),id=index[(j+512)*1024+i+512]
    return id?h+delta(id-1,(x-i*32)/4,(z-j*32)/4):h
  }
  return {index,bytes,size,rows,ground,delta,pages:cells.length}
}

// RG8, two bytes per entry. The correction is sampled on the exact
// diagonal used for both the land mesh and the CPU floor query.
export const subcellGLSL=`
uniform highp sampler2D uCoast;
float coastWord(ivec2 v){
  return dot(floor(texelFetch(uCoast,v,0).rg*255.+.5),vec2(256.,1.));
}
float littoralDepth(vec2 q,ivec2 i,float h){
  if(min(i.x,i.y)<0||max(i.x,i.y)>=1024)return h;
  int k=i.y*1024+i.x;
  int page=int(coastWord(ivec2(k%2048,k/2048)))-1;
  if(page<0)return h;
  vec2 u=mod(q,32.)*.25,uv=fract(u);
  ivec2 o=ivec2(page%${columns},page/${columns})*9+ivec2(0,512)+ivec2(floor(u));
  bool low=uv.x+uv.y<1.;
  vec2 w=low?uv:1.-uv.yx;
  float a=coastWord(low?o:o+ivec2(1));
  return h+((a-32768.)+dot(w,vec2(coastWord(o+ivec2(1,0)),coastWord(o+ivec2(0,1)))-a))/512.;
}
`

