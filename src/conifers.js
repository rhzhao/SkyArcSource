import * as T from 'three'
import {waterLevel} from './ground.js'
import {forestAtlas} from './forestAtlas.js'
import {crown} from './forestModels.js'
import {forestMaterials} from './forestShaders.js'
import {Meadow} from './meadow.js'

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
function reserved(x,z){
  return x>790&&x<1540&&z>4180&&z<8200||
    ((x-2530)/1600)**2+((z+3000)/2420)**2<.81**2||
    (x+7430)**2+(z-4070)**2<185**2
}
export function plant(ground,random,urban){
  const tiles=new Map(),r=random(38271),park=random(57209)
  function place(x,y,z,h,k,tint,width,urbanTree=false){
    const rotation=urbanTree?-.01-6.27*park():.01+6.27*r()
    // The fishing village has hand-placed trees along its lanes. Leave its
    // footprint clear without changing any of the surrounding grove seeds.
    if(!urbanTree&&x>=-1730&&x<=-1030&&z>=3560&&z<=3970)return
    if(!urbanTree&&y<17)return
    const i=Math.floor(x/pitch),j=Math.floor(z/pitch),id=100*i+j
    let tile=tiles.get(id)
    if(!tile){
      tile={i,j,lo:Infinity,hi:-Infinity,list:[],count:[0,0,0,0]}
      tiles.set(id,tile)
    }
    tile.lo=Math.min(tile.lo,y);tile.hi=Math.max(tile.hi,y+h)
    tile.list.push(x,y,z,h,k,width,tint,rotation)
    tile.count[k]++
  }
  for(let j=0;j<urban.length;j+=4){
    const [x,y,z,h]=urban.slice(j,j+4)
    const street=Math.abs((x-1450)/144-Math.round((x-1450)/144))*144>56||
      Math.abs((z+4640)/140-Math.round((z+4640)/140))*140>56
    const k=street?(Math.sin(x*.035)>.12?3:2):park()<.16?1:park()<.57?2:3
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
  return [...tiles.values()]
}

export class Forest{
  tiles=[];pools=[];focus=new T.Vector4()
  constructor(scene,light,ground,random,urban=[]){
    this.meadow=new Meadow(scene,light,ground,random)
    const r=random(961)
    const mats=forestMaterials(light,forestAtlas(random(113)),this.focus)
    const shape=silhouettes(),patch=new T.PlaneGeometry(2,2,3,3)
    const tiles=plant(ground,random,urban)
    for(const {i,j,lo,hi,list} of tiles){
      // Thin the far edge uniformly across each grove.
      for(let a=list.length-8;a>0;a-=8){
        const b=8*Math.floor(r()*(1+a/8))
        for(let k=0;k<8;k++){
          const t=list[a+k];list[a+k]=list[b+k];list[b+k]=t
        }
      }
      const data=new T.InstancedInterleavedBuffer(new Float32Array(list),8)
      const center=new T.Vector3((i+.5)*pitch,(lo+hi)/2,(j+.5)*pitch)
      const bounds=new T.Sphere(center,Math.hypot(pitch*.708,(hi-lo)/2)+24)
      this.tiles.push({bounds,data,mesh:batch(scene,shape,mats.far,data,bounds)})
    }
    // Even the tallest tree switches to 3D inside half a tile. Four tiles
    // bound the total population of each species in both moving buffers.
    for(let k=0;k<4;k++){
      const capacity=tiles.map(t=>t.count[k]).sort((a,b)=>b-a).slice(0,4).reduce((a,b)=>a+b,0)
      for(const fine of [false,true]){
        const data=new T.InstancedInterleavedBuffer(new Float32Array(capacity*8),8)
        data.setUsage(T.DynamicDrawUsage)
        const bounds=new T.Sphere()
        const mesh=batch(scene,crown(k,fine,random),mats.near,data,bounds)
        const shadow=batch(scene,patch,mats.shadow,data,bounds)
        this.pools.push({mesh,shadow,bounds,data,fine,n:0})
      }
    }
  }
  update(eye,low){
    this.meadow.update(eye,low)
    const focus=this.focus,limit=low?213:reach,far=low?3400:5600
    if(focus.w===limit&&(focus.x-eye.x)**2+(focus.y-eye.y)**2+(focus.z-eye.z)**2<14**2)return
    focus.set(eye.x,eye.y,eye.z,limit)
    for(const pool of this.pools)pool.n=0
    for(const {bounds,data,mesh} of this.tiles){
      const d=bounds.center.distanceTo(eye)
      mesh.visible=d<far
      if(!mesh.visible)continue
      mesh.geometry.instanceCount=Math.ceil(data.count*Math.min(1,(far-d)/1650))
      if(d>bounds.radius+limit*1.25)continue
      const a=data.array
      for(let i=0;i<a.length;i+=8){
        const dist2=(a[i]-eye.x)**2+(a[i+1]-eye.y)**2+(a[i+2]-eye.z)**2
        const radius=limit*(.63+.017*a[i+3])
        if(dist2>=radius*radius)continue
        const pool=this.pools[2*a[i+4]+(dist2<radius*radius*.17?1:0)]
        const offset=pool.n++*8
        for(let j=0;j<8;j++)pool.data.array[offset+j]=a[i+j]
      }
    }
    for(const {mesh,shadow,bounds,data,fine,n} of this.pools){
      mesh.visible=shadow.visible=n>0
      if(!n)continue
      bounds.center.copy(eye);bounds.radius=limit*(fine?.53:1.25)+40
      mesh.geometry.instanceCount=shadow.geometry.instanceCount=n
      data.clearUpdateRanges();data.addUpdateRange(0,n*8);data.needsUpdate=true
    }
  }
}
