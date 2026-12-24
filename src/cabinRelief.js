import * as T from 'three'
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js'
import {instruments} from './cabinInstruments.js'

// One warp and one weft pass through each cell. Their flattened cross
// sections travel over and under the opposite yarn, meeting the neighbour
// with matching height and slope. Both orientations share a pair of buffers.
function crossing(phase){
  const pos=[],uv=[],ix=[]
  const steps=14,sides=10
  for(let axis=0;axis<2;axis++){
    const offset=pos.length/3
    for(let i=0;i<=steps;i++){
      const u=i/steps-.5
      const z=(axis?-phase:phase)*.54*Math.cos(u*Math.PI)
      for(let k=0;k<sides;k++){
        const a=k*2*Math.PI/sides
        const w=.495*Math.cos(a)
        pos.push(axis?-w:u,axis?u:w,z+.405*Math.sin(a))
        uv.push(k/sides*.12,(u+.5)*.054)
        if(i===steps)continue
        const b=offset+i*sides+k,c=offset+i*sides+(k+1)%sides
        ix.push(b,c,b+sides,c,c+sides,b+sides)
      }
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
  g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  g.setIndex(ix);g.computeVertexNormals();return g
}

function textiles(cabin,material,repeat){
  const upper=new T.Group(),lower=new T.Group()
  upper.name='Glare shield fabric';lower.name='Console upholstery'
  cabin.dash.add(upper);cabin.lower.add(lower)
  const pads=[[],[]],cushions=[[],[]]
  function lay(rows,cols,group,place){
    for(let i=0;i<rows;i++)for(let j=0;j<cols;j++){
      const p=place(j-(cols-1)*.5,i-(rows-1)*.5)
      if(p)group[(i+j)%2].push(p)
    }
  }
  // Openings for the two glass supports are cut out of the fabric itself.
  lay(24,128,pads,(i,j)=>{
    const x=i*.00535,z=-1.035+j*.009
    if(Math.abs(Math.abs(x)-.239)<.023&&Math.abs(z+1.056)<.083)return
    return [x,-.1317,z,.00535,.009,.00084,0,-Math.PI/2]
  })
  for(const sign of [-1,1]){
    lay(11,54,pads,(i,j)=>{
      const x=.529+i*.00535
      return [sign*x,-.1485+(x-.55)*.092,-1.061+j*.009,.00535,.009,.00084,sign*.092,-Math.PI/2]
    })
    // Side pads sit outside the active controls and below the radio panel.
    lay(59,26,cushions,(i,j)=>[
      sign*.402+i*.0062,-1.134+j*.0066,-.930,.0062,.0066,.00115
    ])
  }
  for(let i=0;i<2;i++){
    const cell=crossing(i===0?1:-1)
    repeat(upper,material,cell,i?6:0,pads[i])
    repeat(lower,material,cell,i?6:0,cushions[i])
  }
  return [upper,lower]
}

// A moulded, rolled edge around each hexagon, opening onto a dark recess.
function grille(x,y,z,cols,rows,pitch,angle,list){
  const ca=Math.cos(angle),sa=Math.sin(angle)
  for(let j=0;j<rows;j++)for(let i=0;i<cols-(j%2);i++){
    const dx=(i-(cols-1)*.5+(j%2)*.5)*pitch
    const dy=(j-(rows-1)*.5)*pitch*.866
    const r=pitch*.56
    list.push([x+dx*ca-dy*sa,y+dy*ca+dx*sa,z,r,r,r,angle])
  }
}

export function precision(cabin,material,deck,lower,repeat,turned,gasket){
  const rims=[],flutes=[],indices=[],ports=[],slots=[],keys=[],lenses=[],bands=[]
  for(const {x,y,z,r,name} of instruments){
    rims.push([x,y,z,r,r,r])
    const count=r>.05?72:44
    for(let i=0;i<count;i++){
      const a=i*2*Math.PI/count
      flutes.push([x+Math.sin(a)*r*1.147,y+Math.cos(a)*r*1.147,z-.089*r,
        r,r,r,-a])
    }
    const divisions=name==='roll'||name==='heading'?36:20
    for(let j=0;j<divisions+(divisions===20?1:0);j++){
      const a=divisions===20?j*.24-2.4:j*Math.PI/18
      indices.push([x+r*1.052*Math.sin(a),y+r*1.052*Math.cos(a),z-.010*r,
        r,r*(j%5?.6:1),r,-a])
    }
  }
  // Distinct black seal, machined brass lip and the outer knurled ring.
  deck(turned([[1.24,-.224],[1.23,-.18],[1.21,-.145],[1.195,-.136],[1.19,-.093],
    [1.17,-.083],[1.15,-.08],[1.12,-.081],[1.108,-.087],[1.10,-.12]],160),0,rims)
  deck(turned([[1.109,-.074],[1.1,-.052],[1.09,-.03],[1.082,-.019],[1.065,-.013],
    [1.04,-.012],[1.025,-.017],[1.01,-.026],[1.,-.04]],144),6,rims)
  deck(turned([[1.011,-.037],[1.009,-.016],[1.004,.002],[1.,.005],[.993,.005],
    [.988,.0],[.986,-.023]],160),7,rims)
  deck(new RoundedBoxGeometry(.026,.062,.045,1,.011),1,flutes)
  deck(new RoundedBoxGeometry(.021,.045,.012,1,.005),2,indices)
  for(const sign of [-1,1]){
    for(const mid of [.424,.634]){
      grille(sign*mid,-.191+(mid-.55)*.092,-.973,15,7,.0059,sign*.092,ports)
    }
    grille(sign*.526,-.574,-.994,38,6,.0061,0,ports)
    for(let j=0;j<6;j++)slots.push([sign*(.72+j*.05),-.52,-.98])
    for(let j=0;j<4;j++)lenses.push([sign*(.2095+j*.013),-.196,-.891])
    for(let j=0;j<3;j++)for(let k=0;k<6;k++){
      keys.push([(j-1)*.45+sign*.202,(j===1?-.363:-.377)+.107-k*.042,-.974])
    }
    for(let i=0;i<4;i++){
      bands.push([sign*.391,-.626-i*.071,-.982])
    }
  }
  deck(turned([[1,-.28],[1,-.08],[.99,.09],[.957,.137],[.894,.15],
    [.824,.124],[.805,.054],[.78,-.24]],6),1,ports)
  deck(gasket(.016,.025,.005,.0013),1,slots)
  deck(gasket(.0028,.006,.002,.0008),2,lenses)
  deck(gasket(.0055,.007,.0032,.00075),2,keys)
  lower(gasket(.114,.011,.012,.003),1,bands)
  const lacing=[],dots=[]
  for(const s of [-1,1]){
    for(const sign of [-1,1]){
      for(let j=0;j<41;j++)lacing.push([s*.402+sign*.09,-.942-.0096*j,-.93,1,1,1,1.42])
    }
    for(let i=0;i<9;i++)for(let j=0;j<13;j++){
      dots.push([s*.146+(i-4)*.017,-1.19+(j-6)*.018,-.888])
    }
  }
  const tie=new T.QuadraticBezierCurve3(new T.Vector3(-.0037,0,-.001),
    new T.Vector3(0,0,.0025),new T.Vector3(.0037,0,-.001))
  lower(new T.TubeGeometry(tie,9,.001,8,false),7,lacing)
  const studs=turned([[.0076,-.002],[.0075,.001],[.0069,.002],[.005,.0025],[.0048,.002],
    [.004,.001],[.0039,-.0017]],12)
  for(const foot of cabin.pedals)repeat(foot.tread,material,studs,1,dots.filter(p=>foot.side*p[0]>0))
  cabin.weave=textiles(cabin,material,repeat)
}

// Four continuous plies run between each pair of retaining clips. Each
// section shares the same local curve, fitted to the tangent of the bow.
export function piping(cabin,material,bow,lower,repeat){
  const clips=[],edges=[],cords=[[],[]],welts=[[],[]]
  const curve=[]
  for(let j=0;j<=60;j++){
    const a=j*Math.PI/6
    curve.push(new T.Vector3(.00162*Math.sin(a),.04*(j/60-.5),.00162*Math.cos(a)))
  }
  const strand=new T.TubeGeometry(new T.CatmullRomCurve3(curve),60,.00110,8)
  for(const path of cabin.bowPaths){
    for(let i=0;i<32;i++){
      const p=path.getPointAt(.088+i*.019),q=path.getPointAt(.088+(i+1)*.019)
      const u=q.clone().sub(p),length=u.length()
      const azimuth=-Math.atan2(u.x,u.y),tilt=Math.asin(u.z/length)
      const mid=q.clone().lerp(p,.5)
      for(const s of [-1,1]){
        const x=mid.x+s*.019*Math.cos(azimuth),y=mid.y+s*.019*Math.sin(azimuth)
        for(let j=0;j<4;j++)cords[j%2].push([x,y,mid.z+.038,1,length/.04,1,azimuth,tilt,j*Math.PI/2])
        if(i%4===0)clips.push([x,y,mid.z+.038,1,1,1,azimuth,tilt])
      }
    }
  }
  for(const s of [-1,1])for(const side of [-1,1]){
    const x=s*.402+side*.099
    for(let k=0;k<10;k++){
      for(let j=0;j<4;j++)welts[j%2].push([x,-.954-k*.04,-.931,1,1,1,0,0,j*Math.PI/2])
    }
    for(const y of [-.937,-1.331])edges.push([x,y,-.931])
  }
  for(let i=0;i<2;i++){
    repeat(bow,material,i?strand.clone():strand,i?0:1,cords[i])
    lower(i?strand.clone():strand,i?0:1,welts[i])
  }
  repeat(bow,material,new RoundedBoxGeometry(.012,.010,.010,2,.003),7,clips)
  lower(new RoundedBoxGeometry(.014,.015,.009,2,.004),2,edges)
}

// Retaining springs, rubber bellows and grip ridges use actual relief.
// A circumferential boot conceals each joint throughout the stick travel.
export function controls(cabin,material,deck,lower,repeat,turned,gasket){
  const rings=[],collars=[],rockers=[],clasps=[],guards=[]
  const ribs=[]
  for(const s of [-1,1]){
    for(let i=0;i<5;i++){
      const x=s*(.722+i*.038),y=-.21+i*.009
      collars.push([x,y,-.944])
      for(let k=0;k<10;k++){
        const a=k*Math.PI/5
        clasps.push([x+Math.sin(a)*.012,y+Math.cos(a)*.012,-.939,1,1,1,-a])
      }
    }
    for(let k=0;k<6;k++){
      const x=s*(.72+k*.05)
      for(let i=0;i<6;i++){
        rockers.push([x+(i-2.5)*.004,-.516,-.9695,1,1,1,.08*s])
      }
    }
    for(let k=0;k<3;k++){
      const x=k===2?s*.962:s*(.283+.05*k),y=k===2?-.414:-.198
      const z=k===2?-1.006:-.971,r=k===2?.03:.018
      rings.push([x,y,z,r,r,1])
    }
    for(let j=0;j<4;j++){
      for(let i=0;i<12;i++){
        ribs.push([s*.391+(i-5.5)*.015,-.638-j*.071,-.981])
      }
    }
    for(let i=0;i<3;i++)for(let j=0;j<6;j++){
      guards.push([(i-1)*.45+s*.202,(i===1?-.363:-.377)+.107-.042*j,-.974])
    }
  }
  deck(turned([[.014,-.002],[.0145,0],[.014,.002],[.013,.003],[.012,.0035],[.011,.002]],24),1,collars)
  deck(new RoundedBoxGeometry(.0017,.003,.0025,1,.0007),5,clasps)
  deck(new RoundedBoxGeometry(.002,.011,.003,1,.0008),1,rockers)
  deck(gasket(.008,.010,.003,.0014),6,guards)
  deck(turned([[.79,.029],[.78,.031],[.736,.0317],[.70,.031],[.695,.030],[.682,.029]],80),1,rings)
  lower(new RoundedBoxGeometry(.010,.006,.004,1,.0015),1,ribs)
  const boot=[]
  for(let i=0;i<8;i++){
    const y=.008*i,r=.064-.0037*i
    boot.push([r-.008,y],[r-.002,y+.002],[r,y+.004],[r-.002,y+.006])
  }
  const rubber=new T.LatheGeometry(boot.map(([x,y])=>new T.Vector2(x,y)),64)
  lower(rubber,6,[[.265,-.985,-.873],[-.266,-.91,-.786,1.2,.79,1]])
  const cutouts=[]
  for(const s of [-1,1]){
    for(let j=0;j<4;j++)for(let k=0;k<5;k++){
      const x=s*.146+(k-2)*.029
      cutouts.push([x,-1.343,-.853+j*.012])
    }
  }
  const pad=new RoundedBoxGeometry(.024,.011,.007,1,.002)
  for(const foot of cabin.pedals)repeat(foot.tread,material,pad,6,cutouts.filter(p=>foot.side*p[0]>0))
}
