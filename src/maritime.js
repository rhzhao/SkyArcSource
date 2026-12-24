import * as T from 'three'
import {swellHeight,swellWeight} from './swells.js'
import {tau,marineMaterial,instances,visible} from './offshoreKit.js'
import {navigationMark} from './offshoreMarks.js'
import {tug,trawler,catamaran,survey,outline} from './offshoreWorking.js'
import {ferry,freighter,yacht} from './offshoreVessels.js'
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
  ]],
  [tug,[
    route(-1320,4107,466,98,4.27,.17,32),
    route(-1492,7850,68,414,5.31,.54,32),
    route(1850,7350,95,526,4.79,.69,32),
    route(-2390,5420,125,96,4.21,.827,32),
    route(-70,6280,135,198,4.66,.289,32)
  ]],
  [trawler,[
    route(-2700,4680,247,236,6.43,.751,42.8),
    route(-2330,7812,257,135,5.86,.821,42.8),
    route(2290,10637,468,246,6.47,.586,42.8),
    route(-1060,9928,302,191,5.71,.257,42.8)
  ]],
  [catamaran,[
    route(2014,4470,126,300,12.87,.38,38.4),
    route(930,8765,632,162,11.01,.571,38.4),
    route(-231,4150,468,172,13.23,.426,38.4),
    route(-1447,11108,443,153,10.57,.359,38.4)
  ]],
  [survey,[
    route(-3110,5970,147,714,6.27,.793,69.2),
    route(2698,8270,109,427,5.63,.57,69.2),
    route(-1548,5326,211,480,6.58,.236,69.2)
  ]]
]
const shipNames=['Coastal express','Container ships','Sailing yachts','Harbour tugs','Stern trawlers','Fast catamarans','Research vessels']

// Paired lateral marks run down the main approach. Outer marks delineate
// the broad shipping channel and the passage to the west of the airfield.
const marks=[
  [[-160,8498],[-284,7930],[-297,7380],[-309,6730],[-284,6090],[-178,5320],[-280,4610],
    [-1990,8790],[-2046,9782],[-1997,10502],[-791,11040],[1300,10665],[1592,9210],[-2081,5870]],
  [[136,8522],[94,7910],[105,7370],[193,6703],[226,6077],[215,5316],[254,4610],
    [-1829,8826],[-1914,9782],[-1775,10502],[-647,11020],[1513,10697],[1660,9032],[-2164,5870]],
  [[-2109,4788],[-1962,8014],[914,8409],[1989,8934],[-2075,6712]],
  [[-1101,7226],[-1586,8598],[-761,5940],[1511,9742],[2453,9940]]
]

// Sample the water at the ends and sides of each vessel; the long hulls
// average out short waves while the narrow marks follow their local slope.
const transform=new T.Object3D()
// All route footprints and marker sites are on the full-depth side of
// the shoal fade. Apply the mesh fade at each probe, not just amidships.
function height(x,z,t,eye){
  const amp=swellWeight(Math.hypot(x-eye.x,z-eye.z))
  return amp>0?amp*swellHeight(x,z,t):0
}
function floatAt(x,z,yaw,t,length,eye){
  const half=length*.347,side=length*.086
  const c=Math.cos(yaw),s=Math.sin(yaw)
  const bow=height(x+s*half,z+c*half,t,eye),stern=height(x-s*half,z-c*half,t,eye)
  const right=height(x+c*side,z-s*side,t,eye),left=height(x-c*side,z+s*side,t,eye)
  const center=height(x,z,t,eye)
  const y=(center*2+bow+stern+right+left)/6
  const pitch=Math.atan2(stern-bow,2*half)
  const roll=Math.atan2(right-left,2*side)
  transform.position.set(x,y,z)
  transform.rotation.set(pitch,yaw,roll,'YXZ')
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
      routes,mesh:instances(scene,factory(true),mat,routes.length,shipNames[i]),
      middle:instances(scene,factory(false),mat,routes.length,shipNames[i]+' mid range'),
      far:instances(scene,outline(i,routes[0].length),mat,routes.length,shipNames[i]+' horizon')
    }))
    this.buoys=marks.map((sites,i)=>({
      sites,mesh:instances(scene,navigationMark(i,true),mat,sites.length,['Red cans','Green cones','Cardinal marks','Special marks'][i]),
      far:instances(scene,navigationMark(i,false),mat,sites.length,'Channel marks')
    }))
    this.wakes=new Wakes(scene,light,fleets.reduce((n,[,routes])=>n+routes.length,0),
      marks.reduce((n,sites)=>n+sites.length,this.towers.length))
    this.pose={}
  }
  update(eye,low){
    const t=this.time.value
    this.wind.update(eye,low,t)
    const foamRange=low?1610:4070
    for(const [x,z] of this.towers)
      if(Math.hypot(x-eye.x,eye.y,z-eye.z)<foamRange)this.wakes.ring(x,z,28.2)
    for(const {sites,mesh,far} of this.buoys){
      let n=0,horizon=0
      for(const [x,z] of sites){
        const d=Math.hypot(x-eye.x,eye.y,z-eye.z)
        if(d>(low?1830:3330))continue
        const pose=floatAt(x,z,.13,t,7.2,eye)
        if(d<(low?115:240))mesh.setMatrixAt(n++,pose)
        else far.setMatrixAt(horizon++,pose)
        if(d<foamRange)this.wakes.ring(x,z,15.71)
      }
      visible(mesh,n);visible(far,horizon)
    }
    for(const {routes,mesh,middle,far} of this.fleets){
      let n=0,mid=0,horizon=0
      for(const route of routes){
        const {x,z,yaw}=route.pose(t,this.pose)
        const d=Math.hypot(x-eye.x,eye.y,z-eye.z)
        if(d>(low?3860:7380))continue
        const pose=floatAt(x,z,yaw,t,route.length,eye)
        const near=(low ? .59 : 1)*(151+route.length*1.58)
        if(d<near)mesh.setMatrixAt(n++,pose)
        else if(d<near*4.39)middle.setMatrixAt(mid++,pose)
        else far.setMatrixAt(horizon++,pose)
        if(d<Math.min(foamRange,850+route.length*17))this.wakes.add(route,t)
      }
      visible(mesh,n);visible(middle,mid);visible(far,horizon)
    }
    this.wakes.commit()
  }
}
