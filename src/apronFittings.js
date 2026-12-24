import {tau,white,steel,alum,glass,ink,frame,gold,navy,red} from './apronKit.js'
import {sides} from './apronModules.js'

// The frame wraps around the same 2.08 m radius shell as the airline
// cabin. The pane and compression seal remain in the medium-detail model.
function windowTrim(k){
  const point=(angle,r,d)=>{
    const y=.46+.265*r*Math.sin(angle)
    return [.201*r*Math.cos(angle),y,Math.sqrt(2.08**2-y*y)+d]
  }
  for(let i=0;i<16;i++){
    const a=tau*i/16,b=tau*(i+1)/16
    for(const [r,t,u,v,c] of [[1.15,1.12,.003,.026,alum],[1.12,1.01,.026,.033,white],
      [1.01,.976,.033,.012,frame]]){
      k.panel(point(a,r,u),point(b,r,u),point(b,t,v),point(a,t,v),c)
    }
    if(i%2===0){
      const p=point(a,1.061,.034)
      k.drum(...p,.012,.013,steel,6,'z')
    }
    if(i>1&&i<7)k.pipe(point(a,1.159,.029),point(b,1.159,.029),.013,white,6)
  }
}

function brake(k){
  // Local +Z faces outboard. The radius and recess are normalized so the
  // same machined wheel face can serve the nose and main bogies.
  k.hoop('z',0,0,.383,.628,.032,alum,24,6)
  k.hoop('z',0,0,.355,.771,.024,frame,24,5)
  k.lathe('z',0,0,0,[[.357,.204],[.413,.186],[.421,.141],[.435,0]],[alum,steel,white],14)
  for(let i=0;i<10;i++){
    const a=i*tau/10,p=(r,t,h)=>[r*Math.cos(t),r*Math.sin(t),h]
    k.drum(...p(.304,a,.314),.057,.082,alum,6,'z')
    k.drum(...p(.465,a+.291,.336),.069,.047,ink,8,'z')
    k.beam(p(.191,a,.322),p(.55,a,.394),.042,.077,steel)
  }
}

function linkages(k){
  // Main oleo, hinged torque links, brake lines and retract brace.
  k.lathe('y',0,0,0,[[0,.22],[.45,.22],[.48,.16],[.84,.16],[.86,.24],[1.19,.24],
    [1.23,.2],[1.74,.2],[1.78,.27],[1.89,.27]],[steel,alum,white,white,frame,alum,steel,white,frame],12)
  for(const s of sides){
    k.pipe([-.17,.26,.119*s],[-.51,.72,.119*s],.058,steel)
    k.pipe([-.51,.72,.119*s],[-.19,1.12,.119*s],.058,steel)
    k.pipe([.15,1.74,.147*s],[.43,1.09,.21*s],.036,ink)
    k.pipe([.43,1.09,.21*s],[.37,.42,.21*s],.036,ink)
    k.pipe([.37,.42,.21*s],[.11,.21,.24*s],.036,ink)
  }
  k.drum(-.51,.72,0,.087,.39,alum,10,'z')
  k.drum(0,.1,0,.18,.81,frame,12,'z')
}

function turbine(k){
  const at=(r,a,x)=>[x,r*Math.cos(a),r*Math.sin(a)]
  k.hoop('x',2.34,0,0,1.156,.048,alum,28,6)
  k.hoop('x',1.99,0,0,1.302,.022,steel,28,5)
  k.hoop('x',-2.34,0,0,.823,.043,frame,22,5)
  for(let i=0;i<22;i++){
    const a=i*tau/22
    // A twisted, swept vane with an exposed leading edge and root.
    const s=at(.24,a,1.72),t=at(.24,a+.21,1.54)
    const m=at(.64,a+.13,1.69),n=at(.64,a+.34,1.52)
    const u=at(.927,a+.39,1.63),v=at(.927,a+.56,1.459)
    k.panel(s,m,n,t,steel);k.panel(m,u,v,n,frame)
    k.pipe(s,m,.016,alum,5);k.pipe(m,u,.016,alum,5)
    const outside=at(1.225,a,-.26)
    k.beam(at(1.135,a,-1.94),outside,.061,.05,steel)
  }
  k.lathe('x',0,0,0,[[1.54,.29],[1.86,.227],[2.19,.113],[2.23,0]],[frame,steel,alum],16)
  for(let i=0;i<11;i++){
    const t=i/11,u=(i+1)/11
    k.pipe(at(.23-.11*t,t*tau,1.86+.33*t),at(.23-.11*u,u*tau,1.86+.33*u),.016,white,6)
  }
}

function edgeBeacon(k){
  // Fluted foot, clamped prismatic lens, two half guards and conduit.
  k.lathe('y',0,0,0,[[.036,.332],[.157,.332],[.216,.16],[.412,.11],[.465,.204],
    [.502,.213],[.523,.169],[.63,.162],[.68,.135],[.734,.072],[.744,0]],
    [frame,steel,gold,gold,steel,alum,white,white,alum,white],14)
  for(let i=0;i<4;i++){
    const a=tau*i/4+.69
    k.drum(.251*Math.cos(a),.179,.251*Math.sin(a),.041,.068,alum,6)
  }
  for(const s of sides)k.pipe([-.176,.5,.09*s],[-.176,.693,.09*s],.017,frame)
  k.hoop('y',0,.627,0,.163,.016,alum,14,5)
  k.hoop('y',0,.457,0,.19,.019,steel,14,5)
  k.pipe([.21,.104,.061],[.46,.104,.061],.047,ink)
  k.pipe([.46,.104,.061],[.49,0,.068],.043,frame)
}

function floodTower(k){
  // Access ladder with fall protection, a railed catwalk, and adjustable
  // flood heads with rear cooling fins and individual optical cells.
  for(const side of sides){
    k.pipe([.57,0,.216*side],[.57,19.94,.216*side],.043,alum)
    k.pipe([.99,3.7,.48*side],[.99,19.31,.48*side],.031,steel)
    for(let j=0;j<11;j++)k.pipe([0,1.94+j*1.61,.18*side],[.57,1.94+j*1.61,.219*side],.039,steel)
  }
  for(let j=0;j<51;j++)k.pipe([.57,.48+j*.38,-.219],[.57,.48+j*.38,.219],.032,alum,6)
  for(let j=0;j<9;j++)k.hoop('y',.99,3.8+j*1.87,0,.489,.031,steel,14,5)
  k.box(.29,19.51,0,2.39,.12,5.41,steel)
  for(const side of sides){
    for(const z of [-2.59,-1.21,1.21,2.59])k.pipe([.29+side*1.1,19.48,z],[.29+side*1.1,20.38,z],.038,alum)
    k.pipe([.29+side*1.1,20.38,-2.68],[.29+side*1.1,20.38,2.68],.048,alum)
  }
  for(const dz of [-1.52,0,1.52]){
    for(let i=0;i<6;i++)k.box(.62,20.92,dz+(i-2.5)*.201,.31,1.16,.078,steel)
    for(const y of [20.58,21.29])for(const s of sides){
      k.lathe('x',-.76,y,dz+.282*s,[[-.09,.253],[-.08,.208],[.008,.146],[.009,0]],[steel,alum,white],10)
    }
  }
}
export function fittings(m){
  m.define('cabinSurround',windowTrim);m.define('rimAndBrake',brake)
  m.define('torqueLinks',linkages);m.define('compressor',turbine)
  m.define('runwayOptic',edgeBeacon);m.define('lampAccess',floodTower)
}
