import {bayRoutes,fairGrade} from './bayRoad.js'
import {CatmullRomCurve3,Vector3} from 'three'

function strandRoutes(add,wharf){
  const street=(name,rank,path)=>add(name,rank,path,{strand:true,coastal:true})
  const access=street('Dune descent',1,[closest(wharf,1740,-753),[1620,-638],[1535,-560],[1457,-419],[1458,-305]])
  const ring=street('Shell promenade',1,[access.at(-1),[1491,-197],[1593,-139],[1705,-121],[1829,-146],[1963,-78],
    [2045,2],[2026,72],[1914,79],[1780,60],[1621,115],[1490,198],[1365,202],[1280,129],
    [1243,5],[1188,-136],[1124,-242],[1180,-306],[1329,-337],access.at(-1)])
  const c=(x,z)=>closest(ring,x,z)
  const diagonal=street('Orchard avenue',1,[c(1160,-185),[1276,-162],[1405,-96],[1463,5],[1541,73],c(1621,115)])
  const d=(x,z)=>closest(diagonal,x,z)
  street('Cliff market',0,[c(1300,-336),[1308,-253],d(1276,-162)])
  street('Citrus passage',0,[d(1405,-96),[1465,-137],c(1520,-182)])
  street('Bathhouse court',0,[c(1243,5),[1330,18],d(1463,5)])
  street('Promenade steps',0,[d(1541,73),[1457,108],c(1365,202)])
  street('Sailmakers',0,[c(1829,-146),[1877,-33],[1854,35],c(1780,60)])
  street('Arcade',0,[d(1463,5),[1559,-44],c(1593,-139)])
  street('Hill gardens',0,[closest(access,1535,-560),[1646,-470],[1709,-385],[1717,-260],c(1705,-121)])
}
// The three ends of the existing sea crossing, surveyed in world metres.
const landings=new Map([[-4190,1752.184],[-2960,1430.874],[-1840,1657.868]])
export function westernAccess(z){return {x:landings.get(z),z,y:22.315}}
export const dist=(a,b)=>Math.hypot(b.x-a.x,b.z-a.z)
export function closest(path,x,z){
  let best=Infinity,p
  for(const q of path){
    const d=(x-q.x)**2+(z-q.z)**2
    if(d<best){best=d;p=q}
  }
  return p
}
export function curve(controls,spacing=7,divisions=40){
  const spline=new CatmullRomCurve3(controls.map(p=>new Vector3(p.x??p[0],0,p.z??p[1])))
  spline.arcLengthDivisions=controls.length*divisions
  return spline.getSpacedPoints(Math.ceil(spline.getLength()/spacing)).map(p=>({x:p.x,z:p.z}))
}
function station(path){
  let along=0
  for(let i=0;i<path.length;i++){
    const p=path[i],a=path[i-1]||p,b=path[i+1]||p
    const l=dist(a,b)||1
    p.nx=(b.z-a.z)/l;p.nz=(a.x-b.x)/l
    p.yaw=Math.atan2(-p.nz,p.nx)
    p.d=along+=dist(a,p);p.index=i
  }
  return path
}
export function offset(p,t){return {x:p.x+t*p.nx,z:p.z+t*p.nz}}
export function district(x,z){
  // Several independent centres, separated by the river, public greens
  // and the narrow saddle between the port and the southern fishing town.
  if(z> -1060||z< -4890)return 'town'
  if(x>3420&&z> -4230&&z< -1830)return 'hills'
  if(Math.hypot((x-2200)/660,(z+3030)/620)<1)return 'centre'
  if(Math.hypot((x-2980)/490,(z+3670)/510)<1)return 'station'
  if(z> -2060||z< -4090||x<1670||x>3230)return 'suburb'
  return 'mixed'
}

// A horizontal search finds the foot of the escarpment. The contour is
// sampled from the *same* triangle surface that the aircraft sees.
function escarpment(ground,z,y){
  let x=2480
  while(x<4080&&ground(x,z)<y)x+=8
  for(let l=4;l>.24;l/=2)x+=ground(x,z)>y?-l:l
  return x
}
function seafront(ground,x){
  let z=-260
  while(z> -1000&&ground(x,z)<31)z-=6
  return z-47
}
function grade(path,ground,half,raise=0){
  for(const p of path){
    let h=0
    for(const a of [-1,-.5,0,.5,1]){
      const q=offset(p,a*half)
      h=Math.max(h,ground(q.x,q.z))
    }
    p.y=h+.66+raise
  }
  // Smooth uphill approaches without cutting down into the terrain.
  for(let pass=0;pass<2;pass++){
    path.reverse()
    for(let i=1;i<path.length;i++)path[i].y=Math.max(path[i].y,path[i-1].y-.104*dist(path[i-1],path[i]))
  }
  for(let k=0;k<4;k++){
    let h=path[0].y
    for(let i=1;i<path.length-1;i++){
      const a=path[i],b=a.y
      a.y=Math.max(b,(h+2*b+path[i+1].y)*.25)
      h=b
    }
  }
}
const widths=[8.8,13,19.6]
export function plan(ground,random){
  const routes=[],r=random(30871)
  function add(name,rank,controls,options={}){
    // Long unequal control spans need a finer arc-length lookup so the
    // traffic tick advances by nearly equal metres through a tight bend.
    const path=station(options.samples||curve(controls,7,options.dedicated||options.strand?224:40))
    const width=options.width??widths[rank]
    grade(path,ground,width*.5+3.3)
    const road={name,rank,width,path,length:path.at(-1).d,junctions:[],...options}
    if(options.bridge)for(const p of path){
      const t=p.d/road.length
      p.y+=3.3*Math.sin(Math.PI*t)**2
    }
    routes.push(road)
    return path
  }
  const point=(path,t)=>path[Math.round(t*(path.length-1))]
  const at=(path,x,z)=>closest(path,x,z)
  // Long river reach between an old mill pond and a mountain intake.
  const river=station(curve([[1440,-2480],[1590,-2460],[1790,-2525],[2040,-2490],
    [2300,-2382],[2540,-2368],[2800,-2470],[2960,-2640],[3175,-2710],
    [3440,-2660],[3682,-2780]],6))
  for(const p of river){
    p.half=24+9*Math.cos(p.d/162)+10*Math.sin(p.d/253)**2+29*Math.exp(-((p.d-220)**2)/32000)
    p.y=22.31
  }
  const bank=side=>river.filter((p,i)=>i>8&&i<river.length-9&&i%8===0)
    .map(p=>offset(p,side*(p.half+47+12*Math.sin(p.d/159+side))))
  const north=add('Mill Quay',2,bank(1)),south=add('Garden Quay',1,bank(-1))
  const bridges=[]
  for(const t of [.145,.387,.625,.866]){
    const p=point(river,t)
    const a=offset(p,p.half+49),b=offset(p,-p.half-49)
    const u=at(north,a.x,a.z),v=at(south,b.x,b.z)
    bridges.push([u,v])
    add('Canal bridge '+bridges.length,t===.387?2:1,[u,p,v],{bridge:true})
  }
  const [west,central,park,east]=bridges
  const A=westernAccess(-4190),B=westernAccess(-2960),C=westernAccess(-1840)
  const coast=add('Foundry shore',2,[A,[1725,-3910],[1535,-3685],[1465,-3350],B,[1492,-2730],north[0]])
  const pier=add('Sports basin',1,[south[0],[1518,-2160],C,[1870,-1680],[2200,-1660],[2410,-1570]])
  const ridge=add('Mountain foot',2,Array.from({length:17},(_,i)=>{
    const z=-4560+i*176
    return [escarpment(ground,z,23)-90-64*(1+Math.cos(i*.84)),z]
  }))
  for(const p of ridge)if(Math.abs(p.z+2760)<105)
    p.y+=3*(.5+.5*Math.cos((p.z+2760)*Math.PI/105))
  const pass=add('Cypress terrace',1,Array.from({length:17},(_,i)=>{
    const z=-4320+i*144
    return [escarpment(ground,z,32)-14,z]
  }),{hillside:true})
  const port=add('Cape road',2,[A,[1900,-4370],[2230,-4430],[2515,-4620],[2750,-4690],[3010,-4655],ridge[0]])
  const southEnd=add('Orchard',1,[ridge.at(-1),[3060,-1455],[2650,-1480],pier.at(-1)])
  const old=add('Exchange',2,[B,[1750,-3005],[1960,-3170],[2285,-3210],[2550,-3095],[2860,-3120],
    [3180,-3300],at(ridge,3600,-3220)])
  const stationRd=add('Railway crescent',2,[at(coast,1660,-3810),[1890,-3900],[2110,-3825],[2320,-3650],
    [2600,-3590],[2835,-3720],[3060,-3810],[3260,-3730],at(ridge,3450,-3730)])
  const spine=add('Cathedral rise',2,[central[0],[2212,-2655],[2190,-2850],[2250,-3050],
    at(old,2280,-3210),[2260,-3440],at(stationRd,2200,-3760),[2110,-4130],at(port,2150,-4440)])
  const mill=add('Fish market',1,[west[0],[1760,-2830],at(old,1730,-3000),[1690,-3275],
    [1825,-3560],at(stationRd,1970,-3880),[1910,-4090],A])
  const hill=add('Botanic walk',2,[park[0],[2720,-2760],[2640,-2960],at(old,2650,-3100),at(stationRd,2600,-3590),
    [2500,-3960],[2595,-4320],at(port,2540,-4630)])
  const freight=add('East link',1,[east[0],[3320,-3020],[3160,-3280],[3175,-3465],at(stationRd,3120,-3800),
    [2970,-4080],at(port,2940,-4680)])
  const upper=add('University',1,[at(port,1890,-4370),[2130,-4200],[2380,-4140],[2690,-4200],[2880,-4110],
    [3080,-4165],at(ridge,3300,-4280)])
  const gate=add('Twin towers',1,[at(mill,1770,-2750),[1960,-2720],[2140,-2680],[2375,-2695],[2555,-2785],at(hill,2690,-2850)])
  const theatre=add('Theatre',1,[at(mill,1780,-3060),[2000,-2980],[2230,-3010],[2415,-2950],at(hill,2640,-2940)])
  const court=add('Grand arcade',1,[at(mill,1730,-3400),[1970,-3440],[2110,-3380],[2380,-3440],at(hill,2620,-3410)])
  const terrace=add('Tea gardens',1,[at(north,3050,-2760),[3020,-2940],[2930,-3200],[2900,-3460],at(stationRd,3000,-3800)])
  const quay=add('Museum mile',2,[C,[1920,-1990],[2180,-1990],[2390,-1900],[2550,-1915],
    [2750,-2065],[2990,-2085],[3270,-2020],at(ridge,3575,-2130)])
  const lower=add('Floodplain',1,[park[1],[2920,-2230],[3130,-2290],[3360,-2420],at(ridge,3620,-2400)])
  const inland=add('South ridge',2,[central[1],[2290,-2100],at(quay,2375,-1890),pier.at(-1),[2340,-1320],[2160,-1170],
    [2120,-965],[2250,-800],[2390,-680]])
  const blossom=add('Cider mill',1,[east[1],[3240,-2320],at(quay,3140,-2040),[3070,-1840],[2890,-1670],at(southEnd,2720,-1480)])
  // Independent roads for the port's older neighbourhoods. Endpoints
  // are picked on the actual parent paths, not on a parcel lattice.
  const link=(a,x,z,b,u,v,...knots)=>add('Mews '+routes.length,0,[at(a,x,z),...knots,at(b,u,v)])
  link(coast,1530,-3630,court,1930,-3420,[1610,-3500],[1710,-3470])
  link(coast,1430,-3150,mill,1740,-2920,[1537,-3040])
  link(coast,1460,-2870,mill,1770,-2750,[1540,-2790],[1690,-2790])
  link(theatre,1975,-2980,gate,1900,-2730,[1917,-2860])
  link(gate,2440,-2700,old,2500,-3120,[2460,-2890])
  link(north,2050,-2580,gate,2010,-2700,[2000,-2640])
  link(north,2400,-2470,gate,2560,-2780,[2480,-2590])
  link(old,1960,-3170,stationRd,1980,-3890,[1960,-3420],[2100,-3640])
  link(old,2440,-3150,stationRd,2410,-3610,[2480,-3280],[2420,-3460])
  link(court,1790,-3410,spine,2240,-3650,[1910,-3630],[2050,-3700])
  link(upper,2350,-4140,stationRd,2420,-3620,[2350,-3970],[2480,-3820])
  link(upper,2800,-4150,stationRd,2740,-3640,[2790,-3890])
  link(stationRd,2820,-3720,old,2770,-3090,[2750,-3460])
  link(hill,2650,-3330,freight,3160,-3380,[2820,-3400],[2990,-3390])
  link(freight,3160,-3450,ridge,3500,-3530,[3310,-3385])
  link(terrace,3010,-2950,ridge,3550,-3100,[3250,-2910],[3450,-2930])
  link(terrace,3030,-2780,hill,2720,-2920,[2900,-2910])
  link(upper,2310,-4140,port,2500,-4600,[2270,-4290],[2420,-4410])
  link(upper,2800,-4160,port,2740,-4680,[2700,-4410])
  link(upper,2970,-4110,stationRd,3230,-3720,[3210,-3970])
  link(pier,1580,-1940,south,1780,-2440,[1650,-2150],[1830,-2240])
  link(pier,1880,-1690,quay,2010,-2000,[2070,-1820])
  link(quay,2130,-1990,south,2070,-2400,[2070,-2110],[2110,-2260])
  link(quay,2700,-2030,south,2620,-2320,[2510,-2120])
  link(quay,2830,-2080,southEnd,2900,-1480,[2760,-1800])
  link(quay,2210,-1970,pier,2330,-1610,[2190,-1800])
  link(south,3030,-2570,lower,3120,-2280,[3040,-2450])
  link(lower,3270,-2370,pass,3680,-2190,[3460,-2260])
  link(blossom,3070,-1830,southEnd,3140,-1490,[3230,-1680])
  link(pass,3450,-4320,ridge,3220,-4500,[3290,-4290])
  link(pass,3730,-3580,ridge,3550,-3710,[3600,-3550])
  link(pass,3780,-2990,ridge,3560,-3150,[3610,-2990])
  link(pass,3690,-2016,ridge,3460,-1900,[3550,-1960])
  // Two satellites have their own local centres, not extensions of downtown.
  const lighthouse=add('Cape village',1,[at(port,2180,-4425),[2080,-4630],[2145,-4830],[2110,-5070],
    [1910,-5160],[1770,-5010],[1820,-4810],[2000,-4680],at(port,1890,-4370)])
  link(lighthouse,1830,-5090,lighthouse,2100,-4850,[1920,-4960])
  const wharf=add('Tidal road',1,Array.from({length:13},(_,i)=>{
    const x=1550+118*i
    return [x,.6*seafront(ground,x)+.4*(x<2040?-810:-608)]
  }),{coastal:true})
  const market=add('South market',0,[wharf[0],[1640,-996],[1860,-1150],[2050,-1100],[2180,-940],
    [2310,-855],[2420,-807],[2520,-695],[2700,-627],at(wharf,2710,-570)])
  link(market,1700,-1070,wharf,1900,-680,[1810,-986],[1840,-847])
  link(market,1920,-1110,wharf,2180,-608,[1950,-940],[2100,-830])
  link(inland,2220,-795,wharf,2270,-562,[2360,-778])
  link(wharf,3020,-520,market,2700,-620,[2900,-608],[2830,-622])
  link(wharf,2490,-580,inland,2420,-1580,[2490,-875],[2550,-1220])
  add('Headland switchbacks',0,[at(market,1650,-970),[1500,-1060],[1570,-1160],
    [1760,-1170],[1840,-1260],[1790,-1340],[1620,-1400],[1560,-1515],[1710,-1575],at(pier,1890,-1680)])
  // Keep the twin towers and both green squares free from infill streets.
  // Infill short crescents only where enough dry land remains. The branch
  // length follows its first encounter with a neighbouring street.
  const buckets=new Map(),key=(x,z)=>Math.floor(x/96)*256+Math.floor(z/96)
  function index(path){
    for(const p of path){
      const k=key(p.x,p.z)
      if(!buckets.has(k))buckets.set(k,[])
      buckets.get(k).push(p)
    }
  }
  index(river)
  for(const a of routes)index(a.path)
  const next=[]
  for(const road of routes){
    if(road.bridge||road.hillside||road.coastal)continue
    for(let i=8;i<road.path.length-7;i+=14+Math.floor(r()*9)){
      next.push({at:road.path[i],sign:r()>.5?1:-1,id:r(),road})
    }
  }
  next.sort((a,b)=>a.id-b.id)
  for(const item of next){
    const {at:p,sign,road}=item,d=district(p.x,p.z)
    const dense=d==='centre'||d==='mixed'||d==='station'
    if(!dense&&r()<.54)continue
    let a=p.yaw+sign*(Math.PI*.35+r()*.84)
    const path=[p],bend=(r()-.5)*.117
    let x=p.x,z=p.z,closed=false,skip=false
    for(let i=1;i<=34;i++){
      a+=bend
      x+=Math.sin(a)*8;z+=Math.cos(a)*8
      if(x<1390||z> -1190||z< -4800||ground(x,z)>22.4)break
      let near,best=Infinity
      const k=key(x,z)
      for(const u of [-256,0,256])for(const v of [-1,0,1]){
        const group=buckets.get(k+u+v)
        if(group)for(const q of group){
          if(q===p||Math.abs(q.d-p.d)<95&&road.path[q.index]===q)continue
          const g=Math.hypot(x-q.x,z-q.z)-(q.half?q.half+35:0)
          if(g<best){best=g;near=q}
        }
      }
      if(best<15){
        if(near.half||i<12||Math.abs(Math.sin(a-near.yaw))<.47)break
        path.push(near);closed=true;break
      }
      if(best<46&&i<10){skip=true;break}
      path.push({x,z})
    }
    if(path.some(q=>Math.abs(q.x-2314)<81&&Math.abs(q.z+2820)<77))continue
    if(path.some(q=>q.x>3610&&Math.abs(q.z+2790)<95))continue
    if(skip||path.length<(dense?13:18)||(!closed&&path.length<20))continue
    if(!closed)path.splice(-5)
    const q=add('Lane '+routes.length,0,path.filter((p,i)=>i%5===0||i===path.length-1),{branch:true,blind:!closed})
    index(q)
  }
  // The downstream flood gates and the head race remain separate
  // from the controls for the two streets along the older quays.
  const inlet=curve([[1360,-2478],[1390,-2481],river[0]],5).slice(0,-1)
  const spring=curve([river.at(-1),[3730,-2794],[3794,-2786],[3820,-2786]],5).slice(1)
  for(const [i,p] of inlet.entries()){
    p.half=34+29*i/inlet.length;p.y=22.31
  }
  for(const [i,p] of spring.entries()){
    p.half=12+(river.at(-1).half-12)*(1-(i+1)/spring.length);p.y=22.31
  }
  for(const p of pass)p.y=Math.max(p.y,29-Math.max(0,Math.abs(p.z+2786)-30)*.095)
  const express=bayRoutes(add,at,wharf,inland,ground)
  strandRoutes(add,wharf)
  for(const r of routes)if(r.dedicated||r.strand)fairGrade(r.path,r.express?.059:.09)
  return {routes,express,river:station([...inlet,...river,...spring])}
}
