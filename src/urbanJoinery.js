import * as T from 'three'

// A kit is authored once, in local axes, then placed as a single instance.
// The x channel of the otherwise unused UVs carries each part's reflectance.
// This lets the guardrails, fans, columns and ribs share their vertex buffers
// across the whole city without allocating one matrix for every small fitting.
export function kit(draw){
  const position=[],normal=[],uv=[],index=[]
  const unit=new T.BoxGeometry(),drum=new T.CylinderGeometry(.5,.5,1,10)
  const m=new T.Matrix4(),normalMatrix=new T.Matrix3(),point=new T.Vector3()
  const rot=new T.Euler(),q=new T.Quaternion(),size=new T.Vector3()
  function piece(x,y,z,w,h,d,tone=1,yaw=0,pitch=0,round=false){
    const mesh=round?drum:unit
    m.compose(point.set(x,y,z),q.setFromEuler(rot.set(pitch,yaw,0,'YXZ')),size.set(w,h,d))
    normalMatrix.getNormalMatrix(m)
    const v0=position.length/3,a=mesh.attributes
    for(let j=0;j<a.position.count;j++){
      point.fromBufferAttribute(a.position,j).applyMatrix4(m)
      position.push(point.x,point.y,point.z)
      point.fromBufferAttribute(a.normal,j).applyNormalMatrix(normalMatrix)
      normal.push(point.x,point.y,point.z)
      uv.push(tone,0)
    }
    for(const k of mesh.index.array)index.push(v0+k)
  }
  draw(piece)
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(position,3))
  g.setAttribute('normal',new T.Float32BufferAttribute(normal,3))
  g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  g.setIndex(index)
  return g
}
const sides=[-1,1],tau=Math.PI*2
export const fittings={
  // A railing with open returns against the side walls, a raised handrail,
  // an offset middle rail and alternating thick and thin stanchions.
  balustrade:kit(p=>{
    p(0,.46,.45,1,.105,.09)
    p(0,-.055,.45,.982,.064,.056,.63)
    for(let i=-3;i<=3;i++){
      p(i*.163,0,.45,i%2?.011:.008,.966,.053,.84)
      if(i%2===0)p(i*.163,-.442,.45,.021,.096,.092,.62)
    }
    // Drip channel and two returns under the cap rail.
    p(0,.387,.451,.954,.036,.043,.479)
    for(const k of sides){
      p(k*.489,.46,0,.012,.105,.946)
      p(k*.489,0,-.455,.012,.982,.059,.82)
      p(k*.489,-.055,0,.009,.067,.87,.64)
      p(k*.489,-.397,.007,.013,.052,.874,.788)
      p(k*.489,.435,-.46,.022,.156,.094,.663)
    }
  }),
  // Each condenser has canted blades, a spindle and a grille brace.
  impeller:kit(p=>{
    for(let j=0;j<7;j++){
      const a=j*tau/7
      p(.293*Math.sin(a),-.125,.293*Math.cos(a),.127,.152,.324,.65+.041*j,a,.032)
    }
    p(0,-.06,0,.275,.667,.275,1,0,0,true)
    p(0,.368,0,.967,.135,.037,.62)
    p(0,.364,0,.037,.129,.967,.62)
    p(0,.331,0,.139,.117,.139,.74,0,0,true)
    // Surround the grille with a segmented retaining ring and four lugs.
    for(let j=0;j<16;j++){
      const a=j*tau/16
      p(.463*Math.sin(a),.269,.463*Math.cos(a),.187,.097,.039,.784,a)
      if(j%4===0)p(.432*Math.sin(a),.431,.432*Math.cos(a),.042,.044,.042,1,0,0,true)
    }
  }),
  arcade:kit(p=>{
    p(0,-.442,0,.84,.116,.84,.63)
    p(0,-.354,0,.662,.061,.662,.81)
    p(0,-.008,0,.508,.656,.508,.98,0,0,true)
    // Raised reeds cast narrow shadows along the polygonal column.
    for(let j=0;j<10;j++){
      const a=tau*(j+.5)/10
      p(.237*Math.sin(a),-.011,.237*Math.cos(a),.051,.573,.072,.781,a)
    }
    for(const k of sides){
      p(0,k*.303-.008,0,.595,.032,.595,.91,0,0,true)
      p(0,k*.272-.009,0,.552,.018,.552,.731,0,0,true)
    }
    p(0,.339,0,.67,.066,.67,.77)
    p(0,.417,0,.823,.091,.823,.95)
    p(0,.479,0,.991,.041,.991,1.12)
  }),
  // Stone buttresses have an inset panel and a projecting cornice.
  pilaster:kit(p=>{
    p(0,0,-.21,.94,1,.542,.77)
    for(const k of sides)p(k*.371,0,.063,.192,.963,.725)
    p(0,.46,.021,1,.051,.96,1.11)
    p(0,-.458,0,.994,.083,.882,.92)
    p(0,.422,.091,.93,.016,.801,.78)
    // Two ribs on the stone face define a deep central reveal.
    for(const k of sides){
      p(k*.214,0,.011,.054,.823,.193,.893)
      p(k*.332,.371,.393,.119,.073,.158,1.082)
      p(k*.341,-.386,.391,.174,.061,.165,.674)
    }
  }),
  // Narrow aluminium fins over a dark reveal.
  mullion:kit(p=>{
    p(0,0,-.346,.914,.993,.29,.32)
    p(0,0,.114,.233,.997,.681,.83)
    p(0,0,.398,.698,1,.196)
    for(const k of sides){
      p(k*.178,0,.265,.063,.988,.162,.522)
      p(k*.318,0,-.158,.157,.987,.141,.611)
    }
  }),
  // A masonry dormer with jambs, a deep blue-grey skylight and a cap.
  dormer:kit(p=>{
    p(-.395,.005,0,.187,.871,.82,.83)
    p(.395,.005,0,.187,.871,.82,.83)
    p(0,.025,.287,.62,.72,.093,.218)
    p(0,.012,.371,.055,.714,.074,.94)
    p(0,-.411,.128,1,.165,.76,.602)
    p(0,.416,0,1.08,.157,1.01)
    p(0,.137,.366,.637,.046,.072,.717)
    p(0,-.31,.433,.843,.044,.179,1.09,0,.085)
    p(0,.33,.455,.995,.038,.108,.652)
    for(const k of sides){
      p(k*.304,.005,.38,.039,.657,.096,.991)
      p(k*.346,-.393,.443,.094,.17,.154,.704)
      p(k*.212,.492,-.002,.046,.038,1.04,.771)
    }
  })
}
