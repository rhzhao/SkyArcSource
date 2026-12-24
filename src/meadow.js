import * as T from 'three'
import {radii} from './forestModels.js'
import {waterLevel} from './ground.js'
import {meadowModel,meadowSpecies,grassCount} from './meadowModels.js'

// A single byte per terrain square. It is valid (empty) before scenery
// loads, including terrain-only test renders and the water reflection.
export function forestCover(){
  const map=new T.DataTexture(new Uint8Array(1024*1024),1024,1024,T.RedFormat)
  map.minFilter=T.LinearMipmapLinearFilter;map.magFilter=T.LinearFilter
  map.generateMipmaps=map.needsUpdate=true
  return map
}
export function paintForestCover(map,tiles){
  const field=map.image.data
  field.fill(0)
  function add(i,amount){field[i]=Math.min(255,field[i]+Math.round(amount))}
  for(const {list} of tiles)for(let j=0;j<list.length;j+=8){
    if(list[j+7]<0)continue
    const u=list[j]/32+511.5,v=list[j+2]/32+511.5
    const i=Math.floor(u),k=Math.floor(v),offset=i+k*1024
    const x=u-i,z=v-k
    const radius=list[j+3]*list[j+5]*radii[list[j+4]]
    const area=Math.PI*radius*radius*(255/1024)
    add(offset,area*(1-x)*(1-z));add(offset+1,area*x*(1-z))
    add(offset+1024,area*(1-x)*z);add(offset+1025,area*x*z)
  }
  map.needsUpdate=true
}

// Both the terrain tint and the individual stems follow these long swathes
// and smaller pockets of flowers. The shoreline fades to bare beach first.
export const meadowFloor=`
uniform sampler2D uForestCover;
vec3 meadowColour(vec3 base,vec3 p,float meadow,float stand,float dist){
  // Use the real crowns for the dark woodland floor. At cruise altitude
  // this outlives the last tree cards and keeps individual glades visible.
  float canopy=texture2D(uForestCover,p.xz/32768.+.5).r;
  float cover=smoothstep(.02,.66,canopy)*smoothstep(4.,21.,p.y-waterLevel(p.xz));
  float reach=smoothstep(1800.,5400.,dist);
  vec3 timber=mix(vec3(.059,.146,.105),vec3(.159,.235,.113),stand);
  base=mix(base,base*.61+timber*.12,cover);
  base=mix(base,timber,cover*reach*.69);
  if(dist>2800.||p.y<17.||p.y>944.||meadow<.025)return base;
  vec2 q=p.xz;
  vec2 airport=abs(q-vec2(1160.,6200.));
  vec2 port=abs(q-vec2(-1380.,3765.));
  vec2 coastRoad=abs(q-vec2(1060.,-2980.));
  float mask=smoothstep(17.,31.,p.y)*(1.-smoothstep(690.,944.,p.y))
    *smoothstep(10.,19.,p.y-waterLevel(q))*(1.-smoothstep(1470.,2800.,dist));
  mask*=smoothstep(0.,66.,max(airport.x-480.,airport.y-2060.))
       *smoothstep(0.,35.,max(port.x-395.,port.y-253.))
       *smoothstep(0.,19.,max(coastRoad.x-580.,coastRoad.y-1620.))
       *smoothstep(.86,.95,length((q-vec2(2530.,-3000.))/vec2(1600.,2420.)))
       *smoothstep(217.,245.,length(q-vec2(-7430.,4070.)));
  if(mask<.005)return base;
  vec4 clump=texture2D(uNoise,q*.0137);
  float hay=.51+.26*sin(.012*q.x-.018*q.y+1.17*sin(q.x*.009))
               +.23*sin(.041*q.x+.013*q.y)+.12*(clump.g-.5);
  float fold=sin(.078*q.x+.055*q.y+1.7*sin(.084*q.y));
  float tuft=.55+.29*fold+.24*cos(.177*q.y-.122*q.x);
  float straw=smoothstep(.45,.79,hay+.18*(tuft-.5));
  vec3 tint=mix(vec3(.178,.319,.104),vec3(.572,.476,.212),straw);
  tint*=.84+.16*tuft+.24*(clump.g-.39);
  float footprint=1.-smoothstep(.11,1.36,fwidth(q.x)+fwidth(q.y));
  float tracks=.5+.5*sin(.54*q.x-.26*q.y+.62*sin(.078*q.x)+fold*.28);
  tint*=1.+.13*(tracks-.5)*straw*footprint;
  vec4 seed=texture2D(uNoise,q*vec2(.042,.091)+.007*clump.rg);
  float bloomPatch=.55+.29*sin(.163*q.x+.182*q.y+fold)+.25*cos(.35*q.y-.107*q.x);
  float bloom=smoothstep(.65,.9,bloomPatch)*smoothstep(.59,.83,seed.b+.16*(seed.g-.5));
  vec3 petals=hay>.65?vec3(1.,.68,.184):hay>.33?vec3(.99,.92,.724):vec3(.622,.478,.933);
  float secondBloom=sin(q.x*.053-q.y*.037+fold);
  vec3 second=hay>.65?vec3(.925,.209,.074):hay>.33?vec3(.96,.696,.721):vec3(.511,.34,.879);
  petals=mix(petals,second,smoothstep(-.25,.35,secondBloom));
  tint=mix(tint,petals,bloom*.57*footprint);
  tint*=.94+.27*(seed.r-.31)*footprint;
  return mix(base,tint,.68*mask*meadow*(1.-.73*stand)*(1.-.67*cover));
}
`

const vertex=`
attribute vec4 site,growth,surface;
attribute vec3 pigment;
uniform float uTime,uLow;
uniform vec3 uSun,uWarm;
varying vec3 vP,vTint;
void main(){
  float distanceToEye=distance(cameraPosition,site.xyz);
  float range=mix(61.,30.,uLow)*(.61+.39*fract(growth.x*5.072));
  float fade=1.-smoothstep(range*.65,range,distanceToEye);
  float a=growth.x;
  mat2 turn=mat2(cos(a),sin(a),-sin(a),cos(a));
  vec2 root=turn*surface.xy;
  vec2 lean=turn*(position.xz-surface.xy);
  float tip=max(0.,position.y);
  float breeze=(.066+.103*sin(dot(site.xz,vec2(.247,.112))-uTime*2.3)
                   +.048*sin(dot(site.zx,vec2(.38,-.77))+uTime*3.7))*site.w;
  vP=site.xyz;
  vP.xz+=root+fade*(lean+tip*tip*vec2(breeze,.34*breeze));
  vP.y+=dot(root,growth.zw)+site.w*position.y*fade-.018;
  float dryness=growth.y;
  vec3 leaf=mix(vec3(.075,.213,.068),vec3(.501,.39,.154),dryness);
  leaf=mix(leaf,vec3(.576,.629,.186),.24*tip);
  if(surface.z>.5)leaf=mix(vec3(.454,.534,.201),vec3(.783,.627,.302),dryness);
  if(surface.z>1.5)leaf=pigment;
  float facing=.48+.38*abs(dot(vec2(sin(a),cos(a)),uSun.xz));
  vTint=surface.w*leaf*(vec3(.491,.58,.646)+uWarm*facing);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  if(fade<.003)gl_Position=vec4(2.,2.,2.,1.);
}`
const fragment=`
varying vec3 vP,vTint;
void main(){
  float shelter=shade(vP);
  vec3 c=vTint*(1.-.46*shelter);
  gl_FragColor=vec4(air(c,vP),1.);
}`

// Match one whole 32 m terrain cell. Two planar slopes are sufficient, and
// all four corner samples also bound the height for fast altitude rejection.
const pitch=32,tufts=1060,flowers=218
const scale=[.69,1.03,1.26,1,.83,1.13,.98,1.24,.91]
function batch(scene,model,capacity,mat,bounds){
  const g=new T.InstancedBufferGeometry()
  const data=new T.InstancedInterleavedBuffer(new Float32Array(8*capacity),8)
  data.setUsage(T.DynamicDrawUsage)
  g.index=model.index;g.attributes={...model.attributes}
  g.setAttribute('site',new T.InterleavedBufferAttribute(data,4,0))
  g.setAttribute('growth',new T.InterleavedBufferAttribute(data,4,4))
  g.boundingSphere=bounds;g.instanceCount=0
  const mesh=new T.Mesh(g,mat)
  mesh.matrixAutoUpdate=false;mesh.visible=false
  scene.add(mesh)
  return {data,mesh,total:0,bounds}
}
// The city survey may supply a local occupancy test shared by trees,
// grass and flowers. Most of the map falls outside its bounding box.
export function canPlant(avoid,x,z,radius){
  const b=avoid.bounds
  if(b&&(x+radius<b[0]||z+radius<b[1]||x-radius>b[2]||z-radius>b[3]))return true
  return !avoid(x,z,radius)
}
function reserved(x,z,avoid){
  return Math.abs(x-1160)<482&&Math.abs(z-6200)<2062||
    Math.abs(x+1380)<397&&Math.abs(z-3765)<255||

    (x-8241)**2+(z+9881)**2<132**2||(x-8829)**2+(z+7332)**2<147**2||
    (avoid?!canPlant(avoid,x,z,.7):Math.abs(x-1060)<582&&Math.abs(z+2980)<1622||
      ((x-2530)/1600)**2+((z+3000)/2420)**2<.863**2)||
    (x+7430)**2+(z-4070)**2<219**2
}
const clamp=x=>Math.max(0,Math.min(1,x))
export class Meadow{
  cells=[];pools=[]
  constructor(scene,light,ground,random,avoid){
    this.avoid=avoid
    this.ground=ground;this.random=random
    const mat=light.material(vertex,fragment,{})
    for(let i=0;i<25;i++){
      this.cells.push({bounds:new T.Sphere(),sites:new Float32Array((tufts+flowers)*8),
        kinds:new Uint8Array(tufts+flowers),total:0})
    }
    // A single draw for each species across all visible cells. Each output
    // buffer even fits the extreme case of a single-species meadow.
    for(let k=0;k<meadowSpecies.length;k++){
      const capacity=(k<grassCount?tufts:flowers)*this.cells.length
      this.pools.push(batch(scene,meadowModel(k,random),capacity,mat,new T.Sphere()))
    }
  }
  populate(cell,i,j){
    const {ground}=this
    const x0=i*pitch,z0=j*pitch
    const a=ground(x0,z0),b=ground(x0+pitch,z0)
    const c=ground(x0,z0+pitch),d=ground(x0+pitch,z0+pitch)
    const lo=Math.min(a,b,c,d),hi=Math.max(a,b,c,d)
    const {bounds}=cell
    cell.min=lo;cell.max=hi
    bounds.center.set(x0+pitch*.5,(lo+hi)*.5,z0+pitch*.5)
    bounds.radius=Math.hypot(24,(hi-lo)*.5+1.6)
    cell.total=0
    let blooms=0
    cell.i=i;cell.j=j
    if(lo>927||hi<17||Math.abs(x0)>15700||Math.abs(z0)>15700)return
    const r=this.random(Math.imul(i,1849219)^Math.imul(j,537029)^153391)
    for(let n=0;n<tufts;n++){
      const u=r(),v=r(),x=x0+u*pitch,z=z0+v*pitch
      if(reserved(x,z,this.avoid))continue
      const upper=u+v>1
      const dx=(upper?d-c:b-a)/pitch,dz=(upper?d-b:c-a)/pitch
      const slope=dx*dx+dz*dz
      if(slope>.28)continue
      const y=upper?c*(1-u)+b*(1-v)+d*(u+v-1):b*u+c*v+a*(1-u-v)
      const shore=y-waterLevel(x,z)
      const cover=clamp((y-17)/14)*clamp((shore-10)/9)*clamp((927-y)/166)*clamp((.28-slope)*6)
      if(r()>=cover)continue
      const fold=Math.sin(.078*x+.055*z+1.7*Math.sin(.084*z))
      const tuft=.55+.29*fold+.24*Math.cos(.177*z-.122*x)
      if(r()>.62+.51*tuft)continue
      const hay=.51+.26*Math.sin(.012*x-.018*z+1.17*Math.sin(x*.009))+.23*Math.sin(.041*x+.013*z)
      const patch=.55+.29*Math.sin(.163*x+.182*z+fold)+.25*Math.cos(.35*z-.107*x)
      const dryness=clamp(hay+.18*(tuft-.5)+.23*(r()-.5))
      const height=(.27+.28*r()+.28*tuft)*(1-.17*dryness)
      const swath=hay+.16*fold+.23*Math.cos(x*.11-z*.065)
      const grass=swath<.38?0:swath<.699?1:2
      put(cell,grass,x,y,z,height*scale[grass],r()*6.28,dryness,dx,dz)
      if(blooms<flowers&&patch>.612&&r()<.82*(patch-.49)){
        const alt=Math.sin(x*.053-z*.037+fold)>.05
        const kind=hay>.65?(alt?5:4):hay>.33?(alt?8:3):(alt?7:6)
        const h=(height+.182+.151*r())*scale[kind]
        put(cell,kind,x,y,z,h,r()*6.28,clamp(hay+.14*(r()-.5)),dx,dz)
        blooms++
      }
    }
  }
  update(eye,low){
    const i=Math.floor(eye.x/pitch),j=Math.floor(eye.z/pitch)
    const limit=low?30:61
    const range=eye.y>1000||Math.abs(eye.y-this.ground(eye.x,eye.z))>limit*3?0:low?1:2
    if(this.i===i&&this.j===j&&this.range===range&&
      (this.x-eye.x)**2+(this.y-eye.y)**2+(this.z-eye.z)**2<5**2)return
    this.i=i;this.j=j;this.x=eye.x;this.y=eye.y;this.z=eye.z;this.range=range
    for(const pool of this.pools){
      pool.mesh.visible=false
      pool.mesh.geometry.instanceCount=pool.total=0
    }
    if(range===0)return
    for(let x=i-range;x<=i+range;x++)for(let z=j-range;z<=j+range;z++){
      const cell=this.cells[((x%5+5)%5)*5+(z%5+5)%5]
      if(cell.i!==x||cell.j!==z)this.populate(cell,x,z)
      const b=cell.bounds
      const dx=Math.max(0,Math.abs(b.center.x-eye.x)-pitch*.5)
      const dz=Math.max(0,Math.abs(b.center.z-eye.z)-pitch*.5)
      const dy=Math.max(0,eye.y-cell.max,cell.min-eye.y)
      if(dx*dx+dz*dz+dy*dy>(limit+5)**2)continue
      const src=cell.sites
      const n=low?Math.ceil(cell.total*.63):cell.total
      for(let k=0;k<n;k++){
        const p=8*k,seed=src[p+4]*5.072,r=limit*(.61+.39*(seed-Math.floor(seed)))+5
        if((src[p]-eye.x)**2+(src[p+1]-eye.y)**2+(src[p+2]-eye.z)**2>r*r)continue
        const target=this.pools[cell.kinds[k]],dst=target.data.array,off=target.total++*8
        for(let j=0;j<8;j++)dst[off+j]=src[p+j]
      }
    }
    for(const {mesh,data,total,bounds} of this.pools)if(total){
      mesh.visible=true;mesh.geometry.instanceCount=total
      bounds.center.copy(eye);bounds.radius=limit+8
      data.clearUpdateRanges();data.addUpdateRange(0,8*total);data.needsUpdate=true
    }
  }
}
function put(cell,kind,x,y,z,h,a,t,dx,dz){
  cell.kinds[cell.total]=kind
  const off=cell.total++*8,data=cell.sites
  data[off]=x;data[off+1]=y;data[off+2]=z;data[off+3]=h
  data[off+4]=a;data[off+5]=t;data[off+6]=dx;data[off+7]=dz
}
