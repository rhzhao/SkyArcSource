import * as T from 'three'
import {swellHeight} from './swells.js'
import {tau,marineMaterial,instances,visible} from './offshoreKit.js'
import {ferry,freighter,yacht,mark} from './offshoreVessels.js'
import {WindFarms} from './offshoreWind.js'
import {Wakes} from './offshoreFoam.js'

// Invert an arc-length table so speed over ground stays constant through
// both tight and broad turns. +Z is the bow in the model frame.
function route(cx,cz,rx,rz,speed,phase,length){
  const n=1024,table=new Float64Array(n+1)
  for(let i=1;i<=n;i++){
    const a=(i-.5)*tau/n
    table[i]=table[i-1]+Math.hypot(rx*Math.cos(a),rz*Math.sin(a))*tau/n
  }
  const total=table[n]
  function pose(t,out={}){
    const distance=((phase*total+speed*t)%total+total)%total
    let lo=0,hi=n
    while(hi-lo>1){
      const mid=(lo+hi)>>1
      if(table[mid]<distance)lo=mid
      else hi=mid
    }
    const a=(lo+(distance-table[lo])/(table[hi]-table[lo]))*tau/n
    const u=Math.sin(a),v=Math.cos(a)
    out.x=cx+rx*u;out.z=cz+rz*v;out.yaw=Math.atan2(rx*v,-rz*u)
    return out
  }
  return {length,speed,pose,period:total/speed}
}
const express=route(-53,6580,510,1840,12.24,0,132)
export const ferryPose=express.pose
const fleets=[
  [ferry,[express,route(-2457,9320,344,1115,10.23,.721,132)]],
  [freighter,[route(-1516,5360,453,954,8.57,.23,178),route(-294,9980,1468,766,9.42,.641,178)]],
  [yacht,[
    route(-1130,6650,420,198,5.57,.29,26.3),
    route(-1004,8927,504,129,6.16,.715,26.3),
    route(-97,7330,278,670,5.476,.325,26.3),
    route(-86,5450,184,432,6.23,.719,26.3),
    route(2261,8190,228,631,5.617,.732,26.3),
    route(253,10014,711,354,5.92,.317,26.3),
    route(-760,10348,252,86,5.176,.66,26.3)
  ]]
]

// Paired lateral marks run down the main approach. Outer marks delineate
// the broad shipping channel and the passage to the west of the airfield.
const marks=[
  [[-160,8498],[-284,7930],[-297,7380],[-309,6730],[-284,6090],[-178,5320],[-280,4610],
    [-1990,8790],[-2046,9782],[-1997,10502],[-791,11040],[1300,10665],[1592,9210],[-2081,5870]],
  [[136,8522],[94,7910],[105,7370],[193,6703],[226,6077],[215,5316],[254,4610],
    [-1829,8826],[-1914,9782],[-1775,10502],[-647,11020],[1513,10697],[1660,9032],[-2164,5870]]
]

// Sample the water at the ends and sides of each vessel; the long hulls
// average out short waves while the narrow marks follow their local slope.
const transform=new T.Object3D()
function floatAt(x,z,yaw,t,length,eye){
  const amp=1-T.MathUtils.smoothstep(Math.hypot(eye.x-x,eye.z-z),585,995)
  const half=length*.347,side=length*.086
  const c=Math.cos(yaw),s=Math.sin(yaw)
  const bow=swellHeight(x+s*half,z+c*half,t),stern=swellHeight(x-s*half,z-c*half,t)
  const right=swellHeight(x+c*side,z-s*side,t),left=swellHeight(x-c*side,z+s*side,t)
  const center=swellHeight(x,z,t)
  const y=(center*2+bow+stern+right+left)/6
  const pitch=Math.atan2(stern-bow,2*half)
  const roll=Math.atan2(right-left,2*side)
  transform.position.set(x,y*amp,z)
  transform.rotation.set(pitch*amp,yaw,roll*amp,'YXZ')
  transform.updateMatrix()
  return transform.matrix
}

export class Maritime{
  constructor(scene,light,ground,random){
    const mat=marineMaterial(light)
    this.time=light.u.uTime
    this.wind=new WindFarms(scene,light,ground,random,mat)
    this.towers=this.wind.towers
    this.fleets=fleets.map(([factory,routes],i)=>({
      routes,mesh:instances(scene,factory(),mat,routes.length,['Coastal express','Container ships','Sailing yachts'][i])
    }))
    this.buoys=marks.map((sites,i)=>({
      sites,mesh:instances(scene,mark(i===1),mat,sites.length,i?'Green cones':'Red cans')
    }))
    this.wakes=new Wakes(scene,light,fleets.reduce((n,[,routes])=>n+routes.length,0),
      marks[0].length+marks[1].length+this.towers.length)
    this.pose={}
  }
  update(eye,low){
    const t=this.time.value
    this.wind.update(eye,low,t)
    const foamRange=low?1610:4070
    for(const [x,z] of this.towers)
      if(Math.hypot(x-eye.x,eye.y,z-eye.z)<foamRange)this.wakes.ring(x,z,28.2)
    for(const {sites,mesh} of this.buoys){
      let n=0
      for(const [x,z] of sites){
        const d=Math.hypot(x-eye.x,eye.y,z-eye.z)
        if(d>(low?1830:3330))continue
        mesh.setMatrixAt(n++,floatAt(x,z,.13,t,7.2,eye))
        if(d<foamRange)this.wakes.ring(x,z,15.71)
      }
      visible(mesh,n)
    }
    for(const {routes,mesh} of this.fleets){
      let n=0
      for(const route of routes){
        const {x,z,yaw}=route.pose(t,this.pose)
        const d=Math.hypot(x-eye.x,eye.y,z-eye.z)
        if(d>(low?3860:7380))continue
        mesh.setMatrixAt(n++,floatAt(x,z,yaw,t,route.length,eye))
        if(d<foamRange)this.wakes.add(route,t)
      }
      visible(mesh,n)
    }
    this.wakes.commit()
  }
}
