import {kit} from './urbanJoinery.js'

// Window banks are assembled as a group of four bays. All dimensions below
// are fractions of one bay's width, floor height and projecting depth.
// The back is always local -Z, so the same bank works on all elevations.
const sides=[-1,1]
function bank(build){
  return kit(part=>{
    for(let i=0;i<4;i++){
      const piece=(x,y,z,w,h,d,c,angle=0)=>part((x+i-1.5)*.25,y,z-.5,w*.25,h,d,c,0,angle)
      build(piece,i)
    }
  })
}
export const joinery={
  stoneWindow:bank((p,i)=>{
    // Lintel with a projecting keystone, recessed sash, drip edge and
    // sill carried by two projecting consoles.
    for(const sign of sides){
      p(.326*sign,0,.131,.071,.71,.315,.863)
      p(.278*sign,-.015,.058,.026,.671,.169,.356)
      p(.222*sign,-.403,.291,.076,.119,.532,.724)
      p(.222*sign,-.435,.125,.114,.073,.293,.86)
      p(.096*sign,.206,.129,.019,.183,.136,.422)
    }
    p(0,.345,.198,.782,.099,.478,.996)
    p(0,.361,.267,.139,.15,.603,1.084)
    p(0,-.342,.331,.781,.078,.749,1.027)
    p(0,-.381,.669,.744,.021,.086,.6)
    p(0,.121,.156,.553,.033,.183,.493)
    p(0,-.093,.166,.023,.393,.159,.519)
    if(i===0||i===3){
      p(0,-.177,.705,.615,.029,.072,.47)
      for(const k of [-2,-1,0,1,2])p(k*.137,-.245,.705,.014,.151,.041,.34)
    }
  }),
  veil:bank((p,i)=>{
    // Recessed glazing joint, its pressure cap and the fastened carriers
    // for an inclined exterior sunshade.
    p(-.482,0,.084,.047,.982,.186,.341)
    p(-.483,0,.231,.029,.967,.168,.836)
    p(0,-.39,.138,.948,.102,.339,.596)
    p(0,-.332,.174,.976,.027,.298,.728)
    p(0,.398,.151,.976,.046,.334,.893)
    for(const k of sides){
      p(k*.391,.314,.458,.028,.039,.864,.691)
      p(k*.391,.255,.825,.033,.148,.054,.627)
      p(k*.391,.239,.138,.052,.176,.189,.71)
    }
    for(let j=0;j<3;j++)p(0,.328-.018*j,.391+.247*j,.94,.022,.212,.983-.061*j,.195)
    if(i%2===0){
      p(.003,-.082,.114,.021,.478,.138,.484)
      p(0,.158,.082,.912,.021,.155,.54)
    }
  }),
  gallery:bank((p,i)=>{
    // Pairs of sliding doors and projecting loggias. Alternate utility
    // grilles with slender steel guards to break the regular rhythm.
    p(0,.36,.231,.984,.078,.482,.962)
    p(0,-.34,.443,.95,.056,.921,.844)
    for(const k of sides){
      p(k*.429,0,.192,.066,.657,.437,.731)
      p(k*.327,-.386,.32,.058,.068,.586,.587)
    }
    p(0,.043,.141,.027,.529,.193,.454)
    p(0,.24,.161,.861,.034,.291,.56)
    if(i===1){
      p(0,-.198,.508,.572,.26,.563,.551)
      for(let j=0;j<5;j++)p(0,-.284+j*.046,.826,.539,.02,.103,.943,.216)
    }else{
      for(const k of [-3,-2,-1,0,1,2,3])p(k*.127,-.191,.836,.014,.252,.056,.387)
      p(0,-.066,.832,.824,.032,.118,.773)
      for(const k of sides)p(k*.408,-.066,.535,.028,.032,.636,.724)
    }
  }),
  plantRoom:kit(p=>{
    p(0,-.431,0,.942,.137,.867,.543)
    for(const k of sides){
      p(.409*k,.021,0,.049,.89,.868,.803)
      p(0,.027,.411*k,.834,.878,.054,.316)
      for(let j=0;j<8;j++)p(0,-.32+j*.101,.454*k,.784,.033,.077,.871,0,k*.28)
    }
    p(0,.467,0,.96,.063,.91,1)
    for(const k of sides){
      p(k*.237,.51,0,.356,.066,.391,.32,0,0,true)
      p(k*.237,.557,0,.097,.059,.108,.67,0,0,true)
      for(let j=0;j<6;j++){
        const a=j*Math.PI/3
        p(k*.237+.097*Math.sin(a),.543,.097*Math.cos(a),.031,.024,.129,.91,a)
      }
    }
  }),
  // Both visible sides of each rainwater pipe have their own connections,
  // with a downpipe, stand-off brackets and offset joints at each level.
  pipeRack:kit(p=>{
    for(const k of sides){
      p(.232*k,0,0,.172,1,.438,.686,0,0,true)
      for(let j=-2;j<=2;j++){
        p(.232*k,j*.198,.004,.231,.009,.59,.87,0,0,true)
        p(.232*k,j*.198,-.243,.119,.008,.571,.572)
      }
    }
  })
}

const ivory=[.851,.801,.691],steel=[.477,.551,.57],bronze=[.661,.467,.318]
export function faceDetail(close,x,y,z,w,d,height,mode,material){
  const stone=mode===3,arcade=mode===2||mode===4
  const kind=stone?'stoneWindow':arcade?'gallery':'veil'
  const tone=stone?ivory:mode===4?bronze:arcade?material:steel
  const bay=mode===1?2.45:mode===2?3.15:stone?4.25:3.78
  const floors=Math.max(1,Math.round(height/(stone?3.52:3.87)))
  const rise=height/floors
  for(const axis of [0,1]){
    const span=axis?d:w,depth=(axis?w:d)*.5
    const bays=Math.max(1,Math.round(span/bay)),width=span/bays
    const groups=Math.floor(bays/4),start=Math.floor((bays-groups*4)*.5)
    for(const side of sides){
      const angle=axis?side*Math.PI*.5:side===1?0:Math.PI
      for(let j=0;j<groups;j++){
        const along=(start+j*4+2-bays*.5)*width
        const u=x+(axis?side*(depth+.219):along),v=z+(axis?along:side*(depth+.219))
        for(let k=0;k<floors;k++)
          close(u,y+(k+.5)*rise,v,width*4,rise,.48,tone,0,kind,angle)
      }
    }
  }
  if(stone||arcade)for(let i=0;i<Math.ceil(height/19);i++){
    const segment=Math.min(19,height-i*19)
    close(x+w*.391,y+i*19+segment*.5,z-d*.5-.206,.641,segment,.421,steel,0,'pipeRack',Math.PI)
  }
}

// Compact only the banks in nearby tiles. Frustum culling rejects whole
// tiles, but a single high-rise can still put thousands of window frames
// into an intersecting tile. Rebuild after a short movement, with a margin
// wide enough that the shader's smooth withdrawal always finishes first.
export function joineryRange(tiles){
  let x=Infinity,y=0,z=0,previousLow
  const detail=tiles.filter(t=>t.userData.joinery).map(tile=>({
    tile,matrix:tile.instanceMatrix.array.slice(),colors:tile.instanceColor.array.slice()
  }))
  return (eye,low)=>{
    if(!eye)return
    if(previousLow===low&&(x-eye.x)**2+(y-eye.y)**2+(z-eye.z)**2<144)return
    x=eye.x;y=eye.y;z=eye.z;previousLow=low
    const limit=low?124:263
    for(const {tile,matrix,colors} of detail){
      const bounds=tile.boundingSphere
      if((x-bounds.center.x)**2+(y-bounds.center.y)**2+(z-bounds.center.z)**2>(bounds.radius+limit)**2){
        tile.count=0;continue
      }
      let active=0
      const m=tile.instanceMatrix.array,c=tile.instanceColor.array
      for(let i=0;i<matrix.length;i+=16){
        const a=matrix[i+12]-x,b=matrix[i+13]-y,d=matrix[i+14]-z
        if(a*a+b*b+d*d>limit*limit)continue
        for(let j=0;j<16;j++)m[active*16+j]=matrix[i+j]
        const n=3*i/16
        c[active*3]=colors[n];c[active*3+1]=colors[n+1];c[active*3+2]=colors[n+2]
        active++
      }
      tile.count=active
      if(active){
        tile.instanceMatrix.needsUpdate=true
        tile.instanceColor.needsUpdate=true
      }
    }
  }
}
