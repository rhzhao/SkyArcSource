import * as T from 'three'
import {westFleet} from './apronWest.js'
import {supportFleet} from './apronSupport.js'
import {prepareArchitecture,frameSpan,structures} from './apronStructures.js'
import {fittings} from './apronFittings.js'
import {Modules} from './apronModules.js'
import {Kit,tau,white,alum,steel,frame,navy,glass,ink,gold,red,aqua} from './apronKit.js'
import {flyingClub} from './apronClub.js'
import {signs} from './apronSigns.js'
import {surface,fieldLights} from './apronSurface.js'
import {aircraft,jetway,vehicle,beltLoader} from './apronFleet.js'

// The two concourses share a service road, a band of high clerestory
// windows and gate spacing, but have different long-span roof systems.
function terminal(main,fine,south){
  const b=main.box,m=fine.box
  const start=south?6290:5775,span=south?360:320,mid=start+span/2
  const height=south?19:15,top=24+height
  const trim=south?aqua:gold,clad=south?alum:[.75,.73,.67]
  b(1372,27.8,mid,74,7.55,span,clad)
  b(1372,31.36,mid,77.5,.87,span+2,frame)
  b(1372,31.95,mid,78,.42,span+2.2,white)
  b(1371,(top+32)/2,mid,70,top-32,span,glass)
  for(let j=0;j<span;j+=8){
    const z=start+4+j
    m(1335.73,top*.5+15.9,z,.71,top-31.6,.26,alum)
    m(1406.25,top*.5+15.9,z,.71,top-31.6,.26,frame)
    for(const dir of [-1,1])for(const side of [-1,1]){
      main.modules.place('glassFin',side===1?1406.68:1335.16,32.48,z+dir*2,240,side===1?0:Math.PI,
        [1,south?1.56:1.02,1])
    }
    for(const side of [-1,1]){
      const fx=side===1?1406.61:1335.33
      // Exterior sun shades over the two-storey departure lounge.
      for(let k=0;k<(south?4:2);k++){
        const h=top-.91-k*.81
        m(fx+side*.41,h,z,1.46,.092,7.74,alum,0,-side*.23)
      }
      for(const dz of [-2,2])m(fx,top-2.41,z+dz,.42,4.81,.14,steel)
    }
    if(j%24===0){
      b(1334.7,27.61,z,1,5.97,6.36,frame)
      for(let h=0;h<3;h++)m(1334.1,26+h*1.46,z,.32,.13,6.26,steel)
    }
  }
  for(const h of [33.7,top-2.18])m(1335.6,h,mid,1.2,.23,span,white)
  b(1335.7,32.83,mid,1,.77,span,trim)
  // Sweep the canopy across the hall, closing the front, ends and soffit.
  // The blue panels above the central ridge are the atrium skylights.
  const rows=south?48:16
  const columns=south?[1320,1333,1350,1362,1369,1378,1398,1414]:[1325,1342,1358,1373,1386,1395,1413]
  function pt(i,j,offset=0){
    const t=j/rows,z=start+t*span,x=columns[i]
    const crest=south?Math.sin(t*Math.PI)**2:0
    const ripple=south?(.5-.5*Math.cos(4*t*tau)):j%2
    const overhang=south&&i===0?7*crest+4*ripple:0
    const vault=south?[2.7,0,2.1,5.3,6,5.35,1.4,.7][i]:[.6,1,5.5,5.6,4.4,1.8,.2][i]
    return [x-overhang,top+1.9+vault+crest*5.6+ripple*(south?5.9:7.7)+offset,z]
  }
  for(let j=0;j<rows;j++){
    const a=pt(0,j),r=pt(0,j+1)
    for(let i=0;i<columns.length-1;i++){
      const l=pt(i,j),n=pt(i,j+1),u=pt(i+1,j+1),v=pt(i+1,j)
      const skylight=south?(i===3||i===4):i===2
      const color=skylight?[.07,.265,.36]:south?white:j%2===0?clad:alum
      main.panel(l,n,u,v,color)
      main.panel(pt(i,j,-1),pt(i+1,j,-1),pt(i+1,j+1,-1),pt(i,j+1,-1),steel)
      if(j===0||j===rows-1){
        const end=j===0?0:rows,cap=pt(i,end),q=pt(i+1,end)
        main.panel(cap,q,[q[0],top-1,q[2]],[cap[0],top-1,cap[2]],clad)
      }
      if(!south||j%2===0)fine.beam(pt(i,j,.19),pt(i+1,j,.19),.36,.39,skylight?white:alum)
      if(skylight){
        fine.beam(pt(i,j,.15),pt(i,j+1,.15),.47,.41,white)
        const lerp=(a,b,t,h)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t+h,a[2]+(b[2]-a[2])*t]
        for(const f of [.33,.67]){
          fine.beam(lerp(l,v,f,.12),lerp(n,u,f,.12),.23,.18,steel)
          fine.beam(lerp(l,n,f,.11),lerp(v,u,f,.11),.18,.22,alum)
        }
      }
    }
    main.beam([a[0],a[1]-.48,a[2]],[r[0],r[1]-.48,r[2]],1.26,.84,white)
    main.beam(pt(0,j,-1.19),pt(0,j+1,-1.19),.36,.83,trim)
    frameSpan(main.modules,pt(1,j,-1.12),pt(1,j+1,-1.12))
    frameSpan(main.modules,pt(columns.length-1,j,-1.12),pt(columns.length-1,j+1,-1.12))
    // An open Warren truss is suspended just behind the canopy fascia.
    const chord=(t,dy)=>[a[0]+(r[0]-a[0])*t+1.09,a[1]+(r[1]-a[1])*t+dy,a[2]+(r[2]-a[2])*t]
    fine.beam(chord(0,-2.28),chord(1,-2.28),.23,.27,alum)
    const n=south?4:8
    for(let k=0;k<n;k++)fine.beam(chord(k/n,k%2?-.78:-2.28),chord((k+1)/n,k%2?-2.28:-.78),.21,.22,white)
    for(const [i,x] of [[1,1336.3],[columns.length-1,1405.7]]){
      const h=pt(i,j)[1]-.62,k=pt(i,j+1)[1]-.62
      main.panel([x,top,a[2]],[x,top,r[2]],[x,k,r[2]],[x,h,a[2]],glass)
      fine.beam([x-.28,top,a[2]],[x-.28,h,a[2]],.44,.44,white)
      if(i!==1)main.beam(pt(i,j,-.51),pt(i,j+1,-.51),1.3,.66,white)
    }
    // V-shaped raking columns support the projecting eaves.
    const every=south?3:1
    if(j%every===0){
      const z=a[2]+every*span/(rows*2)
      const root=[1332,30.9,z]
      main.beam([1332,24.06,z],root,1.23,1.23,frame)
      for(const k of [j,j+every])main.beam(root,pt(0,k,-.89),.91,1.01,white)
      fine.beam(root,pt(1,j,-1),.57,.59,steel)
    }
  }
  for(let j=0;j<4;j++){
    const id=south?4+j:j,z=start+(j+.5)*span/4
    const [s,style]=[[.78,'prop'],[1,'jet'],[.87,'regional'],[1.12,'jet'],
      [1.09,'jet'],[1.23,'jet'],[.77,'prop'],[.9,'regional']][id]
    aircraft(main,fine,1315,z,s,id,style)
    jetway(main,fine,z,s,id)
    if(id!==1&&id!==6)beltLoader(fine,z,s)
    vehicle(fine,1303,z+19,j%2?'fuel':'catering')
    vehicle(fine,1312,z+11,'tug',j%2?gold:white)
    vehicle(fine,1322,z-24,j===2?'bus':'catering',j===2?aqua:white)
    for(let l=0;l<4;l++){
      const pz=z+20+l*2.6
      fine.box(1293,24.69,pz,2.21,1.37,2.42,l===2?gold:alum)
      fine.box(1293,25.37,pz,2.25,.12,2.48,frame)
    }
  }
}

function controlTower(main,fine){
  const x=1297,z=6204,b=main.box,m=fine.box
  b(x,27.31,z,45,6.58,40,steel)
  b(x,32.9,z,43,5.2,39,glass)
  b(x,35.47,z,47,1.21,42,white)
  b(x,36.29,z,43.8,.65,39,frame)
  // Tapering shaft, flared corbel, outdoor gallery and tilted cab glazing.
  main.lathe('y',x,0,z,[[35,12.1],[42,9.7],[79,6.42],[83,8.6],[89,15.25],
    [91,15.5],[92,18.8],[93,18.8],[93.2,13.8],[100.9,16.91],[101.3,18.89],
    [102.51,18.89],[104.2,11.67],[104.25,0]],
    [alum,white,steel,white,frame,alum,white,steel,glass,frame,white,alum,steel],24)
  for(let i=0;i<24;i++){
    const a=i*tau/24,s=Math.sin(a),c=Math.cos(a)
    const point=(h,r)=>[x+r*s,h,z+r*c]
    fine.beam(point(93,13.8),point(101,17.04),.39,.37,alum)
    fine.beam(point(93,18.3),point(94.65,18.3),.16,.16,frame)
    const rail=(h,r,w,c)=>fine.beam(point(h,r),[x+r*Math.sin(a+tau/24),h,z+r*Math.cos(a+tau/24)],w,w,c)
    rail(94.6,18.3,.17,frame)
    rail(93.82,18.3,.11,steel)
    rail(99.4,16.47,.18,alum)
    // Checkerboard fascia and sector lights identify the gallery in haze.
    for(let j=0;j<2;j++)rail(101.59+j*.61,18.94,.62,(i+j)%2?red:white)
    if(i%4===0){
      fine.drum(...point(102.93,17.69),.42,.88,frame,8)
      fine.drum(...point(103.64,17.69),.34,.62,red,8)
    }
    if(i%3===0){
      main.beam(point(36,11.9),point(80,6.4),.82,1.7,steel)
      fine.beam(point(80,6.4),point(89,15.42),.71,.73,frame)
    }
  }
  // Ventilation grilles, sunshades and an access canopy at the tower base.
  for(const side of [-1,1]){
    for(let j=-4;j<=4;j++){
      m(x+side*21.58,32.82,z+4.24*j,.52,5.47,.25,frame)
      m(x+4.67*j,32.82,z+side*19.62,.28,5.47,.49,frame)
    }
    for(let j=0;j<6;j++)m(x-22.64,26.32+j*.48,z+side*11,.47,.22,11.6,frame,0,-.31)
    m(x-24.6,26.32,z+side*4.18,.37,4.56,.37,white)
    m(x-22.64,26.16,z+side*1.72,.54,4.17,3.28,glass)
  }
  m(x-23.87,28.68,z,5.66,.55,9.6,white)
  b(x-7.68,58,z,3.89,44,4.63,navy,0,-.084)
  b(x-9.64,58,z,1.05,44,.77,gold,0,-.084)
  for(let i=0;i<8;i++)m(x-10.83+i*.45,40+i*5.2,z,.47,.27,4.98,white)
  main.drum(x,105.67,z,5.36,3.15,frame)
  for(let j=0;j<9;j++)b(x,108+j*1.92,z,1.08,1.93,1.08,j%2===0?red:white)
  for(let i=0;i<4;i++){
    if(i===0)m(x+7,108,z+.31,.34,10,.39,frame)
    m(x,109.2+3.87*i,z,.32,.29,5.59,red)
    const pz=z+10+i*2.77
    m(1280,37.09,pz,6.1,1.68,2.28,alum)
  }
  // Weather station with a geodesic-looking segmented radome.
  b(1366,29.8,6210,54,11.6,62,white)
  b(1365,32,6210,55,3.4,63,glass)
  b(1366,36.1,6210,57,1.13,64,steel)
  main.drum(1366,43,6208,8.18,13.8,frame)
  const arc=[]
  for(let i=-5;i<=8;i++){
    const a=i*Math.PI/16
    arc.push([11.45*Math.sin(a),11.45*Math.cos(a)])
  }
  main.lathe('y',1366,56,6208,arc,white,20)
  for(let j=0;j<9;j++){
    m(1350,37.54,6187+5.34*j,13,.5,4.52,navy,0,-.12)
    m(1383,37.54,6187+5.34*j,13,.5,4.52,navy,0,-.12)
  }
  vehicle(fine,1312,6235,'bus',aqua)
  vehicle(fine,1293,6243,'tug',gold)
}

// Arch-roof MRO bay and fire station with individual roll-up doors.
function maintenance(main,fine){
  const b=main.box,m=fine.box
  const z=5470
  b(1398,36,z,12,24,142,steel)
  for(const s of [-1,1]){
    b(1355,36,z+s*67,98,24,8,alum)
    b(1355,40,z+s*71,94,4,1,glass)
    b(1305,36,z+s*59,5.3,24,9,navy)
  }
  const point=(x,t,off=0)=>[x,47.7+18.4*Math.cos(t*Math.PI/2)+off,z+72*t]
  for(let j=-12;j<12;j++){
    const p=j/12,q=(j+1)/12
    for(let i=0;i<5;i++){
      const x=1300+21.8*i,u=x+21.8
      main.panel(point(x,p),point(x,q),point(u,q),point(u,p),
        j%5===0&&i!==0&&i!==4?glass:white)
      main.panel(point(x,p,-.87),point(u,p,-.87),point(u,q,-.87),point(x,q,-.87),steel)
      if(j%2===0)fine.beam(point(x,p,.14),point(u,p,.14),.33,.35,alum)
    }
    const t=point(1305,p),r=point(1305,q)
    for(const x of [1305,1404]){
      const c=[x,t[1],t[2]],d=[x,r[1],r[2]]
      main.panel(c,[x,47.55,t[2]],[x,47.55,r[2]],d,j%6===0?alum:glass)
      fine.beam(c,[x,47.35,t[2]],.24,.57,steel)
    }
    main.beam(point(1300,p),point(1300,q),1.68,1.62,white)
  }
  b(1304,47.22,z,6.6,3.25,144,navy)
  b(1300.53,46.37,z,.48,.66,142,gold)
  for(let j=0;j<10;j++){
    if(j>=3&&j<=6)continue
    const pz=z+11.05*(j-4.5)
    b(1306,34.81,pz,2.15,21.6,10.82,j%2?white:alum)
    b(1304.68,40,pz,.6,3.94,10.44,glass)
    m(1304.4,40,pz,.48,4.21,.43,white)
    m(1304.52,26,pz,.52,1.88,10.41,navy)
  }
  for(const s of [-1,1])for(let j=0;j<5;j++){
    const pz=z+s*65.3
    fine.beam([1313+16*j,26,pz],[1329+16*j,46,pz],1.22,1.21,frame)
    fine.beam([1329+16*j,26,pz],[1313+16*j,46,pz],1.22,1.21,frame)
  }
  aircraft(main,fine,1335,z,1.1,2)
  vehicle(fine,1284,z-32,'fuel');vehicle(fine,1292,z+35,'tug',gold)
  // A stepped fire station with observation windows, bay awnings and trucks.
  b(1356,31.1,6912,86,14.2,89,red)
  b(1356,38.57,6912,89,1.65,92,white)
  b(1376,42.66,6910,42,7.05,64,glass)
  b(1376,46.5,6910,46,.94,68,frame)
  for(let i=0;i<6;i++){
    const pz=6878+i*13.5
    b(1312.17,29.71,pz,1.71,11.39,11.87,i%2?frame:ink)
    b(1311.57,36,pz,5.71,.65,12,alum)
    if(i%2){
      for(let k=0;k<9;k++)m(1311.16,25+k*1.09,pz,.46,.94,11.47,k===6?glass:white)
    }else vehicle(fine,1302,pz,'rescue',red)
  }
  for(let j=-2;j<=2;j++)m(1368+4*j,47.56,6910,3.39,1.43,42,navy)
}

function freight(main,fine,r){
  const b=main.box,m=fine.box
  // Tank yard with fire walls, manifold, access ladders and fill hatches.
  for(let i=0;i<4;i++){
    const x=1331+49*(i%2),z=5260+51*Math.floor(i/2)
    main.lathe('y',x,0,z,[[24,18],[25,18],[25.3,16.9],[36,16.9],[38.1,16.9],[42,16.9],[43,17.51],[46,3],[46,0]],
      [steel,frame,white,red,white,alum,white,frame],26)
    for(const d of [-1,1])m(x-17.2,33.72,z+d*.76,.33,19.37,.28,steel)
    for(let j=0;j<16;j++)m(x-17.45,25.1+1.12*j,z,.38,.15,1.61,frame)
    for(let j=0;j<3;j++)m(x-20.41+j,25,z, .63,.73,45, j===1?red:alum)
    fine.drum(x,46.51,z,2.49,1.12,steel)
  }
  b(1356,25.05,5235,106,2,1.15,alum)
  b(1356,25.05,5336,106,2,1.15,alum)
  b(1304,25.05,5285,1.15,2,102,alum)
  // Daylight sawtooth roof, loading docks and stacked freight containers.
  b(1368,31,5657,74,14,161,alum)
  for(let j=0;j<8;j++){
    const z=5577+j*20
    main.panel([1328,38,z],[1328,45,z+20],[1409,45,z+20],[1409,38,z],white)
    main.panel([1328,45,z+20],[1328,38,z+20],[1409,38,z+20],[1409,45,z+20],glass)
    for(const x of [1331,1405])main.panel([x,38,z],[x,38,z+20],[x,45,z+20],[x,38.02,z],steel)
    b(1330.1,29,z+10,2,10,14.2,frame)
    b(1328,34,z+10,9.71,1.3,17.22,gold)
    if(j%3)vehicle(fine,1316,z+9,'catering',j%2?white:gold)
    for(let k=0;k<5;k++){
      const x=1275+k*5.62,pz=z+8+r()*3
      if(r()<.22)continue
      const n=1+Math.floor(r()*3)
      for(let l=0;l<n;l++){
        const c=[red,steel,alum,aqua,navy,gold][Math.floor(r()*6)]
        b(x,25.47+2.9*l,pz,3.55,2.82,12.32,c)
        for(const sign of [-1,1])m(x-1.83,25.47+2.9*l,pz+sign*5.71,.21,2.81,.29,steel)
      }
    }
  }
  // Compact regional ramp with two low-rise sheds and independent offices.
  for(let i=0;i<2;i++){
    const z=6717+i*90,c=i?navy:aqua
    b(1364,31.48,z,76,15,76,white)
    b(1325,30.68,z,2.1,13.28,62,steel)
    b(1323.6,33,z,.83,2.82,61.71,glass)
    b(1324,38.55,z,8.2,3.74,81,c)
    b(1364,40.65,z,81,1.12,81,alum)
    for(let j=-3;j<=3;j++){
      m(1323.2,30.55,z+j*9.85,.61,13,.44,white)
      m(1364,41.51,z+j*9.85,58,.72,5.34,glass)
    }
    aircraft(main,fine,1314,z,.76,3+i,i?'regional':'prop')
    vehicle(fine,1311,z+22,'fuel')
  }
}

function fieldFurniture(main,fine,ground){
  const b=fine.box
  for(const side of [-1,1]){
    // Striped windsock. It sits beyond the runway edge even at full extension.
    const x=1061,z=6200+side*1210,y=ground(x,z)
    for(let i=0;i<8;i++)b(x,y+.75+1.5*i,z,.43,1.51,.43,i%2?white:red)
    main.lathe('x',x,y+12,z,Array.from({length:7},(_,i)=>[1.55*i,1.34-.125*i,-.066*i*i]),
      [red,white,red,white,red,white],12)
    for(let j=0;j<8;j++){
      const a=j*tau/8
      b(x+4.7*Math.sin(a),y+.08,z+4.7*Math.cos(a),3.91,.15,.73,white,a)
    }

  }
}

export function buildAirport(scene,lightSource,mat,ground,random){
  const airport=new T.Group(),main=new Kit(),fine=new Kit(),fixtures=new Kit()
  const modules=new Modules()
  main.modules=fine.modules=fixtures.modules=modules
  fittings(modules)
  prepareArchitecture(modules)
  westFleet(modules);supportFleet(modules)
  airport.name='Island airport'
  scene.add(airport)
  surface(airport,lightSource)
  fieldLights(airport,lightSource,fixtures,ground)
  fieldFurniture(main,fixtures,ground)
  terminal(main,fine,false);terminal(main,fine,true)
  flyingClub(main,fine)
  controlTower(main,fine);maintenance(main,fine);freight(main,fine,random(516))
  const westBlocks=[]
  structures(modules,main,fine,westBlocks)
  // Keep the static-caster layer independent from near-detail visibility.
  main.draw(airport,mat)
  const ramp=[signs(airport,lightSource,fixtures),...fine.draw(airport,mat,false),...fixtures.draw(airport,mat,false)]
  // Ground-based collision volumes use the same [cx,cz,halfX,halfZ,top]
  // convention as the city. Split the tower at its setbacks and the two
  // departure halls along the roof crowns, keeping the taxi lane clear.
  const airportBlocks=[...westBlocks,
    [1356,5285,45,45,44],[1355,5470,51,70,57],[1355,5470,51,41,65],
    [1368,5657,37,80,43],[1368,5935,36,160,48],
    [1297,6204,22,20,36],[1297,6204,11,11,104],[1297,6204,3,3,123],
    [1366,6210,27,31,36],[1366,6208,10,10,67],
    [1368,6470,36,180,54],[1368,6470,36,92,59],
    [1364,6717,38,38,41],[1364,6807,38,38,41],
    [1356,6912,43,45,39],[1376,6910,21,32,47]
  ]
  ramp.push(...modules.draw(airport,mat))
  return {airport,ramp,airportBlocks}
}
