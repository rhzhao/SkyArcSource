import {SeaTiles} from './seaTiles.js'
import {coastMap,shorePatch} from './shoreMesh.js'
import {SeaPass} from './seaPass.js'
import {windTexture} from './seaTexture.js'
import {Mirror,mirrorShader} from './mirror.js'
import {rockVertex,rock,Alpine} from './alpine.js'
import {cloudVertex,cloudFrag,extraClouds} from './skyclouds.js'
import {Lakes} from './lakes.js'
import {seaGrid,oceanVertex} from './tide.js'
import {ocean} from './water.js'
import * as T from 'three'
import data from '../assets/terrain.bin'
import {CloudVolume} from './volume.js'
import vapour from '../assets/clouds.bin'
import {groundSource} from './ground.js'
import {tex,pass} from './lighting.js'
export const {ground,node,floor,coast}=groundSource(data)
export function random(seed){
  return ()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
}
const skyFrag=`
varying vec3 vP;
void main(){
  vec3 dir=normalize(vP-cameraPosition);
  vec3 col=atmosphere(dir);
  vec2 cloudUV=dir.xz/max(.064,dir.y+.035);
  vec2 wisp=cloudUV*vec2(.023,.041)+vec2(uTime*.00049,.7);
  float n=noise(wisp+noise(wisp*.37)*.192)*.74+noise(wisp*3.)*.26;
  float high=smoothstep(.44,.74,n)*smoothstep(.04,.26,dir.y)*uClouds;
  vec2 filament=mat2(.83,.56,-.56,.83)*cloudUV*vec2(.017,.106);
  float fibre=noise(filament+vec2(uTime*.00039,.12*n));
  fibre=.66*fibre+.34*noise(filament*2.71+.1*fibre);
  high+=smoothstep(.42,.78,fibre)*smoothstep(.10,.41,dir.y)*.52*uClouds;
  col=mix(col,mix(vec3(.89,.625,.546),vec3(.997,.984,.967),uWarm.g*uWarm.g),high*.46);
  gl_FragColor=vec4(col,1.);
}
`
const indexPool=new Map()
function indices(step){
  if(indexPool.has(step))return indexPool.get(step)
  const ix=[]
  for(let j=0;j<64;j+=step)for(let i=0;i<64;i+=step){
    let a=i+j*65,b=a+step,c=a+step*65,d=c+step
    ix.push(a,c,b,c,d,b)
  }
  for(let e=0;e<4;e++)for(let i=0;i<64;i+=step){
    const a=[i,4160+i,i*65,64+i*65][e],b=a+step*(e<2?1:65),c=4225+65*e+i
    ix.push(a,b,c,b,c,c+step)
  }
  const attr=new T.Uint16BufferAttribute(ix,1)
  indexPool.set(step,attr)
  return attr
}
// Four index buffers share one local grid and one height/normal texture.
// Skirts live below the collision surface and cover cracks between LODs.
function patchGrid(){
  const a=new Float32Array(4485*3)
  for(let j=0;j<=64;j++)for(let i=0;i<=64;i++){
    let k=(j*65+i)*3
    a[k]=(i-32)*32;a[k+2]=(j-32)*32
  }
  for(let e=0;e<4;e++)for(let i=0;i<=64;i++){
    const k=(4225+65*e+i)*3,j=[i,i+4160,i*65,64+i*65][e]*3
    a[k]=a[j];a[k+1]=-370;a[k+2]=a[j+2]
  }
  const position=new T.BufferAttribute(a,3)
  return [1,2,4,8].map(step=>{
    const g=new T.BufferGeometry()
    g.setAttribute('position',position);g.setIndex(indices(step))
    g.boundingSphere=new T.Sphere(new T.Vector3(0,1510,0),2830)
    return g
  })
}
export function packedGround(){
  const map=new Uint8Array(1025**2*4)
  for(let j=0;j<1025;j++)for(let i=0;i<1025;i++){
    const k=(j*1025+i)*4,h=(node(i,j)+256)*16
    const x=node(i-1,j)-node(i+1,j),z=node(i,j-1)-node(i,j+1)
    const f=127.5/(64+Math.abs(x)+Math.abs(z))
    map[k]=h>>8;map[k+1]=h&255
    map[k+2]=Math.round(127.5+x*f);map[k+3]=Math.round(127.5+z*f)
  }
  const t=tex(map,1025);t.generateMipmaps=false;t.minFilter=T.LinearFilter
  return t
}
export class World{
  patches=[]; low=false
  constructor(scene,light){
    this.light=light
    light.u.uTerrain.value=packedGround()
    light.u.uCoast={value:coastMap(coast)}
    this.pass=new SeaPass(ground)
    this.alpine=new Alpine(scene,light,ground,random)
    this.mirror=new Mirror(light)
    this.lakes=new Lakes(scene,light,ground,random,this.mirror.uniforms)
    const terrain=light.material(rockVertex,rock)
    this.grid=patchGrid()
    for(let z=0;z<1024;z+=64)for(let x=0;x<1024;x+=64){
      let peak=-Infinity,lowest=Infinity
      for(let j=z;j<=z+64;j++)for(let i=x;i<=x+64;i++){
        const h=node(i,j)
        peak=Math.max(peak,h);lowest=Math.min(lowest,h)
      }
      if(peak<0)continue
      const p=new T.Mesh(this.grid[3],terrain)
      // A moving LOD threshold must never move the mean high-water
      // line. Include a dry margin to preserve sloping beaches.
      p.userData.coastal=lowest<=13
      if(p.userData.coastal)p.userData.beach=shorePatch(this.grid[0],coast,x,z)
      p.position.set((x-480)*32,0,(z-480)*32)
      p.boundingSphere=new T.Sphere(new T.Vector3(0,peak*.5,0),Math.hypot(1450,peak*.5+390))
      p.updateMatrix();p.matrixAutoUpdate=false
      this.patches.push(p);scene.add(p)
    }
    this.alpine.coast.pass=this.pass
    const sea=this.sea=new T.Mesh(seaGrid(),light.material(oceanVertex,mirrorShader+ocean,{...this.mirror.uniforms,...this.pass.uniforms,...this.alpine.coast.reef.uniforms,uWindWaves:{value:windTexture()}}))
    sea.frustumCulled=false;sea.renderOrder=2;scene.add(sea)
    const sky=this.sky=new T.Mesh(new T.SphereGeometry(34000,40,28),light.material(pass,skyFrag,{}, {depthWrite:false,side:T.BackSide}))
    sky.renderOrder=3;scene.add(sky)
    const g=new T.InstancedBufferGeometry(),plane=new T.PlaneGeometry(1,1)
    g.index=plane.index;g.attributes=plane.attributes
    const rand=random(471)
    this.cloudData=[]
    for(let i=0;i<182;i++){
      const x=(rand()-.5)*46000,z=(rand()-.5)*46000
      let y=2410+rand()*1680,w=1750+rand()*4740
      if(i<58){ y=900+rand()*910;w=990+rand()*2080 }
      if(Math.hypot(x-740,z-1790)<4100 || y<ground(x,z)-220)continue
      this.cloudData.push({x,y,z,n:i%2,w,h:w*(.112+rand()*.23)})
    }
    // A real volumetric crossing, aligned with the cloud-corridor start.
    this.corridor={x:-500,y:2190,z:-5890,n:1,w:1690,h:515}
    this.cloudData.push(this.corridor)
    this.cloudData.push({x:-2020,y:1170,z:740,n:1,w:3320,h:438},{x:-4250,y:1480,z:-3900,n:0,w:3990,h:715},{x:-1660,y:450,z:-3530,n:0,w:2150,h:279})
    extraClouds(this.cloudData,rand)
    const n=g.instanceCount=this.cloudData.length
    this.volume=new CloudVolume(scene,light,n)
    g.setAttribute('cloud',new T.InstancedBufferAttribute(new Float32Array(n*4),4))
    g.setAttribute('size',new T.InstancedBufferAttribute(new Float32Array(n*2),2))
    this.clouds=new T.Mesh(g,light.material('uniform float uTime;'+cloudVertex,cloudFrag,{uVapour:{value:tex(vapour,512,T.RGFormat)}},{transparent:true,depthWrite:false,side:T.FrontSide}))
    this.clouds.frustumCulled=false;this.clouds.renderOrder=4;scene.add(this.clouds)
  }
  reflect(renderer,scene,camera){
    this.mirror.draw(renderer,scene,camera,this.sea,this.lakes,this.low)
  }
  update(eye,aircraft,camera){
    // The high-quality mirror hides the original mesh. Tiles are used
    // only on the low path, where there is no secondary reflection pass.
    if(this.low&&camera){
      if(!this.tiles){
        this.tiles=new SeaTiles(this.sea.geometry,this.sea.material)
        this.sea.parent.add(this.tiles.group)
      }
      this.sea.visible=false
      this.tiles.group.visible=true
      this.tiles.update(camera)
    }else if(this.tiles){
      this.tiles.group.visible=false
      this.sea.visible=true
    }
    this.sky.position.copy(eye)
    this.alpine.update(eye,this.low)
    this.lakes.update(eye,this.low)
    for(const p of this.patches){
      const d=Math.hypot(p.position.x-eye.x,p.position.z-eye.z)
      p.visible=d<17400
      if(p.visible)p.geometry=p.userData.beach||this.grid[d<(this.low?3200:5900)?0:d<(this.low?4600:9400)?1:d<13400?2:3]
    }
    const a=this.clouds.geometry.attributes
    const on=this.clouds.visible=this.light.u.uClouds.value>.01
    this.volume.obj.visible=on
    this.light.u.uMist.value=0
    this.cloudContact=0
    if(!on)return
    for(const c of this.cloudData){
      const wind=this.light.u.uTime.value*2.8
      c.wx=c===this.corridor?c.x+48*Math.sin(wind/48):((c.x+23000+wind)%46000)-23000
      c.d=(eye.x-c.wx)**2+(eye.y-c.y)**2+(eye.z-c.z)**2
      if(c.d<(c.w+250)**2){
        this.cloudContact=Math.max(this.cloudContact,this.volume.haze(c,aircraft)*this.light.u.uClouds.value)
        this.light.u.uMist.value=Math.max(this.light.u.uMist.value,this.volume.haze(c,eye)*.93*this.light.u.uClouds.value)
      }
    }
    this.cloudData.sort((p,q)=>q.d-p.d)
    // The settled, distant layer is sorted separately from the near volumes.
    this.volume.update(this.cloudData,this.low,on)
    let n=0
    for(const c of this.cloudData)if(c.d>7900**2&&c.d<25500**2){
      a.cloud.setXYZW(n,c.wx,c.y,c.z,c.n);a.size.setXY(n++,c.w,c.h)
    }
    this.clouds.geometry.instanceCount=n
    a.cloud.needsUpdate=a.size.needsUpdate=true
  }
}
