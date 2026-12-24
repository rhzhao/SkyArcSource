// Each lookout is tied to one playable departure. Its orbit is centred on
// a world-space subject, and does not move the stored aircraft or flight path.
import {ferryPose} from './maritime.js'
export const lookouts=[
  {name:'临海航站',route:2,eye:[1215,58,6512],target:[1321,38,6415],light:1},
  {name:'港城天际',route:1,eye:[1510,330,-2120],target:[2180,154,-2900],light:1},
  {name:'落日街区',route:1,eye:[2025,195,-2310],target:[2250,93,-2940],light:2},
  {name:'林间山麓',route:4,eye:[3835,220,4010],target:[4130,216,3680],light:1},
  {name:'千层峭壁',route:0,eye:[4350,1700,-6260],target:[4810,1610,-5910],light:1},
  {name:'翡翠群岛',route:9,eye:[-8200,1260,4610],target:[-6550,749,4240],light:1},
  {name:'冰川蓝湖',route:10,eye:[9360,1590,-6630],target:[8920,1264,-7930],light:0},
  {name:'黄昏跑道',route:7,eye:[1158,37,7802],target:[1160,24,7310],light:2},
  {name:'灯塔渔港',route:8,eye:[-1680,102,3905],target:[-1480,34,3760],light:1},
  {name:'金叶山谷',route:4,eye:[3738,210,3054],target:[3767,184,3107],light:1},
  {name:'湖畔木屋',route:9,eye:[-7660,843,4400],target:[-7430,755,4150],light:1},
  {name:'浮冰浅滩',route:10,eye:[8590,1470,-9180],target:[8190,1290,-9540],light:1},
  {name:'金岬沙滩',route:8,eye:[3794,112,1050],target:[3715,11,1285],light:1},
  {name:'海上风场',route:11,eye:[-646,124,8772],target:[-1040,94,8430],light:1},
  {name:'海峡渡轮',route:11,eye:[-148,49,8536],target:[-53,12,8420],light:0,follow:true},
  {name:'镜湾航标',route:8,eye:[-181,8,8512],target:[-158,6,8490],light:1},
  {name:'暮色大道',route:1,eye:[1948,47,-2565],target:[1954,26,-2622],light:2},
  {name:'跑道印迹',route:2,eye:[1186,30,7612],target:[1154,24,7470],light:0},
  {name:'山花草甸',route:4,eye:[3782.7,159.15,2998.3],target:[3789.5,158.17,3007.9],light:1},
  {name:'灯火航站',route:2,eye:[1210,48,6492],target:[1323,39,6470],light:2}
]
const ferry={}
export function compose(camera,orbit,floor,spot,time=0){
  if(spot.follow){
    const {x,z,yaw}=ferryPose(time,ferry),s=Math.sin(yaw),c=Math.cos(yaw)
    spot.eye[0]=x-116*c-95*s;spot.eye[2]=z+116*s-95*c
    spot.target[0]=x;spot.target[2]=z
  }
  const [x,y,z]=spot.target
  const a=spot.eye[0]-x,b=spot.eye[1]-y,c=spot.eye[2]-z
  const distance=Math.hypot(a,b,c)*orbit.distance
  const theta=Math.atan2(a,c)+orbit.angle
  const elevation=Math.max(-.24,Math.min(1.41,Math.atan2(b,Math.hypot(a,c))+orbit.elevation))
  const u=x+distance*Math.sin(theta)*Math.cos(elevation)
  const v=z+distance*Math.cos(theta)*Math.cos(elevation)
  camera.position.set(u,Math.max(floor(u,v)+2.3,y+distance*Math.sin(elevation)),v)
  camera.fov=camera.aspect<.96?68:49
  camera.up.set(0,1,0);camera.lookAt(x,y,z)
}
