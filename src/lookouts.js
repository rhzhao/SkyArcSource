// Each lookout is tied to one playable departure. Its orbit is centred on
// a world-space subject, and does not move the stored aircraft or flight path.
import {ferryPose} from './maritime.js'
export const lookouts=[
  {name:'临海航站',route:2,eye:[1215,58,6512],target:[1321,38,6415],light:1},
  {name:'港城天际',route:1,eye:[1697,330,-1999],target:[2210,154,-2951],light:1},
  {name:'落日街区',route:1,eye:[2004,195,-2424],target:[2289,93,-2965],light:2},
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
  {name:'暮色大道',route:1,eye:[2188,58,-2850],target:[2210,45,-3130],light:2},
  {name:'跑道印迹',route:2,eye:[1186,30,7612],target:[1154,24,7470],light:0},
  {name:'山花草甸',route:4,eye:[3782.7,159.15,2998.3],target:[3789.5,158.17,3007.9],light:1},
  {name:'灯火航站',route:2,eye:[1210,48,6492],target:[1323,39,6470],light:2},
  {name:'环城河湾',route:1,eye:[2600,2590,-920],target:[2500,0,-3000],light:1},
  {name:'双塔海桥',route:13,eye:[286,182,-2060],target:[666,44,-2390],light:0},
  {name:'西岸机坪',route:2,eye:[1074,63,6328],target:[990,31,6238],light:1},
  {name:'雪松林径',route:4,eye:[4381,360,3782],target:[4370,353,3793],light:1},
  {name:'山谷蒸轮',route:9,eye:[-7526,774,4398],target:[-7493,747,4230],light:1},
  {name:'冰湖观测站',route:10,eye:[8382,1400,-9634],target:[8241,1336,-9870],light:1},
  {name:'冰川缆车',route:10,eye:[8580,1436,-7485],target:[8400,1370,-7120],light:0},
  {name:'近岸拖轮',route:8,eye:[-1015,19,4149],target:[-988,5,4176],light:1},
  {name:'林海山脊',route:4,eye:[4250,660,4600],target:[4890,585,3850],light:1},
  {name:'浪尖浮标',route:8,eye:[-210,13,8543],target:[-104,4,8419],light:0},
  {name:'晨光湖面',route:9,eye:[-7400,744,4550],target:[-7650,734,4400],light:0},
  {name:'入海船闸',route:13,eye:[977,146,-2383],target:[1440,10,-2510],light:1},
  {name:'沿岸小镇',route:1,eye:[1713,330,-141],target:[2130,31,-763],light:1},
  {name:'滨河夜路',route:1,eye:[2298,53,-2401],target:[2600,23,-2380],light:2},
  {name:'河湾都会',route:1,eye:[1525,516,-2000],target:[2400,22,-2930],light:1},
  {name:'航站迎宾道',route:14,eye:[1524,101,6546],target:[1428,34,6285],light:1},
  {name:'棕榈度假岛',route:14,eye:[2040,339,3970],target:[2680,19,3480],light:1},
  {name:'海湾斜拉桥',route:14,eye:[1980,146,1240],target:[2350,86,780],light:0},
  {name:'白帆港',route:14,eye:[3285,232,544],target:[3010,23,-45],light:1},
  {name:'大学花园',route:1,eye:[2679,114,-1704],target:[2610,38,-1830],light:1},
  {name:'长涌浪',route:8,eye:[-202,21,8533],target:[-77,5,8409],light:1},
  {name:'彩釉商街',route:14,eye:[2812,27,39],target:[2855,22,-19],light:1},
  {name:'暮色码头',route:14,eye:[3096,48,292],target:[3082,19,-55],light:2},
  {name:'海角新城',route:1,eye:[1140,410,852],target:[1610,20,-35],light:1},
  {name:'海岸摩天轮',route:1,eye:[1349,81,372],target:[1432,46,236],light:2},
  {name:'海角乐园',route:1,eye:[1807,106,93],target:[1707,27,-23],light:1},
  {name:'露台与水乐园',route:1,eye:[1422,85,19],target:[1351,24,98],light:1},
  {name:'柑橘巷',route:1,eye:[1462,33,-278],target:[1452,25,-226],light:1},
  {name:'流金沙滩',route:1,eye:[1270,19,432],target:[1386,12,330],light:1},
  {name:'黑礁浪花',route:8,eye:[3614,10,1426],target:[3649,4,1397],light:1},
  {name:'远海风纹',route:15,eye:[-628,684,9190],target:[-210,5,8365],light:1},
  {name:'波峰与浪谷',route:15,eye:[-191,3.4,8516],target:[-139,1.8,8506],light:1},
  {name:'风帆海湾',route:1,eye:[1677,175,646],target:[1509,17,321],light:1},
  {name:'潮汐市集',route:1,eye:[1509,11.4,378],target:[1507,17.5,323],light:1},
  {name:'贝壳音乐台',route:1,eye:[1462,32,395],target:[1507,13,454],light:1},
  {name:'栈桥灯火',route:1,eye:[1568,5.2,429],target:[1502,7,400],light:2},
  {name:'鲛石潟湖',route:1,eye:[1889,89,431],target:[1852,3,284],light:1},
  {name:'琥珀街窗景',route:1,eye:[2166,61,-3020],target:[2245,65,-3034],light:1}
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
