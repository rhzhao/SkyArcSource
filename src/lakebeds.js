// Local u follows a glacial trough. The enclosing ellipse is sealed on dry
// land, so neither the renderer nor the solver needs to trace a shoreline.
function basin(x,z,y,angle,a,b,cold){
  return {x,z,y,a,b,cold,c:Math.cos(angle),s:Math.sin(angle)}
}
export const basins=[
  basin(-6800,4340,738,.27,2870,1690,false),
  basin(8920,-7930,1264,Math.PI/2+.55,2660,1440,true)
]
function radius(l,x,z){
  const u=(x*l.c-z*l.s)/l.a,v=(x*l.s+z*l.c)/l.b
  return u*u+v*v
}
export function waterLevel(x,z){
  const l=basins[x<0?0:1],dx=x-l.x,dz=z-l.z
  return Math.abs(dx)<l.a&&Math.abs(dz)<l.a&&radius(l,dx,dz)<1?l.y:0
}
export const waterLevelGLSL=`
float waterLevel(vec2 xz){
  vec2 q;
  ${basins.map(l=>`
  q=mat2(${l.c},${l.s},${-l.s},${l.c})*(xz-vec2(${l.x}.,${l.z}.))/vec2(${l.a}.,${l.b}.);
  if(dot(q,q)<1.)return ${l.y}.;`).join('')}
  return 0.;
}`

const ramp=x=>(x<=0?0:x>=1?1:x*x*(3-2*x))
const oval=(u,v,a,b)=>(Math.sqrt((u/a)**2+(v/b)**2)-1)*Math.min(a,b)
function carve(l,x,z,raw){
  const dx=x-l.x,dz=z-l.z,r=Math.sqrt(radius(l,dx,dz))
  if(r>1.35)return raw
  const u=dx*l.c-dz*l.s,v=dx*l.s+dz*l.c
  const cliff=raw-l.y
  // Displaced coves and narrow peninsulas. Keep some of the source rock
  // relief, particularly in the steeper, narrower glacial cirque.
  const w=53*Math.sin(.006*z+.003*x)+29*Math.sin(.017*x-.008*z)+11*Math.sin(.047*z)
  const p=u+69*Math.sin(v*.005)+w*.38
  const q=v+124*Math.sin(u*.0031)+w+46*Math.cos(.011*v)
  let d=l.cold?
    Math.min(oval(p+490,q+60,1485,541),oval(p-990,q-55,947,682),oval(p-430,q+455,824,291)):
    Math.min(oval(p+1100,q+130,1190,873),oval(p-450,q-152,1770,733),oval(p-886,q+493,1076,527),oval(p+68,q-666,829,401))
  d+=Math.max(-60,Math.min(90,cliff*.34-56))+13*Math.sin(.031*x+.025*z)
  d=Math.max(d,(r-.88)*l.b)
  // Different bottom profiles produce shallow, pale shelves and deeper pools.
  const slope=(l.cold?.29:.165)+.063*Math.sin(.0038*x-.0023*z)+.034*Math.cos(.009*z)
  let h=d<0?d*slope/(1-d*.00115):d*(slope+.04)
  if(d>0)h+=(Math.max(cliff,49+w*.22)-h)*ramp((d-16)/(l.cold?416:555))
  if(!l.cold){
    const island=oval(x+7430,z-4070,212,155)
    h=Math.max(h,Math.min(18,-.26*(island+w*.15)),
      Math.min(74,-.41*(oval(u-475,v+262,320,167)+.42*w)),
      -.27*(oval(u-1135,v-233,107,192)+.23*w),
      -.22*(oval(u+1325,v-415,173,103)+.18*w),
      -.33*(oval(u+928,v+563,84,78)+.19*w))
  }else{
    h=Math.max(h,-.72*(oval(u-710,v-337,195,92)+w*.35),
      -.49*(oval(u+462,v+390,258,138)+w*.22))
  }
  return l.y+h+(cliff-h)*ramp((r-1.06)/.29)
}

// Bake only once into a private copy, at the native 1/16 m precision. This
// feeds collision, the terrain texture/normal packer and map from one grid.
export function carveLakes(grid){
  for(const l of basins){
    const n=Math.ceil(l.a*1.35/32)
    const i0=Math.round(l.x/32)+512,j0=Math.round(l.z/32)+512
    for(let j=j0-n;j<=j0+n;j++)for(let i=i0-n;i<=i0+n;i++){
      const k=j*1025+i
      const y=carve(l,(i-512)*32,(j-512)*32,grid[k]/16-256)
      grid[k]=Math.round((y+256)*16)
    }
  }
}
