import * as T from 'three'
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js'
import {precision,piping,controls} from './cabinRelief.js'
import {finishes} from './cabin.js'

// Repeated fine parts share vertex/index buffers. The simple sockets and
// switch bases remain in the main cockpit mesh for the low-detail tier.
function repeat(parent,material,geometry,index,poses){
  const {color,finish}=finishes[index]
  const tint=new Float32Array(geometry.attributes.position.count*4)
  for(let i=0;i<tint.length;i+=4){
    tint[i]=color.r;tint[i+1]=color.g;tint[i+2]=color.b;tint[i+3]=finish
  }
  geometry.setAttribute('finish',new T.BufferAttribute(tint,4))
  const mesh=new T.InstancedMesh(geometry,material,poses.length)
  const transform=new T.Object3D()
  for(const [i,[x,y,z,w=1,h=1,d=1,a=0,rx=0,ry=0]] of poses.entries()){
    transform.position.set(x,y,z)
    transform.scale.set(w,h,d)
    transform.rotation.set(rx,ry,a,'ZXY')
    transform.updateMatrix()
    mesh.setMatrixAt(i,transform.matrix)
  }
  mesh.computeBoundingSphere()
  parent.add(mesh)
}

// Radiused, turned profile, centred on the Z axis. For a fluted grip the
// relief changes phase with depth to form the two crossing sets of grooves.
function turned(profile,segments,flutes=0){
  const points=profile.map(([r,z])=>new T.Vector2(r,z))
  const g=new T.LatheGeometry(points,segments)
  if(flutes){
    const p=g.attributes.position
    for(let i=0;i<p.count;i++){
      const row=i%profile.length
      const a=Math.floor(i/profile.length)*Math.PI*2*flutes/segments
      const depth=profile[row][2]||0
      const k=1-depth*(.5+.25*Math.cos(a+row*1.57)+.25*Math.cos(a-row*1.57))
      p.setXYZ(i,p.getX(i)*k,p.getY(i),p.getZ(i)*k)
    }
    g.computeVertexNormals()
  }
  return g.rotateX(Math.PI/2)
}
function gasket(w,h,r,tube){
  const path=new T.CurvePath()
  const corners=[[w,h],[-w,h],[-w,-h],[w,-h]]
  const at=(x,y,a)=>new T.Vector3(x+r*Math.cos(a),y+r*Math.sin(a),0)
  for(let i=0;i<4;i++){
    const [x,y]=corners[i],next=corners[(i+1)%4],angle=i*Math.PI/2
    const points=[]
    for(let j=0;j<=8;j++)points.push(at(x,y,angle+j*Math.PI/16))
    path.add(new T.CatmullRomCurve3(points))
    path.add(new T.LineCurve3(points[8],at(...next,angle+Math.PI/2)))
  }
  // Sample each corner and straight segment independently so the round
  // corners retain their full arc even on a long thin surround.
  const positions=[],normals=[],uv=[],ix=[]
  const points=[]
  for(const [i,curve] of path.curves.entries())points.push(...curve.getPoints(i%2?1:12).slice(0,-1))
  const n=points.length
  for(let i=0;i<n;i++){
    const p=points[i],f=points[(i+1)%n],b=points[(i+n-1)%n]
    const dir=f.clone().sub(p).normalize().add(p.clone().sub(b).normalize()).normalize()
    for(let j=0;j<12;j++){
      const a=j*Math.PI/6,c=Math.cos(a),z=Math.sin(a)
      const x=dir.y*c,y=-dir.x*c
      normals.push(x,y,z);positions.push(p.x+x*tube,p.y+y*tube,z*tube)
      uv.push(p.x*5,p.y*5)
      const k=i*12+j,l=(i+1)%n*12+j,m=i*12+(j+1)%12,o=(i+1)%n*12+(j+1)%12
      ix.push(k,l,m,m,l,o)
    }
  }
  const g=new T.BufferGeometry()
  for(const [key,a,s] of [['position',positions,3],['normal',normals,3],['uv',uv,2]])g.setAttribute(key,new T.Float32BufferAttribute(a,s))
  g.setIndex(ix);return g
}

export function trim(cabin,material,fasteners){
  const base=new T.Group(),consoleTrim=new T.Group(),bow=new T.Group()
  const stick=new T.Group(),throttle=new T.Group()
  cabin.handle.add(stick);cabin.lever.add(throttle)
  cabin.dash.add(base);cabin.lower.add(consoleTrim);cabin.scene.add(bow)
  const deck=(...args)=>repeat(base,material,...args)
  const lower=(...args)=>repeat(consoleTrim,material,...args)
  const sides=[-1,1],faces=[],knobs=[],toggle=[],vents=[],buttons=[],keys=[],dots=[],pillows=[],studs=[]
  const eyelet=[[1,0],[1,.14],[.94,.27],[.83,.33],[.74,.29],[.67,.18],[.65,0]]
  for(const [group,layer] of [[cabin.dash,base],[cabin.scene,bow],[cabin.lower,consoleTrim],...cabin.pedals.map(p=>[p,p.tread])]){
    const list=fasteners.filter(p=>p[3]===group).map(([x,y,z])=>[x,y,z+.0002,.0076,.0076,.0055])
    repeat(layer,material,turned(eyelet,24),2,list)
  }
  for(let k=-1;k<=1;k++){
    const x=k*.45,y=k===0?-.363:-.377
    faces.push([x,y,-.976])
    for(let j=0;j<6;j++){
      for(const d of sides)buttons.push([x+d*.202,y+.107-j*.042,-.978])
      keys.push([x+(j-2.5)*.047,y+.144,-.983])
    }
  }
  deck(gasket(.178,.121,.009,.0025),6,faces)
  deck(gasket(.176,.119,.009,.0012),7,faces)
  deck(gasket(.006,.008,.004,.0014),0,buttons)
  deck(gasket(.013,.003,.003,.0012),2,keys)
  const thread=[],lenses=[]
  for(let i=-31;i<=31;i++){
    thread.push([i*.011,-.169,-.8857,1,1,1,.12])
    thread.push([i*.011,-.159,-.888,1,1,1,-.12])
  }
  const stitchPath=new T.QuadraticBezierCurve3(
    new T.Vector3(-.0037,0,-.0012),new T.Vector3(0,0,.0027),new T.Vector3(.0037,0,-.0012))
  deck(new T.TubeGeometry(stitchPath,10,.00082,8,false),7,thread)
  deck(gasket(.144,.007,.006,.0017),2,[[0,-.196,-.8925]])
  for(const s of sides){
    for(let i=0;i<2;i++){
      knobs.push([s*(.283+i*.05),-.198,-.971,.018,.018])
      if(i===1)knobs.push([s*.962,-.414,-1.006,.03,.03])
    }
    for(let i=0;i<5;i++)toggle.push([s*(.722+i*.038),-.21+i*.009,-.937])
    for(let i=0;i<6;i++){
      const x=s*(.72+i*.05)
      lenses.push([x,-.501,-.965])
    }
    for(const mid of [.424,.634])for(let i=-3;i<=3;i++){
      const x=mid+i*.0128
      vents.push([s*(x-.001),-.191+(x-.55)*.092,-.963,.0014,.019,.0019,s*.092])
    }
    // Staggered perforations on the speaker rails. The dark recessed sheet
    // below each rim is shared with the simple tier's slotted grille.
    for(let j=0;j<5;j++)for(let i=0;i<22;i++){
      dots.push([s*(.177+i*.0078+(j%2)*.0039),-.544-j*.0083,-.982,.0035,.0035,.004])
    }
    // Padded lower console side panels and hand grips.
    for(let i=0;i<9;i++)for(let j=0;j<52;j++){
      const x=.553+i*.009
      const round=Math.max(0,Math.abs(x-.579)-.017)
      const face=-.914+Math.sqrt(.061**2-round**2)
      pillows.push([s*x,-.631-.0107*j-(i%2)*.005,face-.0002,.0035,.0035,.005])
    }
    for(let j=0;j<4;j++)for(let i=0;i<9;i++){
      studs.push([s*(.338+i*.0095),-.626-j*.071,-.958])
    }
  }
  const relief=[[1.01,.006],[1.045,.008,.03],[1.06,.009,.05]]
  for(let i=0;i<=10;i++)relief.push([1.065,.010+i*.0014,.094])
  relief.push([1.05,.025,.05],[1.02,.026,.02],[.98,.027],[.90,.0275])
  deck(turned(relief,144,24),1,knobs)
  deck(turned([[.92,.025],[.93,.0265],[.91,.028],[.88,.029],[.83,.029],[.81,.028]],64),5,knobs)
  deck(turned([[.012,0],[.012,.001],[.011,.002],[.009,.0022],[.008,.001],[.007,0]],32),7,toggle)
  deck(turned([[.007,.001],[.0075,.002],[.007,.003],[.006,.0035],[.0066,.004],[.006,.005],[.005,.0054],[.0055,.0065],[.004,.007]],32),6,toggle)
  deck(new T.SphereGeometry(1,12,8),2,vents)
  deck(gasket(.007,.001,.002,.0011),2,lenses)
  deck(gasket(.040,.017,.007,.0015),2,sides.flatMap(s=>[.424,.634].map(x=>[s*x,-.191+(x-.55)*.092,-.974,1,1,1,s*.092])))
  deck(turned(eyelet,12),1,dots)
  const dials=sides.map(s=>[s*.79,-.35,-.988])
  deck(turned([[.096,-.013],[.097,-.011],[.096,-.009],[.094,-.007],[.092,-.0065],[.09,-.0065],[.088,-.008]],128),1,dials)
  deck(turned([[.089,-.007],[.089,-.005],[.088,-.0035],[.086,-.003],[.084,-.0032],[.083,-.004]],128),7,dials)
  lower(turned(eyelet,12),0,pillows)
  lower(new RoundedBoxGeometry(.005,.025,.006,2,.002),2,studs)
  const caps=[]
  for(let i=0;i<5;i++)for(let j=0;j<4;j++)caps.push([(i-2)*.062,-.619-j*.059,-.909])
  lower(gasket(.019,.017,.005,.0024),2,caps)
  const grips=[],leverGrips=[]
  for(const s of sides){
    for(let i=0;i<6;i++)leverGrips.push([s*.035,.172+i*.0086,.057,1,1,1,.033*s])
    for(let i=0;i<11;i++)grips.push([s*.024,.116+i*.010,.029,1,1,1,.14*s])
  }
  repeat(stick,material,new RoundedBoxGeometry(.012,.006,.009,2,.0027),6,grips)
  repeat(throttle,material,new RoundedBoxGeometry(.051,.004,.008,2,.0019),6,leverGrips)
  repeat(stick,material,turned(eyelet,32),7,[[-.038,.253,.047,.014,.014,.006]])
  repeat(stick,material,turned(relief,96,16),0,[[-.038,.253,.028,.010,.010,.84]])
  precision(cabin,material,deck,lower,repeat,turned,gasket)
  piping(cabin,material,bow,lower,repeat)
  controls(cabin,material,deck,lower,repeat,turned,gasket)
  return [base,consoleTrim,bow,stick,throttle,...cabin.pedals.map(p=>p.tread)]
}
