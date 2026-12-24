import * as T from 'three'

export function lettering(){
  const c=document.createElement('canvas')
  c.width=1024;c.height=512
  const g=c.getContext('2d')
  g.fillStyle='#14273b'
  g.font='italic 900 190px Helvetica Neue, Arial, sans-serif'
  g.textAlign='center'
  g.fillText('SKYARC',512,188,937)
  g.fillStyle='#f86517'
  g.fillRect(87,213,850,17)
  g.fillStyle='#162b43'
  g.font='bold 176px Menlo, monospace'
  g.fillText('SA-07',512,451,900)
  const t=new T.CanvasTexture(c);t.anisotropy=4;return t
}

// Construct the small items in local space and upload as one mesh. All use
// the same paint attribute as the native model, including the luminous parts.
export function fittings(){
  const pos=[],normal=[],paint=[],index=[]
  const graphite=[.074,.091,.116,2],silver=[.681,.704,.734,2],titanium=[.336,.372,.42,2]
  const rubber=[.043,.059,.063,1],amber=[1,.391,.028,1],navy=[.043,.086,.13,1]
  const cream=[.86,.83,.71,1],bronze=[.49,.361,.262,2]
  const cube=new T.BoxGeometry(),sphere=new T.SphereGeometry(1,20,12)
  const mat=new T.Matrix4(),q=new T.Quaternion(),norm=new T.Matrix3(),v=new T.Vector3()
  function add(g,col,x,y,z,w=1,h=1,d=1,rx=0,ry=0,rz=0){
    const at=pos.length/3
    mat.compose(new T.Vector3(x,y,z),q.setFromEuler(new T.Euler(rx,ry,rz)),new T.Vector3(w,h,d))
    norm.getNormalMatrix(mat)
    const a=g.attributes
    for(let i=0;i<a.position.count;i++){
      v.fromBufferAttribute(a.position,i).applyMatrix4(mat);pos.push(v.x,v.y,v.z)
      v.fromBufferAttribute(a.normal,i).applyNormalMatrix(norm);normal.push(v.x,v.y,v.z)
      paint.push(...col)
    }
    for(const i of g.index.array)index.push(i+at)
  }
  const box=(...args)=>add(cube,...args)
  function hoop(x,z,w,h,r,col,y=0){
    add(new T.TorusGeometry(1,r,6,48),col,x,y,z,w,h,w)
  }
  // Seat shell, padding, headrest, shoulder straps and instrument brow visible
  // through the separate glass mesh. These follow the original canopy contour.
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
    // Polished canopy bows, with a dark inner seal.
    for(const [z,w,h,y] of [[-3.5,.813,1.208,.61],[-1.22,.595,.626,.691]]){
      for(const r of [0,.038]){
        const points=[]
        for(let j=0;j<=30;j++){
          const a=.285+j*(Math.PI/2-.285)/30
          points.push(new T.Vector3(s*w*Math.cos(a),y+h*Math.sin(a),z+r))
        }
        add(new T.TubeGeometry(new T.CatmullRomCurve3(points),30,r?.012:.022,6,false),r?silver:graphite,0,0,0)
      }
    }
    // Recessed grille and blade edges.
    for(const [z,w,h,r,col] of [[-3.592,.438,.238,.052,titanium],[-3.594,.405,.211,.051,graphite]])hoop(s*1.14,z,w,h,r,col)
    for(let j=-5;j<=5;j++)box(graphite,s*1.14,j*.033,-3.602,.78*Math.sqrt(1-j*j/38),.013,.03)
    for(const [z,w,h,r,col] of [[5.52,.888,.767,.02,silver],[5.66,.851,.741,.025,bronze],[6.78,.765,.643,.03,graphite],[6.89,.767,.647,.017,silver],[7.137,.73,.60,.023,titanium],[7.12,.663,.546,.024,bronze],[6.805,.584,.474,.03,graphite],[6.63,.409,.333,.03,bronze]]){
      hoop(s,z,w,h,r,col)
    }
    // Segmented shielding, individual fasteners and vanes around each outlet.
    for(let j=0;j<32;j++){
      const a=2*Math.PI*j/32,co=Math.cos(a),si=Math.sin(a)
      box(j%2?graphite:titanium,s+.832*co,.714*si,6.185,.018,.049,1.038,0,-.071,a)
      box(j%2?silver:bronze,s+.762*co,.635*si,7.022,.027,.079,.173,0,0,a)
      box(graphite,s+.531*co,.416*si,6.76,.068,.038,.294,0,0,a)
      box(silver,s+.872*co,.752*si,5.602,.024,.024,.046,0,0,a)
    }
    // Cooling louvres over the spine, service covers and hinges.
    for(let i=0;i<9;i++){
      const z=1.44+i*.09
      box(graphite,s*.735,.874+i*.002,z,.288,.043,.048,0,-s*.16,s*.29)
      box(titanium,s*.735,.893+i*.002,z-.02,.288,.015,.016,0,-s*.16,s*.29)
    }
    for(const t of [.24,.46,.67,.808]){
      const x=s*(1.33+6.05*t)
      box(titanium,x,.024-.268*t,4.484-1.03*t,.078,.061,.221,0,s*.175)
    }
    add(sphere,[.968,.986,1,6],s*3.153,3.34,6.108,.067,.049,.119)
    box(s>0?[.07,1,.515,4]:[1,.038,.012,4],s*7.842,-.158,2.029,.142,.037,.18)
  }
  // Centreline fairings and beacon.
  add(sphere,titanium,0,.872,1.528,.129,.13,.47)
  add(sphere,[1,.107,.016,6],0,.984,1.572,.083,.066,.122)
  const g=new T.BufferGeometry()
  for(const [k,a,n] of [['position',pos,3],['normal',normal,3],['paint',paint,4]])g.setAttribute(k,new T.Float32BufferAttribute(a,n))
  g.setIndex(index)
  return g
}
