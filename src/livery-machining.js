import * as T from 'three'
import {Tooling,tau,instances,titanium,bright,graphite,inset,oxide} from './livery-tooling.js'

const annulus=(radius,angle,z)=>[radius*Math.cos(angle),radius*Math.sin(angle),z]
const coated=[.545,.492,.427,2]
const ceramic=[1,.336,.107,8]

// Each leaf has a rolled lip, stamped relief and twin raised beads. Its
// orientation is set by the instance matrix, not baked into a second mesh.
function leaf(fine){
  const g=new Tooling(),step=tau/32
  const arch=t=>Math.sin(Math.PI*t)
  function skin(u,v){
    const shoulder=1-Math.pow(2*v-1,8)
    const edge=1-Math.pow(2*u-1,10)
    const well=Math.exp(-Math.pow((u-.5)*8,4))*Math.pow(arch(v),.51)
    return .892-.086*v+.013*arch(v)+.009*edge*shoulder-.004*well
  }
  g.surface(fine?26:6,fine?42:6,titanium,(u,v)=>{
    const z=5.806+.911*v-.012*arch(u)*v
    const r=skin(u,v)
    return annulus(r,(u-.5)*step*.936,z)
  })
  for(const s of [-1,1]){
    const u=.5+s*.313
    g.surface(fine?12:4,fine?34:5,oxide,(t,v)=>{
      const angle=tau*t
      const w=u+.046*Math.cos(angle)*(.39+.61*arch(v))
      const r=skin(w,v)+.005+.005*Math.sin(angle)
      return annulus(r,(w-.5)*step*.936,5.821+.871*v)
    })
    // The darker flanges return to the previous skin in the clearance gap.
    g.surface(fine?6:2,fine?34:5,graphite,(t,v)=>{
      const r=skin(s>0?1:0,v)-.015*t
      return annulus(r,step*s*(.468+.018*t),5.806+.911*v)
    })
  }
  g.surface(fine?24:6,fine?15:4,bright,(u,v)=>{
    const r=skin(u,1)-.009+.009*Math.cos(Math.PI*v)
    return annulus(r,(u-.5)*step*.936,6.717-.012*arch(u)+.009*Math.sin(Math.PI*v))
  })

  // Two turned end collars, a central floating barrel and a copper lock.
  // Profile coordinates are normalised for reuse on the trailing catch.
  const barrel=[[.76,-1,graphite],[.94,-.97,coated],[1,-.9,bright],[1,-.73,titanium],
    [.94,-.69,graphite],[.79,-.65,inset],[.85,-.63,graphite],[.96,-.56,titanium],
    [1,-.53,bright],[1,-.32,coated],[.942,-.25,oxide],[.91,0,oxide],
    [.942,.25,oxide],[1,.32,coated],[1,.53,bright],[.96,.56,titanium],
    [.85,.63,graphite],[.79,.65,inset],[.94,.69,graphite],[1,.73,titanium],
    [1,.9,bright],[.94,.97,coated],[.76,1,graphite]]
  for(const [r,z,w] of [[.894,5.846,.022],[.824,6.615,.016]]){
    const transform=(x,y,k)=>[r+w*x,.064*k,z+w*y]
    g.turn(fine?barrel:[barrel[0],barrel[2],barrel[20],barrel[22]],fine?28:8,transform)
    if(fine){
      for(const h of [-.64,.64]){
        g.torus(oxide,.938,.089,22,8,(x,y,k)=>transform(x,y,h+k*.27))
      }
    }
  }
  // A folded heat shield just inside the rim catches the coloured glow.
  const lip=[[.679,7.117,graphite],[.676,7.134,titanium],[.672,7.151,coated],
    [.665,7.161,bright],[.659,7.166,bright],[.65,7.166,titanium],
    [.644,7.162,oxide],[.639,7.154,graphite],[.632,7.141,graphite],
    [.62,7.124,ceramic],[.612,7.083,inset]]
  g.surface(fine?23:5,lip.length-1,null,(u,v,i,j)=>{
    const [r,z,col]=lip[j]
    return [...annulus(r,(u-.5)*step*.89,z+.006*arch(u)),col]
  })
  return g.finish()
}

function fanBlade(fine){
  const g=new Tooling()
  const blade=(u,v,offset)=>{
    const a=.252*u+.344*v*v
    return annulus(.195+.801*v,a,-.016-.024*Math.sin(Math.PI*u)-.044*(1-v)+offset)
  }
  // Turned-over leading edge and a rib follow the curved blade.
  g.surface(fine?24:4,fine?34:5,graphite,(u,v)=>blade(u,v,0))
  for(const [u0,col,w] of [[.047,bright,.049],[.668,titanium,.025]]){
    g.surface(fine?11:3,fine?30:6,col,(t,v)=>{
      const a=tau*t
      return blade(u0+w*Math.cos(a),v,-.001-.003*Math.sin(a))
    })
  }
  return g.finish()
}

function louvre(fine){
  const g=new Tooling()
  const shell=(u,v,side)=>{
    const camber=.009*Math.sin(Math.PI*v)
    return [(u-.5),camber+.007*(1-2*v)+side,.062*(v-.5)]
  }
  g.surface(fine?26:6,fine?12:3,graphite,(u,v)=>shell(u,v,.003*Math.sin(u*Math.PI)))
  g.surface(fine?24:6,fine?9:3,bright,(u,v)=>{
    const a=Math.PI*v
    return [u-.5,.006+.005*Math.cos(a),-.031-.005*Math.sin(a)]
  })
  for(const hand of [-1,1]){
    g.turn([[.003,-.001,graphite],[.011,0,inset],[.013,.003,titanium],[.012,.005,bright],
      [.01,.006,titanium],[.006,.006,graphite],[.005,.003,inset],[.001,.003,inset]],
      fine?18:6,(x,y,z)=>[hand*.413+x,z+.011,y-.008])
  }
  return g.finish()
}

function circle(matrices,s,x,z,rx,ry,n){
  const offset=new T.Matrix4().makeTranslation(s*x,0,z).scale(new T.Vector3(rx,ry,1))
  for(let j=0;j<n;j++){
    matrices.push(offset.clone().multiply(new T.Matrix4().makeRotationZ((j+.467)*tau/n)))
  }
}
export function machinery(near,mid,material){
  const petals=[],fan=[],vents=[]
  for(const s of [-1,1]){
    circle(petals,s,1,0,1,.847,32)
    circle(fan,s,1.14,-3.624,.395,.207,19)
    for(let j=-5;j<=5;j++){
      const t=.18*j,w=.43*Math.sqrt(1.-t*t)
      const point=new T.Vector3(s*1.154,.854+.062*Math.sqrt(1-t*t)+t*.008,2.257+t*.637)
      const q=new T.Quaternion().setFromEuler(new T.Euler(0,-s*.104,0))
      vents.push(new T.Matrix4().compose(point,q,new T.Vector3(w,1,1)))
    }
  }
  for(const [target,fine] of [[near,true],[mid,false]]){
    target.add(instances('Nozzle leaf and collar',leaf(fine),material,petals))
    target.add(instances('Swept inlet vanes',fanBlade(fine),material,fan))
    target.add(instances('Turned cooling slats',louvre(fine),material,vents))
  }
}
