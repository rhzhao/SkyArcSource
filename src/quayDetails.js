import * as T from 'three'
import {Forge,marineMaterial,white,ink,teal,orange,iron,navy,wood,gold,light,sides,tau} from './offshoreKit.js'

// Model fittings once in metres. All copies share buffers, even between
// villages. Only a compact subset of the instances is submitted on approach.
const copper=[.28,.479,.386],fir=[.096,.316,.166],brass=[.883,.625,.314]
function casement(f){
  for(const k of sides){
    // Overlapping louvres, mortised stiles, pintles and a brass catch.
    const x=k*.736
    f.box(copper,x,0,0,.349,1.084,.068)
    for(let j=-5;j<=5;j++)f.box([.32,.573,.471],x,j*.078,.043,.279,.079,.047,-.41)
    for(const j of sides){
      f.box(white,x+.164*j,0,.041,.036,1.128,.055)
      f.box(white,x,j*.523,.042,.322,.065,.06)
      f.box(ink,x-.069*k,j*.396,.071,.26,.028,.041)
      f.pipe(iron,x-.164*k,.395*j,.091,.023,.084)
    }
    f.box(brass,x+.093*k,.09,.088,.042,.086,.043)
    f.box(white,k*.329,0,.115,.027,1,.024)
  }
  f.box(white,0,.598,.113,1.346,.085,.264)
  f.box(wood,0,.655,.113,1.395,.04,.297)
}
function flowers(f){
  f.box(wood,0,0,0,2.28,.35,.52)
  f.box([.207,.147,.075],0,.17,0,2.16,.056,.465)
  for(const k of sides){
    f.box(ink,k*.789,-.117,0,.079,.276,.565)
    f.rod(iron,[k*.789,-.206,.229],[k*.789,-.563,-.256],.08)
  }
  const petals=[[.948,.282,.281],[.983,.772,.332],white,[.933,.446,.521]]
  for(let i=0;i<7;i++){
    const x=.31*(i-3),y=.403+.099*Math.cos(i*4),z=.143*Math.sin(i*2.3)
    f.ball(fir,x,.246,z,.261,.181,.248)
    f.ball(petals[i%4],x+.036,y,z+.061,.14,.137,.134)
    f.rod([.269,.487,.163],[x,.169,z],[x-.21,y+.083,z-.079],.079,.152)
  }
}
function lifesaver(f){
  f.hoop(orange,0,0,0,.55,0)
  f.hoop(orange,0,0,.006,.484,0)
  f.hoop(white,0,0,.012,.67,0)
  for(let i=0;i<4;i++){
    const a=i*Math.PI*.5
    f.box(white,.509*Math.cos(a),.509*Math.sin(a),.012,.18,.173,.196,0,0,a)
  }
}
function lantern(f){
  f.pipe(ink,0,2.36,0,.084,4.72)
  for(const [h,r,d] of [[.28,.24,.56],[.66,.14,.31],[3.95,.13,.15],[4.37,.17,.15]])f.pipe(brass,0,h,0,r,d)
  f.rod(ink,[0,3.93,0],[0,4.62,.69],.097)
  f.box(ink,0,4.63,.375,.14,.134,1.3)
  f.pipe(iron,0,4.48,.91,.059,.28)
  f.pipe(ink,0,4.3,.91,.367,.111)
  f.ball(light,0,4.01,.91,.224,.339,.224)
  f.pipe(ink,0,3.728,.91,.192,.134)
  for(const s of sides)for(const j of sides)f.rod(iron,[s*.19,4.31,.91+j*.19],[s*.125,3.725,.91+j*.125],.027)
}
function crabPot(f){
  // Trap with curved ribs, a funnel throat, netting and a buoy coil.
  for(const k of sides)f.box(wood,k*.65,.087,0,.142,.174,2)
  for(let j=0;j<10;j++){
    const a=tau*j/20,b=tau*(j+1)/20
    const pt=(v,z)=>[.69*Math.cos(v),.16+.733*Math.sin(v),z]
    for(let i=-3;i<=3;i++)f.rod(i%3?ink:brass,pt(a,.304*i),pt(b,.304*i),.032)
    f.rod(iron,pt(a,-.94),pt(a,.94),.026)
  }
  for(const k of sides){
    f.hoop(copper,0,.456,k*.917,.21,0)
    for(let j=-4;j<=4;j++){
      const x=j*.156
      f.box(iron,x,.16+.32*Math.sqrt(1-x*x/.49),k*.86,.033,.64*Math.sqrt(1-x*x/.49),.03)
    }
  }
  f.ball(orange,-.18,.988,.286,.153,.16,.19)
}
function deckRig(f){
  for(let i=-3;i<=3;i++){
    const z=i*1.83
    f.pipe(white,0,.56,z,.047,1.12)
    if(i<3)for(const y of [.499,1.09])f.box(white,0,y,z+.915,.056,.056,1.83)
    if(i%2){
      f.rod(ink,[0,1,z],[.48,-.28,z],.057)
      f.pipe(navy,.47,-.61,z,.208,.89)
      for(const k of sides)f.ball(white,.47,-.61+.43*k,z,.223,.181,.223)
    }
  }
}
function skiff(f){
  // Clinker-built dinghy with varnished strakes, benches and crossed oars.
  for(let j=0;j<12;j++){
    const section=(i,k,l)=>{
      const u=(i-6)/6
      return [k*1.21*Math.sqrt(1.01-u*u)*(.64+l*.094),-.24+.224*l+.258*u*u,u*3.78]
    }
    for(const k of sides){
      for(let l=0;l<4;l++)f.face([navy,teal,teal,white][l],
        section(j,k,l),section(j+1,k,l),section(j+1,k,l+1),section(j,k,l+1))
      f.rod(wood,section(j,k,4),section(j+1,k,4),.09)
    }
    f.face(wood,section(j,-1,0),section(j,1,0),section(j+1,1,0),section(j+1,-1,0))
  }
  for(let i=-1;i<=1;i++)f.box(wood,0,.44,1.87*i,1.94,.137,.49)
  for(const k of sides){
    f.rod(brass,[k*.72,.659,-1.77],[-k*.63,.71,1.47],.082)
    f.rod(wood,[-k*.63,.71,1.47],[-k*.893,.72,2.09],.116,.228)
  }
}
function sign(f){
  f.box(iron,0,.87,.68,.117,.118,1.8)
  f.rod(iron,[0,1.58,0],[0,.87,.848],.096)
  for(const k of sides)f.pipe(iron,0,.517,.83+.42*k,.034,.679)
  f.box([.105,.23,.241],0,0,.859,.186,.938,1.724)
  for(const k of sides){
    f.box(brass,0,.414*k,.859,.196,.064,1.75)
    f.ball(gold,k*.1,0,.96,.031,.241,.431)
    f.face(white,[k*.127,0,.664],[k*.127,-.234,.27],[k*.127,.234,.27])
    f.ball(ink,k*.14,.043,1.187,.018,.046,.046)
  }
}
function bench(f){
  for(const k of sides){
    f.box(ink,k*.91,.259,0,.12,.53,.71)
    f.rod(ink,[k*.91,.31,-.196],[k*.91,1.3,-.4],.092)
  }
  for(let i=-2;i<=2;i++)f.box(wood,0,.557,i*.147,2.45,.074,.134)
  for(let i=0;i<3;i++)f.box(wood,0,.828+i*.161,-.276-i*.031,2.45,.148,.069,-.19)
}
const designs={casement,flowers,lifesaver,lantern,crabPot,deckRig,skiff,sign,bench}
const templates=new Map()
export function installFixtures(parent,light,layout){
  const mat=marineMaterial(light),tmp=new T.Object3D(),parts=[]
  for(const [name,sites] of layout){
    if(!templates.has(name)){
      const f=new Forge()
      designs[name](f)
      templates.set(name,f.geometry())
    }
    const mesh=new T.InstancedMesh(templates.get(name),mat,sites.length)
    mesh.name=name;mesh.matrixAutoUpdate=false
    sites.forEach(([x,y,z,a,s,h,d],i)=>{
      tmp.position.set(x,y,z);tmp.rotation.y=a;tmp.scale.set(s,h,d);tmp.updateMatrix()
      mesh.setMatrixAt(i,tmp.matrix)
    })
    mesh.computeBoundingSphere()
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage)
    parent.add(mesh)
    parts.push({mesh,source:mesh.instanceMatrix.array.slice(),range:({flowers:204,casement:245,deckRig:407,skiff:1030,lantern:520})[name]||302})
  }
  const last=new T.Vector3(1e5,0,0)
  let reduced=false
  return (eye,low)=>{
    if(last.distanceToSquared(eye)<144&&reduced===low)return
    last.copy(eye);reduced=low
    for(const {mesh,source,range} of parts){
      let n=0
      const dst=mesh.instanceMatrix.array,r2=(low?range*.54:range)**2
      for(let i=0;i<source.length;i+=16){
        const x=source[i+12]-eye.x,y=source[i+13]-eye.y,z=source[i+14]-eye.z
        if(x*x+y*y+z*z>r2)continue
        for(let j=0;j<16;j++)dst[16*n+j]=source[i+j]
        n++
      }
      mesh.count=n;mesh.visible=n>0
      if(n)mesh.instanceMatrix.needsUpdate=true
    }
  }
}
