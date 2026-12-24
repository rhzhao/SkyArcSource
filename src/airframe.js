import * as T from 'three'
import {curvedSurface} from './livery-curves.js'
export {lettering} from './livery.js'

// All fixed trim uses the exported airframe's local coordinates and is batched
// in a single draw. The fourth channel selects the aircraft shader finish.
const graphite=[.074,.091,.116,2],silver=[.681,.704,.734,2],titanium=[.336,.372,.42,2]
const rubber=[.043,.059,.063,1],amber=[1,.391,.028,1],navy=[.043,.086,.13,1]
const cream=[.86,.83,.71,1],bronze=[.49,.361,.262,2],carbon=[.022,.029,.042,2]
const hotCeramic=[1,.477,.107,8]
const tau=2*Math.PI
const cube=new T.BoxGeometry(),sphere=new T.SphereGeometry(1,44,24)
const button=new T.SphereGeometry(1,16,8)
const ring=new T.TorusGeometry(1,.022,12,112)
const bead=new T.TorusGeometry(1,.011,8,80)
const inset=new T.TorusGeometry(1,.09,6,16)
const hex=new T.CylinderGeometry(1,1,1,6)
function batch(){
  const pos=[],normal=[],paint=[],index=[]
  const mat=new T.Matrix4(),q=new T.Quaternion(),norm=new T.Matrix3(),v=new T.Vector3()
  function add(g,col,x,y,z,w=1,h=1,d=1,rx=0,ry=0,rz=0){
    const at=pos.length/3
    mat.compose(new T.Vector3(x,y,z),q.setFromEuler(new T.Euler(rx,ry,rz)),new T.Vector3(w,h,d))
    norm.getNormalMatrix(mat)
    const a=g.attributes
    for(let i=0;i<a.position.count;i++){
      v.fromBufferAttribute(a.position,i).applyMatrix4(mat);pos.push(v.x,v.y,v.z)
      v.fromBufferAttribute(a.normal,i).applyNormalMatrix(norm);normal.push(v.x,v.y,v.z)
      if(col)paint.push(...col)
      else{
        const c=a.paint
        // The source rubber finish uses the same ID as the new strobes.
        paint.push(c.getX(i),c.getY(i),c.getZ(i),c.getW(i)===6?7:c.getW(i))
      }
    }
    for(const i of g.index.array)index.push(i+at)
  }
  const box=(...args)=>add(cube,...args)
  // Separate normals per strip facet catch the light along folded edges.
  const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3()
  function quad(col,p0,p1,p2,p3){
    const at=pos.length/3
    c.fromArray(p0)
    a.fromArray(p1).sub(c).cross(b.fromArray(p3).sub(c)).normalize()
    for(const p of [p0,p1,p2,p3]){
      pos.push(...p);normal.push(a.x,a.y,a.z);paint.push(...col)
    }
    index.push(at,at+1,at+2,at,at+2,at+3)
  }
  function tube(col,r,points,res=points.length-1){
    const line=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)))
    add(new T.TubeGeometry(line,res,r,12,false),col,0,0,0)
  }
  function finish(){
    const g=new T.BufferGeometry()
    for(const [k,data,n] of [['position',pos,3],['normal',normal,3],['paint',paint,4]])g.setAttribute(k,new T.Float32BufferAttribute(data,n))
    g.setIndex(index)
    return g
  }
  return {add,box,quad,tube,finish}
}

function nacelle({add,quad},s){
  // The intake and outlet are both elliptical, with different centre lines.
  const ellipse=(x,w,h,z,a)=>[x+w*Math.cos(a),h*Math.sin(a),z]
  for(const [z,w,h,col] of [[-3.585,.448,.255,titanium],[-3.61,.418,.224,graphite],[-3.626,.396,.21,silver]]){
    add(ring,col,1.14*s,0,z,w,h,w)
  }
  // A dark well behind the swept fan keeps the spaces between blades visible.
  add(sphere,carbon,1.14*s,0,-3.588,.435,.232,.027)
  for(let j=0;j<19;j++){
    const a=tau*j/19
    const tip=t=>ellipse(1.14*s,.394,.209,-3.617,a+t)
    const root=t=>ellipse(1.14*s,.086,.055,-3.675,a+t)
    quad(j%3?graphite:titanium,root(0),root(.22),tip(.52),tip(.27))
    quad(silver,root(.22),root(.26),tip(.56),tip(.52))
  }
  add(sphere,titanium,1.14*s,0,-3.664,.092,.065,.092)
  for(const [z,w,h,col] of [[5.46,.893,.783,silver],[5.59,.891,.778,graphite],
    [5.665,.887,.764,bronze],[6.755,.791,.662,graphite],[6.804,.785,.658,silver],
    [6.876,.777,.649,bronze],[7.136,.737,.606,titanium],[7.14,.663,.546,silver],
    [7.06,.646,.525,bronze],[6.786,.562,.458,graphite],[6.63,.414,.334,bronze]]){
    add(ring,col,s,0,z,w,h,w)
  }
  // Crown each plate with a ridge, leaving a narrow gap down both sides.
  // The lip returns inside the cowling, where a second ring of vanes sits.
  const count=32,step=tau/count
  for(let j=0;j<count;j++){
    const p=(a,w,h,z)=>ellipse(s,w,h,z,step*(j+a))
    const row=(w,h,z,r)=>[p(.03,w,h,z),p(.15,w+r,h+r,z),p(.74,w+r,h+r,z),p(.96,w,h,z)]
    // Brushed collar and alternating enamel alignment marks at the shoulder.
    const tag=j%8===0?amber:j%4===0?silver:graphite
    quad(tag,p(.18,.897,.787,5.365),p(.79,.897,.787,5.365),
      p(.79,.897,.787,5.431),p(.18,.897,.787,5.431))
    // Recessed ceramic lining. Light catches the two chamfers differently
    // as the camera crosses the nozzle, with a dark kerf between segments.
    const arc=(w,h,z)=>[p(.074,w,h,z),p(.91,w,h,z)]
    const bands=[arc(.656,.534,7.137),arc(.65,.529,7.158),arc(.623,.506,7.158),
      arc(.607,.494,7.145),arc(.595,.484,7.112),arc(.593,.48,7.036),arc(.558,.456,6.923)]
    const coatings=[titanium,j%4?graphite:bronze,silver,carbon,hotCeramic,graphite]
    for(let k=0;k<coatings.length;k++){
      quad(coatings[k],bands[k][0],bands[k][1],bands[k+1][1],bands[k+1][0])
    }
    quad(hotCeramic,p(.26,.624,.507,7.159),p(.60,.624,.507,7.159),
      p(.60,.649,.53,7.159),p(.26,.649,.53,7.159))
    const rows=[row(.866,.752,5.64,.018),row(.85,.735,5.875,.029),
      row(.777,.655,6.72,.019),row(.768,.637,6.81,.011),
      row(.749,.617,7.087,.013),row(.729,.601,7.144,.006),row(.669,.547,7.142,.003),
      row(.652,.533,7.052,.004),row(.565,.461,6.747,.006)]
    for(let i=1;i<rows.length;i++){
      const prev=rows[i-1],next=rows[i]
      const face=[null,bronze,j%4?titanium:graphite,graphite,j%2?titanium:bronze,graphite,silver,bronze,graphite][i]
      for(let k=0;k<3;k++)quad(k===1?face:k===0?titanium:graphite,prev[k],prev[k+1],next[k+1],next[k])
    }
    // Raised ribs taper into the outer plates. A small bronze shoulder
    // surrounds the channel so the rib reads in both sun and silhouette.
    const base=p(.38,.865,.742,5.93),crest=p(.445,.867,.746,5.93)
    const tip=p(.445,.801,.679,6.65)
    quad(bronze,base,crest,tip,p(.399,.797,.674,6.65))
    quad(graphite,crest,p(.522,.865,.742,5.93),p(.494,.797,.674,6.65),tip)
    const stud=p(.46,.876,.763,5.784)
    // The countersunk washer follows the elliptical shell normal.
    const angle=step*(j+.46)
    const roll=Math.atan2(Math.sin(angle)/.763,Math.cos(angle)/.876)
    add(inset,graphite,...stud,.03,.03,.03,-Math.PI/2,Math.PI/2-roll,0)
    add(button,silver,...stud,.02,.02,.025)
    add(hex,graphite,...p(.46,.896,.783,5.784),.009,.006,.009,0,0,roll-Math.PI/2)
    quad(carbon,p(0,.533,.428,6.575),p(.45,.533,.428,6.575),p(1.1,.565,.46,6.827),p(.68,.565,.46,6.827))
    quad(bronze,p(.68,.565,.46,6.827),p(1.1,.565,.46,6.827),p(1.08,.511,.412,6.84),p(.84,.511,.412,6.84))
    // Dark blades cut into the emissive disk and divide the outer light ring.
    quad(graphite,p(0,.21,.17,6.61),p(.17,.21,.17,6.61),p(.71,.482,.394,6.552),p(.43,.482,.394,6.552))
  }
  add(sphere,bronze,s,0,6.554,.183,.148,.194)
  add(ring,[.91,.38,.08,5],s,0,6.595,.194,.154,.29)
}

function trim({add,box,tube,quad},s){
  // A shallow rolled wingtip follows the actual tapered outer edge. A low
  // raised cap wraps each tail, terminating at the inset position light.
  const stations=[[1.756,7.946,-.16,0],[1.947,7.888,-.143,.044],[2.484,7.707,-.142,.14],
    [2.824,7.593,-.172,.202],[3.09,7.51,-.202,.148],[3.32,7.428,-.236,.035]]
  let last
  for(const [z,x,y,r] of stations){
    const row=[[s*(x-.067),y-.014,z],[s*(x-.006),y+.024,z],[s*(x+.04*r),y+.032+r,z+.32*r],
      [s*(x+.02+.04*r),y+.025+r,z+.32*r],[s*(x+.021),y-.009,z]]
    if(last)for(let j=0;j<4;j++)quad([graphite,navy,amber,titanium][j],last[j],last[j+1],row[j+1],row[j])
    last=row
  }
  add(sphere,graphite,s*7.904,-.132,1.924,.085,.056,.226,0,-s*.315)
  add(sphere,s>0?[.075,1,.528,4]:[1,.052,.019,4],s*7.939,-.119,1.902,.064,.051,.156,0,-s*.315)
  add(sphere,navy,s*3.142,3.336,5.366,.085,.054,.904)
  add(sphere,titanium,s*3.144,3.357,5.913,.087,.05,.3)
  add(button,[.968,.986,1,6],s*3.151,3.373,6.136,.073,.056,.103)
  for(const t of [.24,.46,.67,.808]){
    const x=s*(1.33+6.05*t),z=4.484-1.03*t
    add(button,titanium,x,.034-.268*t,z,.047,.039,.169,0,s*.175)
    box(graphite,x,.039-.268*t,z,.022,.04,.14,0,s*.175)
  }
  // Streamlined vent bezels and paired slats sit on the nacelle shoulders.
  add(sphere,graphite,s*1.154,.826,2.257,.254,.066,.671,-.016)
  for(let i=0;i<11;i++){
    const t=(i-5)*.18,z=2.257+t*.637,w=.43*Math.sqrt(1-t*t)
    const y=.832+.062*Math.sqrt(1-t*t)+t*.008
    box(carbon,s*1.154,y,z,w,.024,.066,0,-s*.104)
    box(titanium,s*1.154,y+.014,z-.014,w,.014,.027,.27,-s*.104)
  }
  // A flush cover inside the painted maintenance hatch, with quarter
  // turn latch and a twin ring that follows the slope of each fairing.
  add(sphere,graphite,s*1.11,.849,3.956,.136,.015,.136,.046)
  add(ring,titanium,s*1.11,.86,3.956,.121,.121,.14,Math.PI/2+.04)
  add(bead,silver,s*1.11,.865,3.956,.093,.093,.116,Math.PI/2+.04)
  box(bronze,s*1.11,.868,3.956,.115,.012,.025,.042,s*.41)
  tube(titanium,.013,[[s*.218,.926,1.025],[s*.227,.889,1.59],[s*.219,.842,2.25],[s*.155,.784,2.87]],13)
}

function canopyRail({tube,add},s){
  const edge=[[.548,.706,-5.56],[.664,.776,-5.11],[.744,.846,-4.57],
    [.788,.889,-3.92],[.802,.913,-3.30],[.789,.912,-2.73],[.75,.889,-2.16],
    [.671,.857,-1.57],[.552,.84,-1.07]]
  const line=(x,y)=>edge.map(([w,h,z])=>[s*(w+x),h+y,z])
  tube(graphite,.027,line(.005,.001),72)
  tube(silver,.012,line(.018,.022),72)
  tube(bronze,.007,line(.023,-.013),72)
  // Flush clasps and recessed bolt heads along the weather seal.
  for(const [w,h,z] of edge){
    add(button,titanium,s*(w+.02),h,z,.033,.036,.065)
    add(inset,carbon,s*(w+.051),h,z,.015,.015,.015,0,Math.PI/2)
    add(hex,silver,s*(w+.052),h,z,.011,.007,.011,0,0,Math.PI/2)
  }
  // Padded seat piping visible through the canopy.
  tube(cream,.012,[[s*.248,1.075,-2.706],[s*.253,1.27,-2.67],
    [s*.214,1.434,-2.609],[s*.102,1.529,-2.561],[0,1.546,-2.557]],29)
}

export function fittings(){
  const g=batch(),{add,box,tube}=g
  // Interior and weather seals are seen through the separately glazed shell.
  box(rubber,0,1.07,-2.58,.71,.5,.25,-.22)
  box(graphite,0,1.36,-2.47,.54,.34,.19,-.22)
  add(sphere,navy,0,1.42,-2.535,.257,.16,.158)
  add(sphere,graphite,0,1.022,-4.615,.518,.233,.61)
  box(titanium,0,1.254,-4.48,.43,.034,.23,.23)
  for(const s of [-1,1]){
    box(cream,s*.18,1.158,-2.81,.07,.39,.049,-.24,.08,.22*s)
    box(amber,s*.169,1.217,-2.801,.071,.083,.052,-.24,0,s*.22)
    box(navy,s*.494,.963,-3.364,.241,.19,1.69)
    for(let i=0;i<12;i++)box(i%5?silver:amber,s*.472,1.064,-4.04+.111*i,.076,.018,.041)
    for(const [z,w,h,y] of [[-3.5,.813,1.208,.61],[-1.22,.595,.626,.691]]){
      for(const r of [0,.038]){
        const points=[]
        for(let j=0;j<=30;j++){
          const a=.285+j*(Math.PI/2-.285)/30
          points.push([s*w*Math.cos(a),y+h*Math.sin(a),z+r])
        }
        tube(r?silver:graphite,r?.012:.022,points,48)
      }
    }
    canopyRail(g,s)
    nacelle(g,s)
    trim(g,s)
  }
  add(sphere,titanium,0,.912,1.528,.129,.099,.47)
  add(sphere,[1,.107,.016,6],0,1.001,1.572,.083,.065,.122)
  return g.finish()
}

// gear.mesh stores three identical vertex layouts in nose/left/right order.
// Vertices 0..1299 are the rolling assembly. The remainder forms the linkage.
export function wheels(hull,material){
  const group=new T.Group(),stride=hull.attributes.position.count/3
  const indices=hull.index.array
  for(const s of [0,-1,1]){
    const axisX=1.87*s,axisY=s?-1.6:-1.7,axisZ=s?2.35:-4.65
    const pivot=new T.Vector3(s*1.4,-.27,axisZ)
    const hub=new T.Vector3(axisX,axisY,axisZ)
    const offset=group.children.length*stride
    const leg=new T.Group()
    leg.position.copy(pivot)
    leg.position.x+=s*.3;leg.position.z-=s?1.33:.48
    for(const rolling of [false,true]){
      const part=new T.BufferGeometry(),ix=[]
      const lo=offset+(rolling?0:1300),hi=offset+(rolling?1300:stride)
      for(const [key,a] of Object.entries(hull.attributes)){
        part.setAttribute(key,new T.BufferAttribute(a.array.subarray(lo*a.itemSize,hi*a.itemSize),a.itemSize))
      }
      for(const i of indices)if(i>=lo&&i<hi)ix.push(i-lo)
      part.setIndex(ix)
      const g=batch()
      g.add(curvedSurface(part),null,0,0,0)
      if(rolling){
        const r=s?.4:.3
        for(const side of [-1,1]){
          const x=axisX+side*r*.389
          g.add(ring,bronze,x,axisY,axisZ,.55*r,.55*r,.55*r,0,Math.PI/2)
          // Raised tyre beads, a turned alloy rim and an inner hub recess.
          for(const [radius,offset,col] of [[.793,.379,[.031,.038,.046,7]],
            [.636,.381,[.063,.069,.074,7]],[.517,.395,silver],[.344,.397,graphite]]){
            g.add(bead,col,axisX+side*r*offset,axisY,axisZ,radius*r,radius*r,radius*r,0,Math.PI/2)
          }
          g.add(button,graphite,axisX+side*r*.437,axisY,axisZ,.017,.156*r,.156*r)
          for(let j=0;j<8;j++){
            const a=tau*j/8
            const y=axisY+r*.403*Math.cos(a),z=axisZ+r*.403*Math.sin(a)
            g.add(inset,graphite,x+side*.006,y,z,.019,.019,.019,0,Math.PI/2)
            g.add(hex,j===0?amber:titanium,x+side*.009,y,z,.014,.023,.014,0,0,Math.PI/2)
            g.add(button,silver,x+side*.02,y,z,.003,.008,.008)
          }
        }
      }else{
        const x=s?1.56*s:.07,y=s?-.978:-1.017
        g.tube(graphite,.022,[[x,-.57,axisZ+.18],[x,y,axisZ+.173],[x+.066,y-.25,axisZ+.128],
          [axisX+(s?-s:1)*.185,axisY,axisZ+.04]],12)
        g.add(ring,bronze,x,y,axisZ,.129,.129,.31,Math.PI/2)
        if(!s){
          g.add(button,graphite,x,y+.15,axisZ-.142,.108,.108,.118)
          g.add(button,[1,.895,.67,4],x,y+.15,axisZ-.223,.087,.087,.049)
        }
      }
      const centre=rolling?hub:pivot
      const mesh=new T.Mesh(g.finish().translate(-centre.x,-centre.y,-centre.z),material)
      mesh.position.copy(centre).sub(pivot)
      mesh.layers.enable(1)
      leg.add(mesh)
    }
    group.add(leg)
  }
  return group
}
