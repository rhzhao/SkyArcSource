import * as T from 'three'
import {Tooling,bright,graphite,inset,oxide,titanium,tau,instances,rubber,detailLOD} from './livery-tooling.js'

// Normalised, rolling geometry. All three tyres use the same three moulds,
// so a stylised shoulder pattern follows the actual axle during retraction.
const count=64
function tread(fine){
  const g=new Tooling()
  function tyre(x,a,r){
    return [x,Math.cos(a)*r,Math.sin(a)*r]
  }
  const step=tau/count
  for(const s of [-1,1]){
    // Chamfered shoulder blocks follow the radius change across the tyre.
    g.surface(fine?32:8,fine?20:5,[.057,.064,.076,7],(u,v)=>{
      const x=.141+.19*u
      const a=(v-.5)*step*.87+.036*u
      const profile=1.003-.008*u*u-.046*Math.pow(Math.max(0,u-.60)*2.5,1.28)
      const bevel=.009*Math.pow(v*2-1,10)+.008*Math.pow(u*2-1,12)
      return tyre(x*s,a,profile+.011-bevel)
    })
    // Paired, recessed sidewall chevrons between the moulded beads.
    g.surface(fine?12:4,fine?8:3,rubber,(u,v)=>{
      const a=(v-.5)*step*.36-.026*u
      const x=.381+.005*Math.sin(u*Math.PI)*Math.sin(v*Math.PI)
      return tyre(x*s,a,.654+.119*u)
    })
  }
  g.surface(fine?20:5,fine?18:4,[.063,.068,.073,7],(u,v)=>{
    const x=.162*(u-.5),a=(v-.5)*step*.85+.02*Math.abs(2*u-1)
    const r=1.011-.009*Math.pow(v*2-1,8)-.009*Math.pow(u*2-1,10)
    return tyre(x,a,r)
  })
  return g.finish()
}

function spoke(fine){
  const g=new Tooling()
  // Raked alloy bridges sit between the original bolt holes. A turned pad
  // with a slotted face sits below the centre of each cast bridge.
  const bridge=(t,v)=>{
    const u=tau*t
    const r=.181+.344*v
    const w=.028+.032*v+.008*Math.cos(tau*v)
    return [.408+.03*Math.sin(u)+.023*Math.sin(v*Math.PI),r,.02*Math.sin(v*Math.PI)+w*Math.cos(u)]
  }
  g.surface(fine?24:7,fine?27:5,titanium,bridge)
  for(const s of [-1,1]){
    g.surface(fine?10:4,fine?23:6,bright,(u,v)=>{
      const [x,y,z]=bridge(.25+s*.076,v)
      return [x+.004+.004*Math.sin(u*tau),y,z+.004*Math.cos(u*tau)]
    })
  }
  g.turn([[.061,-.036,inset],[.068,-.024,titanium],[.072,-.013,graphite],[.073,0,graphite],
    [.071,.012,titanium],[.066,.019,bright],[.062,.023,bright],[.057,.024,titanium],
    [.052,.021,oxide],[.051,.018,graphite],[.05,.014,graphite],[.042,.015,oxide],
    [.039,.018,titanium],[.033,.022,bright],[.027,.022,titanium],[.018,.021,inset,.15],
    [.014,.01,inset,.15],[.003,.01,inset]],fine?30:6,(x,y,z)=>[.438+z,.299+x,y])
  g.torus(oxide,.064,.004,fine?29:8,fine?10:3,(x,y,z)=>[.457+z,.299+x,y])
  if(fine){
    // A castellated locking collar fits the existing row of lug nuts. The
    // eight spoke instances are indexed half a pitch away from those lugs.
    const a=Math.PI/8
    const centreY=.403*Math.cos(a),centreZ=.403*Math.sin(a)
    const ring=(x,y,z)=>[.428+z,centreY+x,centreZ+y]
    g.turn([[.061,-.023,graphite],[.064,-.02,titanium],[.065,-.017,bright],
      [.064,-.014,titanium],[.061,-.013,graphite],[.058,-.012,oxide],
      [.057,-.009,oxide],[.057,-.006,titanium,.044],[.054,-.003,bright,.054],
      [.053,.001,bright,.062],[.051,.004,titanium,.064],[.048,.006,titanium,.06],
      [.045,.006,bright,.064],[.043,.004,graphite,.05],[.041,.001,graphite],
      [.04,-.004,inset],[.04,-.008,inset]],36,ring)
    g.torus(oxide,.056,.002,30,10,(x,y,z)=>ring(x,y,z-.009))
  }
  return g.finish()
}

// The two keystone catches are aligned with the existing non-rotating
// fork. They stay still when the tyre and hub are rolling.
function forkCap(){
  const g=new Tooling()
  g.turn([[.23,-.49,inset],[.76,-.49,graphite],[.93,-.46,titanium],
    [.97,-.38,titanium],[1,-.25,bright],[1,.084,titanium],[.98,.214,titanium],
    [.963,.264,bright],[.92,.277,bright],[.884,.267,titanium],
    [.868,.243,inset],[.82,.241,inset],[.812,.29,oxide],
    [.69,.311,oxide],[.68,.241,graphite],[.53,.213,inset],
    [.508,.325,titanium],[.486,.382,bright],[.397,.398,titanium],
    [.232,.382,oxide,.081],[.203,.317,inset,.144],[.046,.298,inset]],38)
  g.torus(bright,.713,.047,36,11,(x,y,z)=>[x,y,z+.289])
  return g.finish()
}

export function wheelTrim(gear,material,anchor){
  const tyres=[tread(true),tread(false)],rims=[spoke(true),spoke(false)]
  const cap=forkCap()
  for(const [i,leg] of gear.children.entries()){
    const [strut,wheel]=leg.children,r=i?.4:.3,side=i===1?-1:1
    const near=new T.Group(),mid=new T.Group(),tyre=[],spokes=[]
    for(let k=0;k<count;k++){
      tyre.push(new T.Matrix4().makeRotationX(tau*k/count).scale(new T.Vector3(r,r,r)))
    }
    for(const s of [0,1])for(let k=0;k<8;k++){
      const m=new T.Matrix4().makeRotationX(tau*(k+.5)/8)
      if(s)m.multiply(new T.Matrix4().makeRotationY(Math.PI))
      spokes.push(m.scale(new T.Vector3(r,r,r)))
    }
    for(const [level,group] of [near,mid].entries()){
      group.add(instances('Tread and sidewall marks',tyres[level],material,tyre))
      group.add(instances('Alloy hub spokes',rims[level],material,spokes))
    }
    detailLOD(wheel,material,near,mid,anchor)
    const pads=[]
    for(const s of [-1,1]){
      const holder=new T.Matrix4().makeRotationY(s*Math.PI/2)
      holder.setPosition((i?.16*side:.069)+.114*s,i?-.70:-.75,0)
      pads.push(holder.scale(new T.Vector3(.081,.081,.081)))
    }
    const ends=new T.Group()
    ends.add(instances('Fork pivot dust covers',cap,material,pads))
    detailLOD(strut,material,ends,new T.Group(),anchor)
  }
}
