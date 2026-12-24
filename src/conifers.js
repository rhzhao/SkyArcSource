import * as T from 'three'
import {waterLevel} from './ground.js'
import {forestAtlas} from './forestAtlas.js'
import {crown,treeSpecies,radii} from './forestModels.js'
import {forestMaterials} from './forestShaders.js'
import {Meadow,canPlant,paintForestCover} from './meadow.js'
import {slopeForest} from './forestSlope.js'

const pitch=1200,reach=375
function silhouettes(){
  // An upright silhouette facing the viewer, plus a crown visible from above.
  const g=new T.BufferGeometry(),p=[],s=[],n=[]
  for(let k=0;k<2;k++)for(const [x,y] of [[-1,0],[1,0],[1,1],[-1,1]]){
    p.push(x,k?.55:y,k?y*2-1:0)
    n.push(0,1,0);s.push(x*.5+.5,y,k,1)
  }
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setAttribute('normal',new T.Float32BufferAttribute(n,3))
  g.setAttribute('surface',new T.Float32BufferAttribute(s,4))
  g.setIndex([0,1,2,0,2,3,4,5,6,4,6,7])
  return g
}
function batch(scene,shape,material,data,bounds){
  const g=new T.InstancedBufferGeometry()
  g.index=shape.index;g.attributes={...shape.attributes}
  g.setAttribute('tree',new T.InterleavedBufferAttribute(data,4,0))
  g.setAttribute('traits',new T.InterleavedBufferAttribute(data,4,4))
  g.instanceCount=0;g.boundingSphere=bounds
  const mesh=new T.Mesh(g,material)
  mesh.visible=false;mesh.matrixAutoUpdate=false
  scene.add(mesh)
  return mesh
}
function protectedSite(x,z){
  return x>790&&x<1540&&z>4180&&z<8200||
    (x+7430)**2+(z-4070)**2<185**2
}
function reserved(x,z){
  return protectedSite(x,z)||((x-2530)/1600)**2+((z+3000)/2420)**2<.81**2
}
export function plant(ground,random,urban=[]){
  const avoid=urban.excludesVegetation
  const preserve=avoid?protectedSite:reserved
  const tiles=new Map(),r=random(38271),park=random(57209)
  const type=random(930227)
  function place(x,y,z,h,k,tint,width,urbanTree=false,angle){
    const rotation=angle??(urbanTree?-.01-6.27*park():.01+6.27*r())
    // The fishing village has hand-placed trees along its lanes. Leave its
    // footprint clear without changing any of the surrounding grove seeds.
    if(!urbanTree&&x>=-1730&&x<=-1030&&z>=3560&&z<=3970)return
    if(!urbanTree&&(y<17||Math.abs(x)>15400||Math.abs(z)>15400))return
    // Preserve the distribution of long-established groves. An independent
    // seed introduces cold-adapted conifers and riparian broadleaf stands.
    if(angle==null&&!urbanTree&&k<4&&h>6){
      const v=type(),high=y-waterLevel(x,z)>345
      if(k===0)k=v<.50?0:v<(high?.653:.82)?4:5
      else if(k===1)k=v<.62?1:v<.87?4:5
      else if(k===2)k=v<.52?2:v<.82||high?6:7
      else if(v<.27)k=high?6:7
    }
    // The new coastal road and glacier landing sites cross existing stands.
    // Apply exclusions after both random streams to preserve the other trees.
    if(!urbanTree&&((avoid?!canPlant(avoid,x,z,1+h*width*radii[k]):
        x>480&&x<1640&&z> -4600&&z< -1360)||
      (x-8241)**2+(z+9881)**2<130**2||(x-8829)**2+(z+7332)**2<145**2))return
    const i=Math.floor(x/pitch),j=Math.floor(z/pitch),id=100*i+j
    let tile=tiles.get(id)
    if(!tile){
      tile={i,j,lo:Infinity,hi:-Infinity,list:new Float32Array(1024),length:0,count:treeSpecies.map(()=>0)}
      tiles.set(id,tile)
    }
    tile.lo=Math.min(tile.lo,y);tile.hi=Math.max(tile.hi,y+h)
    // Keep working storage in 32-bit instance format throughout planting.
    const a=tile.length
    if(a===tile.list.length){
      const bigger=new Float32Array(a+8*Math.ceil(a/16))
      bigger.set(tile.list);tile.list=bigger
    }
    const list=tile.list
    list[a]=x;list[a+1]=y;list[a+2]=z;list[a+3]=h
    list[a+4]=k;list[a+5]=width;list[a+6]=tint;list[a+7]=rotation
    tile.length+=8
    tile.count[k]++
  }
  for(let j=0;j<urban.length;j+=4){
    const [x,y,z,h]=urban.slice(j,j+4)
    // The street plan curves around the canal. Identify kerb and bank
    // planting by their planting-bed heights rather than the old grid.
    const grade=y-ground(x,z),street=Math.abs(grade-.64)<.034
    const k=street?(Math.sin(x*.035+z*.021)>.12?3:2):
      Math.abs(grade-1)<.035?7:[1,2,3,4,6][Math.floor(park()*5)]
    place(x,y,z,h,k,.13+.81*park(),(street?.78:.9)+park()*.24,true)
  }
  for(let i=-9;i<10;i++)for(let j=-10;j<9;j++){
    const east=i>=2&&i<5&&j>=0&&j<5
    const lake=(i>=-9&&i<=-4&&j>=1&&j<=5)||(i>=5&&i<=9&&j>=-9&&j<=-5)
    if(Math.abs(i+.5)>5.5&&!lake)continue
    const groups=east?131:lake?101:66
    for(let a=0;a<groups;a++){
      const u=(i+r())*pitch,v=(j+r())*pitch
      const dominant=r(),tint=r(),scale=.73+.36*r(),spread=64+119*r()
      const n=26+Math.floor(57*r())
      for(let b=0;b<n;b++){
        const x=u+(r()+r()-1)*spread,z=v+(r()+r()-1)*spread
        if(reserved(x,z))continue
        const y=ground(x,z),level=waterLevel(x,z),cold=level>1000
        if(y<(level?level+2:9)||y>(cold?1340:level?898:784)+r()*(cold?58:137))continue
        const dx=ground(x+5,z)-ground(x-5,z),dz=ground(x,z+5)-ground(x,z-5)
        if(dx*dx+dz*dz>58)continue
        const moisture=Math.min(1,Math.max(0,(y-level)/585))
        const choice=r()<.78?dominant:r()
        const fir=cold?.88:.24+.43*moisture
        const k=choice<fir?0:choice<(cold?1:.52+.4*moisture)?1:choice<.82?2:3
        const height=(12+r()*16)*scale*(cold?.62:1)*(k===0?1.1:k===2?.86:.98)
        const hue=Math.min(1,Math.max(0,.64*tint+.43*r()-.035))
        place(x,y,z,height,k,hue,.81+.4*r())
        if(!cold&&b%7===0){
          const sx=x+5+r()*4,sz=z-6+r()*12,sy=ground(sx,sz)
          if(!reserved(sx,sz)&&sy>waterLevel(sx,sz)+2&&Math.abs(sy-y)<3)
            place(sx,sy,sz,2.1+3.1*r(),2,.15+.37*r(),1.6+.62*r())
        }
      }
    }
  }
  // The lodge gardens use the same living crowns as the mountain forest.
  // Reserve the footpath, the two guest cottages, and the bell tower.
  const island=random(3517)
  for(let i=0;i<160;i++){
    const a=island()*Math.PI*2,r=.32+.65*island()
    const dx=r*171*Math.cos(a),dz=r*135*Math.sin(a)
    const u=-7430+dx,v=4070+dz,y=ground(u,v)
    if(y<741||Math.abs(dx)<12||Math.abs(dx)<46&&Math.abs(dz)<38||
      Math.abs(Math.abs(dx)-71)<14&&Math.abs(dz-43)<14)continue
    const kind=island()<.67?0:island()<.6?3:2
    place(u,y,v,8+island()*16,kind,.13+island()*.8,.82+island()*.31)
  }
  // Smaller coastal copses and the outer valleys beyond the original grid.
  // Probe each tile first so we do not sample dense stands on open sea.
  const seed=random(81179)
  for(let i=-13;i<=12;i++)for(let j=-13;j<=12;j++){
    const outer=Math.abs(i+.5)>5.5||j< -10||j>=9
    const ceiling=outer?900:510
    let viable=false
    for(let a=0;a<25&&!viable;a++){
      const u=(i+.1+.2*(a%5))*pitch,v=(j+.1+.2*Math.floor(a/5))*pitch
      const h=ground(u,v)-waterLevel(u,v)
      viable=h>14&&h<ceiling
    }
    if(!viable)continue
    for(let n=0;n<(outer?176:82);n++){
      const u=(i+seed())*pitch,v=(j+seed())*pitch
      const cohort=seed(),warm=seed(),spread=46+seed()*91
      for(let s=0;s<45;s++){
        const x=u+(seed()+seed()-1)*spread,z=v+(seed()+seed()-1)*spread
        if(reserved(x,z)||(x-3782.7)**2+(z-2998.3)**2<14**2)continue
        const y=ground(x,z),level=waterLevel(x,z),height=y-level
        if(height<12||height>ceiling||y>945)continue
        const dx=ground(x+6,z)-ground(x-6,z),dz=ground(x,z+6)-ground(x,z-6)
        if(dx*dx+dz*dz>48)continue
        const choice=seed()<.73?cohort:seed()
        const k=height<194?(choice<.55?7:choice<.81?6:3):
          height<510?(choice<.56?6:choice<.82?3:4):
          height<690&&choice<.16?6:choice<.48?5:choice<.83?4:0
        const h=(k===7?7:10)+seed()*(k===4?19:14)
        place(x,y,z,h,k,.58*warm+.42*seed(),.79+.38*seed())
      }
    }
  }
  slopeForest(ground,waterLevel,tiles,place,preserve)
  for(const tile of tiles.values())tile.list=tile.list.subarray(0,tile.length)
  return [...tiles.values()]
}

function addTree(pool,a,i){
  const offset=pool.n++*8
  for(let j=0;j<8;j++)pool.data.array[offset+j]=a[i+j]
}
const maxClose=16
export class Forest{
  tiles=[];pools=[];focus=new T.Vector4()
  constructor(scene,light,ground,random,urban=[],atlas=forestAtlas(random(113))){
    this.meadow=new Meadow(scene,light,ground,random,urban.excludesVegetation)
    const mats=forestMaterials(light,atlas,this.focus)
    const shape=silhouettes(),patch=new T.PlaneGeometry(2,2,3,3)
    const tiles=plant(ground,random,urban)
    if(light.u?.uForestCover)paintForestCover(light.u.uForestCover.value,tiles)
    for(const tile of tiles){
      const {i,j,lo,hi,list}=tile
      // Bucket by a stable per-tree fade rank. The CPU can omit every
      // bucket beyond the near side of the tile without a visible edge.
      const ends=new Uint32Array(32)
      for(let n=7;n<list.length;n+=8){
        const code=Math.fround(Math.abs(list[n])*17)
        ends[Math.floor((code-Math.floor(code))*32)]++
      }
      for(let n=1;n<32;n++)ends[n]+=ends[n-1]
      const sorted=new Float32Array(list.length),start=ends.slice()
      for(let n=0;n<list.length;n+=8){
        const code=Math.fround(Math.abs(list[n+7])*17)
        const offset=8*--start[Math.floor((code-Math.floor(code))*32)]
        for(let q=0;q<8;q++)sorted[offset+q]=list[n+q]
      }
      tile.list=null
      const data=new T.InstancedInterleavedBuffer(sorted,8)
      const center=new T.Vector3((i+.5)*pitch,(lo+hi)/2,(j+.5)*pitch)
      const bounds=new T.Sphere(center,Math.hypot(pitch*.708,(hi-lo)/2)+24)
      this.tiles.push({bounds,ends,data,mesh:batch(scene,shape,mats.far,data,bounds)})
    }
    // Even the tallest tree switches to 3D inside half a tile. Four tiles
    // bound the total population of each species in the moving buffers.
    for(let k=0;k<treeSpecies.length;k++){
      const capacity=tiles.map(t=>t.count[k]).sort((a,b)=>b-a).slice(0,4).reduce((a,b)=>a+b,0)
      for(const level of [false,'branch',true]){
        const data=new T.InstancedInterleavedBuffer(new Float32Array((level===true?maxClose:capacity)*8),8)
        data.setUsage(T.DynamicDrawUsage)
        const bounds=new T.Sphere()
        const mesh=batch(scene,crown(k,level,random),mats.near,data,bounds)
        const shadow=batch(scene,patch,mats.shadow,data,bounds)
        this.pools.push({mesh,shadow,bounds,data,level,kind:k,n:0})
      }
    }
  }
  update(eye,low){
    this.meadow.update(eye,low)
    const focus=this.focus,limit=low?213:reach,far=low?3400:5600
    if(focus.w===limit&&(focus.x-eye.x)**2+(focus.y-eye.y)**2+(focus.z-eye.z)**2<4**2)return
    focus.set(eye.x,eye.y,eye.z,limit)
    const close=[]
    for(const pool of this.pools)pool.n=0
    for(const {bounds,ends,data,mesh} of this.tiles){
      const d=bounds.center.distanceTo(eye)
      const fraction=(far-d+bounds.radius)/1650
      mesh.visible=fraction>0
      if(!mesh.visible)continue
      mesh.geometry.instanceCount=ends[Math.min(31,1+Math.floor(fraction*32))]
      if(d>bounds.radius+limit*1.25)continue
      const a=data.array
      for(let i=0;i<a.length;i+=8){
        const dist2=(a[i]-eye.x)**2+(a[i+1]-eye.y)**2+(a[i+2]-eye.z)**2
        const radius=limit*(.63+.017*a[i+3])
        if(dist2>=radius*radius)continue
        const kind=a[i+4],height=a[i+3]
        // Measure against the tree's vertical extent so a pass over the
        // crown gets just as much detail as a view from beside the trunk.
        const dy=Math.max(0,eye.y-a[i+1]-height,a[i+1]-eye.y)
        const surface2=(a[i]-eye.x)**2+dy*dy+(a[i+2]-eye.z)**2
        if(surface2<((low?9:16)+height*(low?.4:.79))**2){
          close.push({a,i,kind,surface2})
        }else addTree(this.pools[3*kind+(dist2<radius*radius*.17?1:0)],a,i)
      }
    }
    // The cap is shared across all species. Overflow retains full branch
    // detail and all trees remain visible even in the densest stands.
    close.sort((a,b)=>a.surface2-b.surface2)
    for(const [j,{a,i,kind}] of close.entries()){
      addTree(this.pools[3*kind+(j<(low?5:maxClose)?2:1)],a,i)
    }
    for(const {mesh,shadow,bounds,data,level,n} of this.pools){
      mesh.visible=shadow.visible=n>0
      mesh.geometry.instanceCount=shadow.geometry.instanceCount=n
      if(!n)continue
      bounds.center.copy(eye);bounds.radius=level===true?98:limit*(level?.53:1.25)+40
      data.clearUpdateRanges();data.addUpdateRange(0,n*8);data.needsUpdate=true
    }
  }
}
