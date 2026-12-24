// Second growth on the mountain slopes. Candidates share the ground mesh's
// two faces per 32 m cell. A small occupancy mask stops new stems from
// filling the same 8 m square as an established tree.
const clamp=x=>x<=0?0:x>=1?1:x
const ramp=x=>{const t=clamp(x);return t*t*(3-2*t)}
function lookout(x,z){
  // Keep a gap in front of the two low, in-forest viewpoints.
  return (x-3785)**2+(z-3003)**2<17**2||(x-4366)**2+(z-3796)**2<14**2
}
export function slopeForest(ground,waterLevel,tiles,place,reserved){
  const used=new Uint16Array(1024**2)
  for(const {list,length} of tiles.values()){
    for(let i=0;i<length;i+=8){
      const u=Math.floor(list[i]/8)+2048,v=Math.floor(list[i+2]/8)+2048
      used[(u>>2)+(v>>2)*1024]|=1<<((u&3)+4*(v&3))
    }
  }
  let seed
  function r(){
    seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5
    return (seed>>>0)/4294967296
  }
  // Stream the height rows so adjacent faces share samples. A separate
  // seed for each cell keeps the forest stable if a new road is added.
  let south=new Float32Array(1025),north=new Float32Array(1025)
  const row=(a,j)=>{
    for(let i=31;i<=993;i++)a[i]=ground((i-512)*32,(j-512)*32)
  }
  row(south,31)
  for(let j=31;j<993;j++){
    row(north,j+1)
    for(let i=31;i<993;i++){
      const a=south[i],b=south[i+1],c=north[i],d=north[i+1]
      const u=(i-512)*32,v=(j-512)*32,x=u+16,z=v+16
      const height=(b+c)*.5
      const lake=waterLevel(x,z),glacier=lake>1000
      if(height<(glacier?1267:116)||height>(glacier?1390:1190))continue
      const dx=(b+d-a-c)/64,dz=(c+d-a-b)/64
      const slope=dx*dx+dz*dz
      if(slope>1.35)continue
      const steep=(b-a)**2+(c-a)**2>32**2
      const cliff=(d-c)**2+(d-b)**2>32**2
      if(steep&&cliff)continue
      const id=j*1024+i,occupied=used[id]
      if(occupied===65535)continue
      seed=(Math.imul(i,0x9e3779b1)^Math.imul(j,0x5bd1e995)^0x187ca45b)||137
      // Shelter from a hollow, exposure on a shoulder, and the side of
      // the mountain facing the prevailing wind all move the tree line.
      const hollow=clamp(.5+(ground(x+96,z)+ground(x-96,z)+
        ground(x,z+96)+ground(x,z-96)-4*height)*.0039)
      const aspect=clamp(.5+.36*dx+.58*dz)
      const grove=.5+.23*Math.sin(.009*x-.013*z+1.7*Math.sin(.005*z))+
        .17*Math.cos(.026*z+.009*x)+.10*Math.sin(.049*x+.027*z)
      const moisture=clamp(.40*hollow+.37*grove+.23*aspect)
      const line=glacier?1308+85*moisture:909+267*moisture
      const warmth=ramp((line-height)/(glacier?70:190))
      const rise=glacier?1:ramp((height-116)/190)
      const chance=(.075+.37*ramp((moisture-.22)*1.86))*
        (1-.92*ramp((slope-.27)/.8))*warmth*rise
      if(chance<.01)continue
      const family=r(),hue=.23*r()+.39*grove+.23*hollow
      const frost=glacier?1:clamp((height-370)/410)
      const canopy=8+9*warmth+6*moisture-3*clamp(slope)
      for(let slot=0;slot<16;slot++){
        if(r()>chance||occupied&(1<<slot))continue
        const fx=(slot%4+.13+.74*r())*.25,fz=((slot>>2)+.13+.74*r())*.25
        const upper=fx+fz>1
        if(upper?cliff:steep)continue
        const px=u+fx*32,pz=v+fz*32
        if(reserved(px,pz)||lookout(px,pz))continue
        const py=upper?d+(c-d)*(1-fx)+(b-d)*(1-fz):a+(b-a)*fx+(c-a)*fz
        if(py<waterLevel(px,pz)+7||py>line+17)continue
        const pick=r()<.69?family:r()
        // Mixed deciduous foothills, sheltered cedar and spruce, then
        // thinner pine and golden larch near the upper edge of a stand.
        const kind=pick<.26*(1-frost)?(moisture>.51?6:3):
          pick<.22+.19*moisture?4:pick<.43+.26*moisture?0:
          pick<.87-.12*frost?1:5
        const age=r(),h=canopy*(.44+.76*Math.sqrt(age))*(glacier?.63:1)
        const tone=clamp(.72*hue+.17*r()+.17*(1-age)-.13*frost)
        place(px,py,pz,h,kind,tone,.82+.31*r(),false,.01+6.27*r())
      }
    }
    const swap=south;south=north;north=swap
  }
}
