import * as T from 'three'
import {tau,sides,chalk,ink,iron,wood,tar,brass,red,glass,lamp,
  timber,slate,stone,windowGlass,luminous,beacon,deck} from './quayKit.js'

const paints=[
  [.82,.122,.075],[.696,.086,.067],[.923,.231,.133],[.968,.68,.231],
  [.961,.876,.688],[.78,.49,.148],[.912,.919,.853],[.32,.498,.495]
]
const roofs=[[.151,.182,.202],[.218,.261,.287],[.273,.242,.21],[.204,.288,.301]]
const masonry=[.431,.394,.357], whitewash=[.735,.69,.571]

function sash(f,x,y,z,w,h,a,lit){
  const u=Math.sin(a),v=Math.cos(a)
  const pane=(out,dy,b,t,d,c,k=0)=>f.box(x+out*u,y+dy,z+out*v,b,t,d,c,k,a)
  f.prop('casement',x+.159*u,y,z+.159*v,a,w,h,1)
  if(Math.cos(x*5+y*3+z)<-.24)f.prop('flowers',x+.51*u,y-h/2-.034,z+.51*v,a,w*.423)
  pane(.09,0,w+.35,h+.36,.24,chalk)
  pane(.25,0,w,h,.113,lit?lamp:glass,lit?luminous:windowGlass)
  f.detail()
  pane(.34,0,.107,h,.095,chalk)
  pane(.34,.13,w,.107,.095,chalk)
  pane(.23,-h/2-.19,w+.49,.14,.49,chalk)
  f.detail(false)
}

// Level the floor with the uphill corners. The long downhill side rests
// on braced trestles below a short, mortared cellar.
export function footing(f,w,d,ground){
  const samples=[]
  for(const x of [-w/2,0,w/2])for(const z of [-d/2,0,d/2]){
    const [a,,b]=f.at(x,0,z)
    samples.push([x,z,ground(a,b)])
  }
  f.y=Math.max(...samples.map(v=>v[2]))+.37
  const depth=Math.min(5.3,f.y-Math.min(...samples.map(v=>v[2]))+1)
  f.box(0,-depth/2,0,w-.19,depth,d-.19,masonry,stone)
  f.box(0,-.12,0,w+.55,.39,d+.53,whitewash)
  for(const [x,z,b] of samples){
    const post=f.y-b-depth+1.25
    if(post>0){
      f.box(x*.896,-depth-post/2,z*.896,.71,post+1.9,.71,tar)
      if(post>3&&x&&z){
        f.beam([x*.896,-depth-post+.61,z*.896],[x*.24,-depth,z*.896],.43,wood)
      }
    }
  }
  f.shadow(1,1,w+9,d+9,.62)
}

export function cabin(f,w,d,h,color,rand,shop=false){
  const rise=w*(.342+rand()*.106)
  const roof=roofs[Math.floor(rand()*roofs.length)],wall=paints[color]
  const angle=Math.atan2(rise,w/2),edge=w/2+.74,eave=h-.74*Math.tan(angle)
  const trim=rand()<.18?whitewash:chalk
  f.box(0,h/2,0,w,h,d,wall,timber)
  for(const side of sides){
    f.face([[-w/2,h,side*d/2],[w/2,h,side*d/2],[0,h+rise,side*d/2]],wall,timber)
    f.box(side*edge/2,(h+rise+eave)/2,0,edge/Math.cos(angle)+.22,.52,d+1.55,roof,slate,0,-side*angle)
    f.box(side*edge,eave-.08,0,.26,.41,d+1.68,trim)
    for(const face of sides){
      f.box(side*(w/2-.125),h/2,face*d/2,.493,h,.37,trim)
      f.beam([0,h+rise,face*(d/2+.82)],[side*edge,eave,face*(d/2+.82)],.48,trim,.28)
    }
  }
  f.box(0,h+rise+.215,0,.51,.28,d+1.81,iron)
  const lit=()=>rand()<.16
  for(const face of sides){
    const a=face===1?0:Math.PI
    sash(f,0,h+rise*.354,face*d/2,shop?2.5:1.63,1.96,a,lit())
    if(shop&&face===1){
      f.box(0,3.04,d/2+.18,w*.57,6.09,.37,whitewash)
      for(const side of sides){
        f.box(side*w*.132,2.92,d/2+.453,w*.262,5.89,.28,tar,timber)
        f.beam([side*w*.261,.27,d/2+.65],[0,5.65,d/2+.65],.267,wood)
        f.beam([side*w*.262,5.65,d/2+.65],[0,.27,d/2+.65],.267,wood)
      }
      f.box(0,h+rise*.721,d/2+1.67,.52,.51,4.11,tar)
      f.box(0,h+rise*.721-1.13,d/2+3.2,.125,2.31,.125,iron)
      f.box(0,h+rise*.721-2.15,d/2+3.2,.53,.53,.44,brass)
      if(h>10.6)for(const s of sides)sash(f,s*w*.285,h-2.5,d/2,1.97,2.04,a,lit())
    }else{
      for(const s of sides){
        sash(f,s*w*.304,2.69,face*d/2,2.07,2.3,a,lit())
        if(h>7.9)sash(f,s*w*.304,h-2.12,face*d/2,1.87,1.98,a,lit())
      }
      f.box(0,1.898,face*(d/2+.14),2.726,3.796,.33,trim)
      f.box(0,1.749,face*(d/2+.33),2.14,3.503,.194,color>2?paints[1]:ink,timber)
      f.box(0,2.615,face*(d/2+.446),1.4,.87,.122,glass,windowGlass)
      f.box(0,3.87,face*(d/2+.67),3.43,.292,1.55,roof)
    }
    for(const s of sides){
      sash(f,face*w/2,2.636,s*d*.253,shop?2.87:1.85,2.2,face*Math.PI/2,lit())
      if(h>7.9)sash(f,face*w/2,h-2.16,s*d*.253,2,1.93,face*Math.PI/2,lit())
    }
  }
  if(shop){
    f.prop('sign',w*.38,5.57,d/2,0,1.36)
    for(const k of sides){
      f.prop('crabPot',w*.42*k,.012,d/2+1.4,0,.87)
      f.box(w*.42*k,4.17,d/2+.32,.43,.97,.49,lamp,luminous)
      f.box(w*.42*k,4.73,d/2+.32,.61,.18,.69,ink)
    }
  }else{
    const x=w*.18*(rand()<.5?-1:1),y=h+rise*.61
    f.box(x,y+.95,-d*.23,1.49,4.32,1.56,masonry,stone)
    f.box(x,y+3.23,-d*.23,1.85,.43,1.89,ink)
    f.box(x,y+3.8,-d*.23,.94,.82,1.038,iron)
    // A seaward porch, stepping back under the eaves.
    const front=d/2+1.55
    f.box(0,-.155,front,w+.75,.57,3.28,wood,deck)
    for(const s of sides){
      const leg=s*w*.468
      const [a,,b]=f.at(leg,0,front+1.05)
      const length=Math.max(.8,f.y-f.kit.contacts.ground(a,b)+.6)
      f.box(leg,-length/2,front+1.05,.565,length,.565,tar)
      if(length>4)f.beam([leg,-3.8,front+1.05],[leg,-.35,front-1.8],.38,wood)
      f.box(s*w*.287,1.37,front+1.54,w*.435,.172,.2,trim)
      for(let i=0;i<=4;i++)f.box(s*w*(.073+i*.106),.74,front+1.54,.149,1.41,.149,trim)
    }
  }
}

// Keep the terraces relative to the actual coastline, not a straight row.
// Small gaps between the clusters form paths down to the warehouses.
export function village(kit,ground,rand){
  const plots=[]
  const rows=[
    [18,[-1544,-1517,-1494,-1469,-1444,-1419,-1381,-1356,-1332,-1306,-1278,-1252,-1228,-1181,-1155,-1128,-1103,-1078]],
    [46,[-1572,-1547,-1523,-1497,-1476,-1448,-1425,-1401,-1379,-1357,-1328,-1295,-1267,-1243,-1213,-1187,-1148,-1114,-1090]],
    [76,[-1612,-1584,-1558,-1527,-1499,-1473,-1441,-1414,-1388,-1348,-1323,-1295,-1265,-1232,-1141,-1111]],
    [107,[-1562,-1514,-1487,-1454,-1419,-1399,-1361,-1324,-1295]],
    [138,[-1530,-1506,-1469,-1443,-1411,-1383,-1353]]
  ]
  for(const [offset,xs] of rows){
    const points=[]
    for(const x of xs){
      let shore=3560
      while(shore<3830&&ground(x,shore)>0)shore+=2
      const z=shore-offset+rand()*5-2.5
      if(z<3573)continue
      const w=10+rand()*5,d=9.8+rand()*4.3
      const a=rand()*.532-.15
      const f=kit.frame(x,0,z,a)
      footing(f,w,d,ground)
      cabin(f,w,d,rand()<.59?8.9+rand()*1.6:5.5+rand(),Math.floor(rand()**1.42*paints.length),rand)
      plots.push([x,z])
      if(x%3===0)f.prop('lantern',-w*.44,0,d/2+2.82,0,.83)
      points.push([x,z+d/2+5.57])
    }
    // Narrow footpaths step over the ledges below each row.
    const streets=kit.frame(0,0,0)
    streets.detail()
    for(let i=1;i<points.length;i++){
      const [x,z]=points[i-1],[u,v]=points[i]
      const count=Math.ceil(Math.hypot(u-x,v-z)/2.6)
      let last=[x,ground(x,z),z]
      for(let j=1;j<=count;j++){
        const a=x+(u-x)*j/count,b=z+(v-z)*j/count
        const next=[a,ground(a,b),b]
        streets.beam(last,next,.46,whitewash,2.78)
        last=next
      }
    }
  }
  return plots
}

const radial=(r,y,a)=>[r*Math.sin(a),y,r*Math.cos(a)]

export function lighthouse(kit,ground,group,light){
  const x=-1602,z=3774,y=ground(x,z)+4.8
  const f=kit.frame(x,y,z)
  const course=(h,r,t,s,c,k=0)=>f.ring(0,0,h,r,t,s,c,32,k)
  f.shadow(1,3,37,39,.67)
  course(-18,12,0,11,masonry,stone)
  course(0,11,.85,11.58,whitewash)
  course(.85,11.58,.85,0,whitewash)
  course(.85,8.43,3.1,8.43,ink)
  course(3.1,8.43,3.5,7.32,chalk)
  const radius=h=>7.47-.066*h
  const bands=[3.5,12,20.5,29,37.5,46]
  for(let j=1;j<bands.length;j++){
    const b=bands[j-1],t=bands[j]
    course(b,radius(b),t,radius(t),j%2?chalk:red)
    for(let i=0;i<4;i++){
      const a=i*Math.PI/2+(j%2?.51:-.19),h=(b+t)*.5
      f.box(...radial(radius(h)+.04,h,a),1.68,3.2,.49,iron,0,a)
      f.box(...radial(radius(h)+.36,h,a),1.216,2.72,.19,glass,windowGlass,a)
      f.box(...radial(radius(h)+.46,h,a),1.29,.17,.137,chalk,0,a)
      f.box(...radial(radius(h)+.39,h-1.59,a),2.036,.28,.95,chalk,0,a)
    }
  }
  f.box(0,3.4,7.47,3.9,5.24,2.6,chalk)
  f.box(0,3.02,8.87,2.785,4.29,.43,red,timber)
  f.box(0,5.81,8.57,4.48,.55,3.03,ink)
  f.box(.77,3.03,9.18,.3,.28,.3,brass)
  course(46,radius(46),46.45,5.32,iron)
  course(46.45,5.32,47.5,6.21,chalk)
  course(47.5,6.21,47.78,7.09,ink)
  course(47.78,7.09,48.32,7.09,red)
  course(48.32,7.09,48.32,0,iron)
  course(48.32,4.49,49.91,4.49,ink)
  course(49.91,4.49,50.41,4.85,red)
  course(50.41,4.85,50.41,0,brass)
  course(50.41,4.13,55.48,4.13,lamp,beacon)
  course(55.48,4.13,55.64,5.14,ink)
  course(55.64,5.14,56.07,5.14,red)
  course(56.07,5.14,58.1,3.32,red)
  course(58.1,3.32,59.19,1.23,red)
  course(59.19,1.23,59.5,.65,brass)
  course(59.5,.65,61.62,.55,ink)
  course(61.62,.55,65.64,.04,brass)
  for(let i=0;i<24;i++){
    const a=tau*i/24,b=tau*(i+1)/24
    f.box(...radial(6.78,49.25,a),.141,2.03,.152,ink,0,a)
    for(const h of [48.94,49.53,50.18])f.beam(radial(6.78,h,a),radial(6.78,h,b),.142,ink)
    if(!(i%2)){
      f.box(...radial(4.16,53,a),.235,5.29,.252,ink,0,a)
      f.beam(radial(4.44,43.69,a),radial(6.65,47.62,a),.39,iron)
      for(const h of [51.33,54.69])f.beam(radial(4.32,h,a),radial(4.32,h,b+tau/24),.13,iron)
    }
  }
  // Two revolving Fresnel lobes. Keep the luminous glazing and the
  // atmospheric scattering in phase even after leaving the harbour.
  const g=new T.CylinderGeometry(10,1.61,119,20,1,true)
  g.rotateX(Math.PI/2);g.translate(0,0,63.85)
  const mat=light.material(`
    varying vec3 vP;varying float vExtent;
    void main(){
      vP=(modelMatrix*vec4(position,1.)).xyz;vExtent=uv.y;
      gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
    }`,`
    varying vec3 vP;varying float vExtent;
    void main(){
      float fade=pow(1.-vExtent,2.15)*(1.-smoothstep(680.,3200.,length(vP-cameraPosition)));
      gl_FragColor=vec4(1.,.747,.342,fade*(.18-.117*uSun.y));
    }`,{},{side:T.FrontSide,transparent:true,blending:T.AdditiveBlending,depthWrite:false})
  const carousel=new T.Group()
  carousel.position.set(x,y+53,z)
  for(const angle of [0,Math.PI]){
    const ray=new T.Mesh(g,mat)
    ray.rotation.y=angle
    carousel.add(ray)
  }
  group.add(carousel)
  return carousel
}
