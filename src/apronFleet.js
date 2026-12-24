import {white,alum,steel,frame,navy,glass,ink,gold,red,aqua,tau} from './apronKit.js'

const blue=[.036,.31,.66],orange=[.99,.32,.043],turquoise=[.065,.71,.73],purple=[.31,.21,.54]
const liveries=[[navy,turquoise],[red,gold],[blue,white],[purple,orange],[aqua,navy],[orange,red],[navy,gold],[blue,aqua]]

// The nose is fixed on the stand mark. Wheel compression, jetway sill and
// engine clearance scale with the parked aircraft rather than the building.
export function aircraft(kit,detail,nose,z,s,id,variant='jet'){
  const x=nose-21*s,y=24.065+4.05*s,[base,accent]=liveries[id]
  detail.modules.record('aircraft',variant,x,z)
  const prop=variant==='prop',aft=variant==='regional'
  const at=([u,v,w])=>[x+s*u,y+s*v,z+s*w]
  const skin=(a,b,c,d,col,side=1)=>side>0
    ?kit.panel(at(a),at(b),at(c),at(d),col)
    :kit.panel(at(d),at(c),at(b),at(a),col)
  const part=(u,v,w,l,h,d,c,ry=0,rz=0)=>detail.box(...at([u,v,w]),s*l,s*h,s*d,c,ry,rz)
  const barrel=(u,v,w,stations,c,n=16)=>kit.lathe('x',...at([u,v,w]),
    stations.map(([a,r,b=0,rh=r])=>[a*s,r*s,b*s,rh*s]),c,n)

  barrel(0,0,0,[[-22,0,1.12],[-21,.4,1.1],[-18,1.04,.76],[-13,1.77,.26],
    [-10,2,0],[-8.6,2.08],[13.7,2.08],[16.7,1.87,.01,1.94],
    [18.65,1.51,-.26,1.44],[20.15,.92,-.64,.84],[20.9,.34,-.75],[21,0,-.75]],
    [steel,base,base,accent,white,white,white,white,white,white,white],22)
  // A gently curved aperture follows the cabin skin. Recess the dark pane
  // between a brushed surround and an inner rubber gasket.
  function cabinWindow(u,side){
    detail.modules.place('cabinSurround',x+u*s,y,z,172,side===1?0:Math.PI,s)
    const ring=(radius,standOff,tint)=>Array.from({length:12},(_,i)=>{
      const angle=i*side*tau/12
      const v=.46+.264*radius*Math.sin(angle)
      const w=Math.sqrt(2.08**2-v*v)+standOff
      return detail.point(at([u+.20*radius*Math.cos(angle),v,w*side]),tint)
    })
    const outer=ring(1,.016,steel),rim=ring(.86,.046,alum),inner=ring(.74,.023,navy)
    const pane=ring(.74,.023,ink)
    for(let i=0;i<12;i++){
      const j=(i+1)%12
      for(const [a,b] of [[outer,rim],[rim,inner]])detail.index.push(a[i],a[j],b[i],a[j],b[j],b[i])
    }
    for(let i=1;i<11;i++)detail.index.push(pane[0],pane[i],pane[i+1])
  }
  // Recessed wheel centres, two rounded shoulders, a distinct rim and hub.
  function wheel(u,v,w,r,width){
    detail.modules.place('rimAndBrake',...at([u,v,w]),172,w>0?0:Math.PI,[s*r,s*r,s*width/.75])
    const section=[[-1,0],[-1,.71],[-.8,.93],[-.47,1],[.47,1],[.8,.93],
      [1,.71],[1,.58],[.72,.51],[.72,.23],[.91,.17],[.91,0]]
    const stations=section.map(([a,b])=>[s*a*width*.5*Math.sign(w),s*b*r])
    const colors=[steel,ink,ink,ink,ink,ink,alum,steel,frame,alum,white]
    if(w<0){stations.reverse();colors.reverse()}
    detail.lathe('z',...at([u,v,w]),stations,colors,12)
  }
  for(const [u,h] of [[-9,.57],[3.2,.41],[10.4,.52]])part(u,2.06+h/2,0,.46,h,.105,white,0,.28)
  part(-2.4,2.08,0,.46,.24,.28,red)
  // Cargo door on the starboard lower shell, above the belt-loader head.
  const hatch=(u,h)=>[u,h,Math.sqrt(2.08**2-h*h)+.034]
  for(let i=0;i<4;i++){
    const h=-1.24+i*.29,k=h+.29
    skin(hatch(8.33,h),hatch(10.47,h),hatch(10.47,k),hatch(8.33,k),i===3?base:alum)
    for(const u of [8.33,10.47])detail.beam(at(hatch(u,h)),at(hatch(u,k)),s*.067,s*.076,frame)
  }
  const wingY=prop?1.32:-.73
  const finTop=aft||prop?8.6:9.7
  for(const side of [-1,1]){
    const sidePanel=(a,b,c,d,col)=>skin(a,b,c,d,col,side)
    // Airfoils use a common span profile, but the commuter has a high
    // straight wing and horizontal tail mounted at the tip of its fin.
    const wing=(sections,thick)=>{
      for(let i=1;i<sections.length;i++){
        const [l,r,h,span]=sections[i-1],[m,n,k,end]=sections[i]
        const a=[l,h,span*side],b=[m,k,end*side],c=[n,k,end*side],d=[r,h,span*side]
        const lower=([u,v,w])=>[u,v-thick*(1-.67*Math.abs(w)/22),w]
        sidePanel(a,b,c,d,alum)
        sidePanel(lower(d),lower(c),lower(b),lower(a),steel)
        sidePanel(a,lower(a),lower(b),b,steel)
        sidePanel(d,c,lower(c),lower(d),white)
        sidePanel([r-.26,h+.015,span*side],[n-.20,k+.015,end*side],c,d,white)
        sidePanel([l+.11,h+.018,span*side],[m+.06,k+.018,end*side],
          [m+(n-m)*.26,k+.018,end*side],[l+(r-l)*.26,h+.018,span*side],[.44,.53,.59])
      }
    }
    const tip=prop?[-3,-.45,2.2,19]:[-11.9,-9.81,1.22,aft?16.5:20.6]
    wing([[-7.45,4.95,wingY,1.4],prop?[-4.6,2.25,1.62,7]:[-7.75,.77,-.34,8.4],tip],.49)
    const pivot=prop?[-4.6,2.25,1.62,7]:[-7.75,.77,-.34,8.4]
    // Surface control joints and streamlined flap-track fairings are
    // interpolated from each wing's actual sweep and dihedral.
    for(const f of [.04,.36,.63,.86]){
      const [rear,front,h,span]=pivot.map((n,i)=>n+(tip[i]-n)*f)
      const z0=span*side,drop=.49*(1-.67*span/22)
      detail.beam(at([rear+.14,h+.038,z0]),at([front-.17,h+.038,z0]),s*.048,s*.069,frame)
      if(f<.8)detail.lathe('x',...at([rear+.37,h-drop,z0]),
        [[-1.46*s,.035*s],[-.54*s,.18*s],[.91*s,.18*s],[1.66*s,.04*s]],white,8)
    }
    part(tip[0]+.24,tip[2]-.1,tip[3]*side,.46,.27,.18,side===1?aqua:red)
    if(!prop){
      const [l,r,h,t]=tip
      sidePanel([l,h,t*side],[r,h,t*side],[r-1.25,h+2.68,(t+.64)*side],
        [l-.16,h+2.68,(t+.64)*side],base)
      sidePanel([l-.1,h+2.3,(t+.565)*side],[r-1.06,h+2.3,(t+.565)*side],
        [r-1.25,h+2.68,(t+.65)*side],[l-.16,h+2.68,(t+.65)*side],accent)
    }
    const t=prop||aft?finTop-.13:1.21
    wing([[-20.55,-14.18,t,.24],[-22.4,-19.78,t+.7,7.1]],.33)
    const w=.21*side
    sidePanel([-20.9,1,w],[-10.4,1.33,w],[-18.45,finTop,w],[-21.35,finTop,w],base)
    sidePanel([-21.26,6,w*1.05],[-14.41,5.35,w*1.05],
      [-17.23,8,w*1.05],[-21.25,7.2,w*1.05],accent)
    sidePanel([-20.94,1.24,w*1.07],[-20.5,1.26,w*1.07],[-20.84,finTop,w*1.07],
      [-21.4,finTop,w*1.07],steel)
    // Cabin cheatline, individual windows, passenger exits, windscreen panes.
    part(2,-.43,2.04*side,23.1,.34,.08,base)
    part(2,-.71,1.958*side,22.98,.105,.076,accent)
    for(let j=-11;j<17;j++){
      if(j===1||j===2)continue
      cabinWindow(j*.72,side)
    }
    for(const u of [-8.64,1.06,12.66]){
      part(u,.14,2.076*side,1.06,1.68,.097,alum)
      part(u,.16,2.141*side,.86,1.51,.059,white)
      part(u,.48,2.18*side,.36,.38,.048,glass)
      part(u-.24,.05,2.19*side,.23,.072,.06,steel)
      part(u,-.59,2.19*side,.83,.056,.069,red)
      for(const h of [-.38,.64])part(u+.46,h,2.15*side,.12,.13,.12,frame)
    }
    sidePanel([16.86,.31,1.86*side],[18.51,.29,1.49*side],[17.97,1,1.21*side],
      [16.51,1.05,1.67*side],ink)
    sidePanel([18.57,.29,1.49*side],[19.55,.27,.049*side],[18.97,1.02,.046*side],
      [18.03,1,1.21*side],navy)
    if(prop){
      barrel(2.54,1.25,6*side,[[-5,0],[-1,.97],[3,.83],[3.4,.5],[4.1,0]],
        [alum,base,accent,white])
      for(let i=0;i<6;i++){
        const a=tau*i/6+.5,q=tau*i/6+.56
        const blade=(r,t)=>[6.21,1.25+r*Math.cos(t),6*side+r*Math.sin(t)]
        skin(blade(.36,a-.17),blade(3.29,q),blade(3.33,q+.13),blade(.36,a+.18),ink)
        skin(blade(3,q-.01),blade(3.29,q),blade(3.33,q+.13),blade(3,q+.13),gold)
      }
    }else{
      const u=aft?-12.9:2.3,v=aft?1.1:-1.83,j=(aft?2.8:6.24)*side
      part(u-.65,v+.41,j,3.8,1.58,.5,steel)
      detail.modules.place('compressor',...at([u,v,j]),245,0,s)
      // Rolled intake lip folds inward to a recessed fan and central spinner.
      barrel(u,v,j,[[-3.6,0],[-3.17,.65],[-2.21,.83],[-1.94,1.13],[1.91,1.32],
        [2.33,1.19],[2.27,1.04],[1.36,.91],[1.34,.29],[1.9,0]],
        [ink,steel,alum,base,alum,white,frame,ink,steel],16)
      for(let i=0;i<9;i++){
        const a=tau*i/9
        const blade=(r,t)=>[u+1.41,v+r*Math.cos(t),j+r*Math.sin(t)]
        skin(blade(.23,a),blade(.85,a+.24),blade(.86,a+.36),blade(.23,a+.16),steel)
      }
    }
    // Paired tires and struts. The centre wheels sit on the same y as the
    // apron, including on the smallest turboprop.
    part(-2.4,-2.22,side*3.76,.29,2.54,.29,steel)
    detail.modules.place('torqueLinks',...at([-2.4,-3.41,side*3.76]),172,0,s)
    for(const w of [3.46,4.06])wheel(-2.4,-3.41,side*w,.64,.48)
    wheel(15,-3.58,side*.24,.47,.38)
    detail.beam(at([-2.4,-3.1,3.76*side]),at([-.25,-1.46,1.21*side]),.18*s,.18*s,alum)
    part(-2.42,-2.52,3.76*side,.37,.52,.36,white)
    part(-2,-1.7,3.28*side,1.07,1.16,.09,alum,0,.13)
    part(15.5,-3.954,.25*side,.21,.19,.45,gold)
    part(14.51,-3.954,.25*side,.21,.19,.45,gold)
  }
  part(15,-2.33,0,.23,2.59,.25,steel)
  kit.box(...at([-21.31,finTop/2+.56,0]),.4*s,(finTop-1.07)*s,.44*s,base,0,.047)
  kit.box(...at([-19.89,finTop-.08,0]),3.03*s,.2*s,.44*s,accent)
}

export function jetway(kit,detail,z,s,id){
  const b=kit.box,m=detail.box
  const x=1315-7.7*s,h=24.1+4.75*s,face=z-2.52*s
  const end=z-15,offset=end-4
  b(1332,28.5,offset,10,8.9,7,steel)
  kit.drum(1329,31.25,offset,2.69,4.28,white)
  const link=(from,to)=>{
    const [u,v,w]=from,[j,k,l]=to
    const a=Math.atan2(w-l,j-u)
    kit.beam(from,to,2.93,3.58,glass)
    for(const side of [-1,1])kit.beam([u,v+1.49*side,w],[j,k+1.49*side,l],.26,3.91,white)
    for(let i=1;i<7;i++)m(u+(j-u)*i/7,v+(k-v)*i/7,w+(l-w)*i/7,.23,3,3.77,alum,a)
    for(const side of [-1,1]){
      const edge=(f,h)=>[u+(j-u)*f+1.86*side*Math.sin(a),v+(k-v)*f+h,w+(l-w)*f+1.86*side*Math.cos(a)]
      detail.beam(edge(0,-.65),edge(1,-.65),.13,.14,alum)
      detail.beam(edge(0,.96),edge(1,.96),.28,.19,frame)
      for(let i=1;i<6;i++){
        const up=i%2===0?1:-1
        detail.beam(edge(i/7,up*1.36),edge((i+1)/7,-up*1.36),.11,.14,white)
      }
    }
  }
  link([1329,31.1,offset],[x,h,end]);link([x,h,end],[x,h,face-1.4])
  kit.drum(x,h,end,2.72,3.57,alum)
  b(x,h*.5+12,end,1.33,h-24,2.3,steel)
  b(x,h,face-1.28,3.75,3.65,2.57,frame)
  b(x,h+1.86,face-1.4,3.84,.24,2.85,gold)
  for(const i of [-1,1])m(x+i*1.14,24.58,end,.67,1.07,1.09,ink)
  // External service landing, steps and a pair of continuous handrails.
  // The stairs descend toward the back of the stand and clear the wing.
  const sx=x-2.65,sy=h-1.54,dz=sy-24.09,n=Math.ceil(dz/.19)
  m(sx,sy-.11,end,2.54,.22,2.89,steel)
  m(sx+.8,sy+1.02,end,.32,2,1.15,frame)
  m(sx+.61,sy+1.39,end,.11,.89,.93,glass)
  for(let j=1;j<=n;j++){
    const p=end-1.32-.29*j,t=sy-j*dz/n
    m(sx,t,p,1.42,.121,.31,alum)
    if(j%4===0||j===n)for(const side of [-1,1])m(sx+.74*side,t+.46,p,.095,1.04,.097,gold)
  }
  for(const dir of [-1,1]){
    const u=sx+dir*.74
    for(const [offset,c] of [[-.06,steel],[.98,gold]]){
      detail.beam([u,sy+offset,end-1.32],[u,24.09+offset,end-1.32-.29*n],.114,.12,c)
    }
    m(u,sy+.98,end,.11,.12,2.89,gold)
    for(const e of [-1.32,0,1.32])m(u,sy+.46,end+e,.1,1,.09,gold)
  }
  // The flexible hood has alternating rubber bellows and metal ribs.
  for(let k=0;k<5;k++){
    const p=face-2.46+k*.54
    for(const side of [-1,1])m(x+1.92*side,h,p,.14,3.79,.16,steel)
    m(x,h+1.97,p,3.98,.15,.16,alum)
  }
  // Illuminated gate identifiers face the runway.
  b(1326.3,33.37,offset,1.4,3.87,4.7,navy)
  const segments=['bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg']
  for(const k of segments[id]){
    const [a,j]=({a:[1,0],b:[.5,1],c:[-.5,1],d:[-1,0],e:[-.5,-1],f:[.5,-1],g:[0,0]})[k]
    m(1325.52,33.37+1.31*a,offset+.87*j,.22,j?1.36:.25,j?.26:1.93,gold)
  }
}

// Ground fleet. +Z is the back of each vehicle.
export function vehicle(kit,x,z,kind,c=white){
  const b=(u,y,v,w,h,d,t,ry=0,rz=0)=>kit.box(x+u,24.04+y,z+v,w,h,d,t,ry,rz)
  kit.modules.record('groundSupport',kind,x,z)
  const bus=kind==='bus',tug=kind==='tug',tank=kind==='fuel',rescue=kind==='rescue'
  const len=bus?12:tug?3.8:rescue?9.7:8.5,width=bus||rescue?2.95:2.46
  b(0,.88,0,width,.75,len,c)
  b(0,1.57,0,width+.06,.35,len,rescue?gold:navy)
  const cab=bus?len:tug?1.8:2.47,mid=(cab-len)/2
  b(0,2.13,mid,width-.1,1.15,cab,glass)
  b(0,2.8,mid,width,.25,cab+.08,c)
  b(0,1.09,-len/2,.95,.31,.15,ink)
  b(0,3,mid,1.12,.26,.46,gold)
  if(bus){
    for(let j=-5;j<=5;j+=2)b(0,2.1,j,width,1.4,.16,c)
    b(0,3.06,1.78,1.85,.37,4.8,alum)
  }else if(tank){
    kit.drum(x,26.47,z+1.31,1.18,5.77,alum,12,'z')
    for(let j=0;j<=2;j++)kit.drum(x,26.47,z+j*2.1-.81,1.21,.22,orange,12,'z')
  }else if(!tug){
    b(0,2.32,1.26,width,2.14,len-2.64,c)
    b(0,3.45,1.29,width+.13,.23,len-2.52,alum)
    if(rescue){
      for(let k=0;k<3;k++)b(0,2.41,k*2-.8,width+.04,1.67,1.65,steel)
      b(0,3.77,.01,1.87,.53,5,white)
      b(0,4.25,-2.3,.31,.47,2,frame)
    }else b(0,2.56,1,width+.17,.61,4.99,blue)
  }
  for(const i of [-1,1]){
    b(i*.89,1.04,-len/2,.43,.25,.18,white)
    b(i*width*.47,2.13,mid-cab*.48,.12,1.26,.13,c)
    b(i*width*.47,2.13,mid+cab*.45,.12,1.26,.13,c)
    b(i*width*.54,2.29,mid-cab*.4,.46,.069,.08,steel)
    b(i*width*.61,2.37,mid-cab*.4,.12,.48,.28,frame)
    b(i*.93,1.01,len*.5,.39,.23,.16,red)
    b(i*.59,2.3,-len*.503,1.04,.07,.1,ink,0,.22)
    for(const j of [-1,1]){
      const wx=x+i*width*.47,wz=z+j*len*.333
      kit.drum(wx,24.53,wz,.5,.43,ink,8,'x')
      kit.drum(wx+i*.23,24.53,wz,.273,.084,alum,8,'x')
    }
  }
  if(tug)for(let i=0;i<3;i++){
    const j=4.7+i*3.69
    b(0,.49,j-1.85,.16,.18,2.75,steel)
    b(0,.71,j,1.77,.26,2.93,frame)
    if(i===1){
      b(0,1.39,j,1.65,1.25,2.7,alum)
      b(0,1.39,j,1.71,.23,2.42,gold)
      b(0,1.39,j,1.76,1.28,.11,steel)
    }else{
      for(let k=0;k<3;k++)b(0,1.02,j+(k-1)*.87,1.38,.42,.76,[navy,red,gold][(k+i)%3])
      for(const e of [-1,1]){
        b(0,1.31,j+e*1.39,1.74,1.2,.11,steel)
        b(e*.82,1.34,j,.11,.12,2.69,steel)
      }
      b(0,1.96,j,1.88,.17,2.94,white)
    }
    for(const u of [-.76,.76])for(const dz of [-.87,.87])
      kit.drum(x+u,24.37,z+j+dz,.332,.21,ink,8,'x')
  }
}


// Mobile belt loader, aligned with the forward cargo hatch on the side
// opposite the glass bridge. The belt rises to match the local sill.
export function beltLoader(kit,z,s){
  const x=1315-11.6*s,front=z+1.57*s,back=z+12.8
  kit.modules.record('groundSupport','beltLoader',x,z+8)
  const point=(t,side=0,h=0)=>[x+side,24.86+(2.75*s-.86)*t+h,back+(front-back)*t]
  kit.beam(point(0),point(1),.32,1.37,ink)
  kit.box(x,24.62,back-4.77,1.86,.48,6.15,gold)
  for(const side of [-1,1]){
    const dx=side*.76
    kit.beam(point(0,dx),point(1,dx),.39,.13,alum)
    kit.beam(point(.4,dx,.81),point(1,dx,.81),.083,.081,gold)
    for(const f of [.4,.6,.8,1])kit.box(...point(f,dx,.42),.11,.87,.12,gold)
    for(const sign of [-1,1]){
      const axle=[x+dx,24.48,back-4.77+sign*2.27]
      kit.drum(...axle,.45,.53,ink,8,'x')
      kit.beam(axle,point(.46+sign*.31,dx,-.14),.15,.14,steel)
    }
  }
  for(let i=0;i<4;i++){
    const t=.16+i*.2,c=[red,navy,steel,gold][i]
    kit.beam(point(t-.048,0,.336),point(t+.048,0,.336),.36,.71,c)
    kit.beam(point(t-.012,0,.525),point(t+.012,0,.525),.072,.46,frame)
  }
}
