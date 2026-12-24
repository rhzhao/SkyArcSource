import * as T from 'three'
import {Tooling,bright,graphite,inset,oxide,titanium,tau,instances,paint} from './livery-tooling.js'

// A narrow hinge blister with a cast spine, segmented pivot and end washers.
// Its long axis is Y, with local Z always normal to the skin.
function hinge(fine){
  const g=new Tooling()
  const cap=(u,v)=>{
    const t=Math.PI*2*u
    const section=.09+.91*Math.pow(Math.sin(v*Math.PI),.50)
    const h=.02+.032*Math.sin(v*Math.PI)
    return [.059*section*Math.cos(t),.372*(v-.5),h*section*Math.sin(t)-.002]
  }
  g.surface(fine?32:9,fine?42:7,graphite,cap)
  // Shallow polished ridge and a dark tongue on the aft half.
  for(const s of [-1,1]){
    g.surface(fine?13:4,fine?29:6,s>0?titanium:oxide,(u,v)=>{
      const [x,y,z]=cap(.25+s*(.054+.052*u),.066+.873*v)
      return [x,y,z+.003+.005*Math.sin(u*Math.PI)]
    })
  }
  const hingeProfile=[
    [.25,-1,inset],[.66,-1,graphite],[.95,-.962,bright],[1,-.921,titanium],
    [1,-.63,titanium],[.95,-.612,oxide],[.68,-.58,inset],[.68,-.52,graphite],
    [.94,-.49,bright],[1,-.422,titanium],[1,.422,titanium],[.94,.49,bright],
    [.68,.52,graphite],[.68,.58,inset],[.95,.612,oxide],[1,.63,titanium],
    [1,.921,titanium],[.95,.962,bright],[.66,1,graphite],[.25,1,inset]]
  g.turn(hingeProfile,fine?26:8,(x,y,z)=>[z*.074,x*.0215+.018,y*.0215+.042])
  for(const s of [-1,1]){
    g.torus(bright,.013,.0026,fine?24:9,fine?9:4,(x,y,z)=>[s*.074+z,x+.018,y+.042])
    g.turn([[.003,-.008,inset],[.011,-.005,graphite],[.012,0,titanium],[.01,.004,bright],
      [.007,.006,oxide],[.005,.006,graphite],[.004,.002,inset],[.001,.002,inset]],
    fine?24:7,(x,y,z)=>[x,s*.109+y,z+.036])
  }
  return g.finish()
}

function latch(){
  const g=new Tooling()
  // Pair of concentric relief grooves in the backing plates around the
  // removable covers. The inner quarter-turn socket is a separate master.
  g.turn([[1.41,-.056,inset],[1.432,.014,graphite],[1.413,.066,titanium],
    [1.392,.09,titanium],[1.337,.104,bright],[1.306,.104,bright],
    [1.272,.087,graphite],[1.249,.067,inset],[1.227,.065,inset],
    [1.214,.087,oxide],[1.181,.108,oxide],[1.148,.119,titanium],
    [1.106,.111,titanium],[1.037,.094,titanium],[.994,.046,graphite],[.968,.003,inset]],32)
  for(const s of [-1,1]){
    g.surface(13,9,paint,(u,v)=>{
      const angle=(s>0?0:Math.PI)+.16*(u-.5)
      const r=1.026+.15*v
      return [Math.cos(angle)*r,Math.sin(angle)*r,.108+.021*Math.sin(v*Math.PI)]
    })
  }
  return g.finish()
}

export function hinges(skin,across,locks,near,mid,material){
  const positions=[]
  function mount(face,r){
    if(!face)return
    const {at,normal}=face
    const x=new T.Vector3(0,0,1).cross(normal).normalize()
    const y=normal.clone().cross(x).normalize()
    const matrix=new T.Matrix4().makeBasis(x,y,normal)
    positions.push(matrix.scale(new T.Vector3(r,r,r)).setPosition(at))
  }
  for(const sign of [-1,1])for(const side of [-1,1]){
    for(const x of [2.694,3.372,4.254,4.702,5.677,6.39,6.81]){
      const z=4.52-(x-1.33)*.17-(1.-.112*(x-1.3))*1.97
      mount(skin(x*side,z,sign,.45),1.1-.053*x)
    }
    for(const x of [2.39,2.934,3.427,3.96]){
      mount(skin(x*side,5.3+(x-1.3)*.352,sign,.36),.742)
    }
  }
  for(const sign of [-1,1]){
    for(const y of [1.224,1.664,2.176,2.66,3.066]){
      mount(across(y,4.94+(y-1.29)*.42,sign,3.32),.726)
    }
  }
  near.add(instances('Quarter-turn latch plates',latch(),material,locks))
  near.add(instances('Pivot fairings',hinge(true),material,positions))
  mid.add(instances('Pivot fairings',hinge(false),material,positions))
}

// Rail knuckles, screw flanges and exposed copper pins sit outboard of the
// weather strip. The contour uses the same nine rail stations as the seal.
export function glazedTrim(near,material){
  const masters=new Tooling()
  masters.surface(30,28,graphite,(u,v)=>{
    const a=tau*u,r=.3+.7*Math.sin(Math.PI*v)**.41
    return [.037*r*Math.cos(a),.142*(v-.5),.022*r*Math.sin(a)]
  })
  for(const s of [-1,1]){
    masters.turn([[.012,-.014,graphite],[.016,-.012,titanium],[.017,-.007,bright],
      [.017,.001,titanium],[.016,.003,bright],[.013,.004,graphite],[.011,.005,oxide],
      [.01,.007,oxide],[.008,.007,bright],[.006,.007,titanium],
      [.004,.006,graphite,.12],[.003,.003,inset,.15],[.001,.003,inset]],
      28,(x,y,z)=>[x,y+s*.043,z+.02])
    masters.torus(titanium,.016,.002,24,8,(x,y,z)=>[x,y+s*.043,z+.021])
  }
  const joint=[[.003,-.04,graphite],[.009,-.04,titanium],[.012,-.037,bright],
    [.012,-.031,oxide],[.009,-.03,graphite],[.009,-.026,graphite],[.011,-.025,titanium],
    [.012,-.017,bright],[.012,.017,bright],[.011,.025,titanium],[.009,.026,graphite],
    [.009,.03,graphite],[.012,.031,oxide],[.012,.037,bright],[.009,.04,titanium],[.003,.04,graphite]]
  masters.turn(joint,26,(x,y,z)=>[z,y,x+.016])
  const points=[]
  const edge=[[.548,.706,-5.56],[.664,.776,-5.11],[.744,.846,-4.57],
    [.788,.889,-3.92],[.802,.913,-3.30],[.789,.912,-2.73],[.75,.889,-2.16],
    [.671,.857,-1.57],[.552,.84,-1.07]]
  for(const side of [-1,1]){
    for(const [x,y,z] of edge){
      const rot=new T.Matrix4().makeBasis(new T.Vector3(0,1,0),new T.Vector3(0,0,side),new T.Vector3(side,0,0))
      points.push(rot.setPosition((x+.042)*side,y,z))
    }
    for(const [z,w,h,y] of [[-3.5,.813,1.208,.61],[-1.22,.595,.626,.691]]){
      for(const a of [.44,.847,1.238]){
        const n=new T.Vector3(side*Math.cos(a)/w,Math.sin(a)/h,0).normalize()
        const v=new T.Vector3(0,0,1)
        const m=new T.Matrix4().makeBasis(v.clone().cross(n),v,n)
        points.push(m.setPosition(side*w*Math.cos(a),y+h*Math.sin(a),z+.008).scale(new T.Vector3(.55,.53,.49)))
      }
    }
  }
  near.add(instances('Canopy rail knuckles',masters.finish(),material,points))
}
