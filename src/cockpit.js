import * as T from 'three'
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js'
import {compassMap} from './map.js'
import {trim} from './cabinTrim.js'
import {refresh,boostState} from './cabinDisplays.js'
import {instruments,gauge,crystals} from './cabinInstruments.js'
import {finishes,boostLenses,statusLenses,surface,optics,placard} from './cabin.js'

function display(w,h){
  const c=document.createElement('canvas')
  c.width=w;c.height=h
  const t=new T.CanvasTexture(c)
  t.colorSpace=T.SRGBColorSpace
  t.minFilter=T.LinearFilter;t.generateMipmaps=false
  return {c:c.getContext('2d'),texture:t}
}
// Bake the many switches and fasteners once, preserving per-vertex material
// colours. Draw only one static mesh per moving console section.
function batch(group,mats,material){
  const parts=group.children.filter(p=>mats.includes(p.material))
  let count=0,elements=0
  for(const {geometry:g} of parts){
    count+=g.attributes.position.count
    elements+=g.index?.count??g.attributes.position.count
  }
  const pos=new Float32Array(count*3),nor=new Float32Array(count*3)
  const col=new Float32Array(count*4),uv=new Float32Array(count*2)
  const ix=count<65535?new Uint16Array(elements):new Uint32Array(elements)
  const n=new T.Matrix3(),v=new T.Vector3()
  let base=0,k=0
  for(const part of parts){
    part.updateMatrix()
    n.getNormalMatrix(part.matrix)
    const geom=part.geometry,attr=geom.attributes
    for(let i=0;i<attr.position.count;i++){
      const id=base+i
      v.fromBufferAttribute(attr.position,i).applyMatrix4(part.matrix)
      v.toArray(pos,id*3)
      uv[id*2]=(v.x+.27*v.z)*4.5;uv[id*2+1]=(v.y+.429*v.z)*4.5
      v.fromBufferAttribute(attr.normal,i).applyNormalMatrix(n).toArray(nor,id*3)
      part.material.color.toArray(col,id*4);col[id*4+3]=part.material.finish
    }
    if(geom.index)for(const id of geom.index.array)ix[k++]=id+base
    else for(let i=0;i<attr.position.count;i++)ix[k++]=base+i
    base+=attr.position.count
    group.remove(part)
    geom.dispose()
  }
  const geom=new T.BufferGeometry()
  for(const [key,array,num] of [['position',pos,3],['normal',nor,3],['finish',col,4],['uv',uv,2]])geom.setAttribute(key,new T.BufferAttribute(array,num))
  geom.setIndex(new T.BufferAttribute(ix,1));group.add(new T.Mesh(geom,material))
}
// This overlay uses its own near and far planes, keeping depth precision for small parts.
export class Cockpit{
  scene=new T.Scene()
  camera=new T.PerspectiveCamera(58,1,.02,4)
  displays=[];last=-1
  constructor(){
    const s=this.scene, dash=this.dash=new T.Group()
    s.add(dash)
    const sun=this.sun={position:new T.Vector3(),color:new T.Color()}
    const mats=finishes
    const boxGeometry=new T.BoxGeometry()
    const caps=new Map()
    function disc(x,y,z,r,d,i,n=20){
      if(!caps.has(n))caps.set(n,new T.CylinderGeometry(1,1,1,n))
      const m=new T.Mesh(caps.get(n),mats[i])
      m.scale.set(r,d,r);m.rotation.x=Math.PI/2;m.position.set(x,y,z);dash.add(m)
      return m
    }
    this.bowPaths=[]
    const fasteners=[]
    function screw(x,y,z,parent=dash){
      fasteners.push([x,y,z,parent])
      parent.add(disc(x,y,z-.001,.008,.003,3,12))
      parent.add(disc(x,y,z+.001,.0058,.003,2,10))
      parent.add(disc(x,y,z+.0028,.0026,.001,3,6))
    }
    function knob(x,y,z,r,angle){
      disc(x,y,z,r*1.23,.008,3,32)
      disc(x,y,z+.005,r*1.11,.006,7,32)
      disc(x,y,z+.015,r,.021,6,32)
      for(let i=0;i<24;i++){
        const a=i*Math.PI/12
        box(x+Math.sin(a)*r,y+Math.cos(a)*r,z+.017,.0029,.0028,.018,1).rotation.z=-a
      }
      disc(x,y,z+.026,r*.91,.004,2,32)
      disc(x,y,z+.029,r*.81,.004,0,32)
      box(x+Math.sin(angle)*r*.54,y+Math.cos(angle)*r*.54,z+.032,.004,r*.72,.002,10).rotation.z=-angle
    }
    function box(x,y,z,w,h,d,i=0,r=0){
      const mesh=new T.Mesh(r?new RoundedBoxGeometry(w,h,d,r>.012?3:r>.002?2:1,r):boxGeometry,mats[i])
      if(!r)mesh.scale.set(w,h,d)
      mesh.position.set(x,y,z);dash.add(mesh);return mesh
    }
    for(const side of [-1,1]){
      const path=new T.CatmullRomCurve3([new T.Vector3(side*.957,-.42,-.84),new T.Vector3(side*1.021,.052,-1.02),new T.Vector3(side*.885,.442,-1.03),new T.Vector3(side*.57,.699,-1.05),new T.Vector3(0,.80,-1.1)])
      this.bowPaths.push(path)
      for(const [r,j,dy] of [[.042,0,0],[.010,2,-.036],[.006,5,.041]]){
        const rim=new T.Mesh(new T.TubeGeometry(path,80,r,r>.02?24:12,false),mats[j]);rim.position.y=dy;s.add(rim)
      }
      for(let j=0;j<12;j++){
        const p=path.getPointAt(.105+.058*j)
        const t=path.getTangentAt(.105+.058*j)
        screw(p.x,p.y,p.z+.041,s)
        if(j%4===1){
          const strap=box(p.x,p.y,p.z+.024,.077,.033,.032,1,.006)
          strap.rotation.z=-Math.atan2(t.x,t.y);s.add(strap)
        }
        // Twin inlaid bands on the bow, tangent to the curved rail.
        for(const h of [-1,1]){
          const strip=box(p.x+h*.024*t.y,p.y-h*.024*t.x,p.z+.034,.003,.074,.003,2)
          strip.rotation.z=-Math.atan2(t.x,t.y);s.add(strip)
        }
      }
      for(const [r,j,dx] of [[.006,2,.052],[.004,5,.061],[.009,1,-.039]]){
        const trim=new T.Mesh(new T.TubeGeometry(path,72,r,12,false),mats[j])
        trim.position.set(side*dx,0,.022);s.add(trim)
      }
      box(.935*side,-.386,-1.19,.48,.22,.24,0,.033).rotation.z=side*.31
      box(.91*side,-.297,-1.185,.5,.019,.23,2,.006).rotation.z=side*.31
      box(.535*side,-.304,-1.133,.54,.224,.232,0,.034).rotation.z=side*.078
      // Recessed slatted outlets, rolled lip and sliding thumb tab.
      const wing=(x,y,z,w,h,d,m,r)=>{
        const piece=box(x*side,y+(x-.55)*.092,z,w,h,d,m,r)
        piece.rotation.z=side*.092;return piece
      }
      wing(.529,-.193,-1.064,.331,.088,.15,6,.015)
      for(const x of [.424,.634]){
        wing(x,-.191,-.991,.102,.066,.022,1,.008)
        wing(x,-.191,-.979,.094,.048,.009,3,.004)
        for(let j=-3;j<=3;j++){
          const vane=wing(x+j*.0128,-.191,-.968,.004,.039,.010,1)
          vane.rotation.y=side*.48
        }
        wing(x,-.192,-.961,.094,.003,.004,2)
        wing(x,-.192,-.957,.027,.012,.008,6,.003)
        wing(x,-.192,-.952,.017,.003,.002,7)
      }
      // Each toggle seats in its own collar. The end guards stand proud.
      box(.799*side,-.196,-1.018,.225,.071,.107,1,.011).rotation.z=side*.24
      for(let j=0;j<5;j++){
        const x=side*(.722+j*.038),y=-.21+j*.009
        box(x,y,-.956,.032,.031,.024,3,.003)
        disc(x,y,-.942,.012,.008,2,12)
        disc(x,y,-.935,.008,.01,6,12)
        const sign=j===1||j===4?-1:1
        box(x,y+.007*sign,-.923,.008,.009,.027,5).rotation.x=-sign*.55
        box(x,y+.014*sign,-.911,.015,.013,.014,j===1?4:8,.003)
        box(x,y-.018,-.942,.012,.003,.003,j===1?10:9)
      }
      for(let j of [-1,1])box(side*(.797+j*.102),-.193+j*.024,-.942,.008,.065,.058,2,.003)
      for(let j=0;j<2;j++)knob((.283+j*.05)*side,-.198,-.971,.018,side*(.5-j*1.2))
    }
    box(0,-.54,-1.30,2.8,.562,.36,3,.075)
    box(0,-.343,-1.18,1.54,.09,.26,0,.042)
    box(0,-.213,-1.12,.715,.113,.21,1,.034)
    box(0,-.157,-1.034,.77,.049,.292,0,.024)
    box(0,-.197,-.965,.54,.059,.133,0,.009)
    box(0,-.196,-.898,.337,.032,.01,3,.004)
    box(0,-.151,-.888,.70,.004,.004,1)
    box(0,-.164,-.888,.70,.002,.003,3)
    box(0,-.173,-.89,.687,.002,.002,7)
    // Stitched glare shield, soft indicators and the angled glass combiner.
    for(let i=-31;i<=31;i++)box(.011*i,-.169,-.887,.007,.0015,.003,7).rotation.z=.12
    for(let side of [-1,1]){
      box(side*.239,-.145,-1.056,.036,.041,.157,2,.009)
      box(side*.241,-.117,-1.053,.022,.068,.092,3,.004).rotation.x=.22
      box(side*.241,-.117,-1.005,.009,.022,.012,5)
      box(side*.241,-.128,-1.007,.028,.034,.015,1,.005)
      screw(side*.241,-.126,-.998)
      screw(side*.355,-.167,-.89)
      screw(side*.186,-.195,-.898)
      // Response bars flank the command strip, filling outwards from centre.
      box(side*.229,-.196,-.9,.058,.027,.009,1,.004)
      box(side*.229,-.196,-.895,.054,.022,.005,3,.002)
      for(let j=0;j<4;j++){
        const x=side*(.2095+.013*j)
        box(x,-.196,-.892,.009,.016,.003,boostLenses[j],.0014)
        box(x,-.1875,-.891,.005,.001,.001,2)
      }
    }
    const annunciator=display(768,64)
    this.flags=annunciator
    const status=new T.Mesh(new T.PlaneGeometry(.296,.023),new T.MeshBasicMaterial({map:annunciator.texture}))
    status.position.set(0,-.196,-.892);dash.add(status)
    for(let k=-1;k<2;k++){
      const x=k*.45, y=k===0?-.363:-.377,z=-1.033
      box(x,y,z-.02,.447,.321,.101,3,.018)
      box(x,y,z,.436,.31,.093,1,.017)
      box(x,y,z+.023,.401,.281,.054,0,.009)
      box(x,y,z+.038,.391,.273,.033,3,.014)
      for(let j=0;j<6;j++){
        for(let d of [-1,1]){
          const px=x+d*.202,py=y+.107-j*.042
          box(px,py,z+.048,.024,.028,.008,3)
          box(px,py,z+.053,.018,.021,.011,j===1&&d===1?4:1,.003)
          box(px,py+.008,z+.059,.014,.0015,.001,2)
        }
        box(x+(j-2.5)*.047,y+.144,z+.047,.036,.015,.009,3)
        box(x+(j-2.5)*.047,y+.144,z+.05,.03,.012,.005,1)
        box(x+(j-2.5)*.057,y-.144,z+.048,.047,.015,.008,3,.002)
        box(x+(j-2.5)*.057,y-.144,z+.053,.022,.002,.002,j===1?9:2)
      }
      for(const sign of [-1,1]){
        for(const side of [-1,1])screw(x+side*.202,y+sign*.14,z+.048)
        box(x+sign*.186,y,z+.056,.003,.259,.003,2)
        box(x,y+sign*.129,z+.056,.369,.003,.003,2)
        for(let j=0;j<6;j++){
          box(x+sign*.202,y+.107-j*.042,z+.059,.01,.002,.003,j===1&&sign===1?3:8)
          if(sign===1)box(x+(j-2.5)*.047,y+.143,z+.053,.015,.002,.003,5)
        }
      }
      const sc=display(512,352)
      const m=new T.Mesh(new T.PlaneGeometry(.365,.251),new T.MeshBasicMaterial({map:sc.texture}))
      m.position.set(x,y,z+.056);dash.add(m);this.displays.push(sc)
    }
    placard(dash,box,screw)
    for(const side of [-1,1]){
      box(side*.526,-.574,-1.033,.273,.064,.062,0,.01)
      box(side*.526,-.574,-.999,.242,.041,.009,3,.003)
      for(const s of [-1,1])screw(side*.526+s*.128,-.574,-1.000)
    }
    this.standby=instruments.map(spec=>gauge(dash,spec,box,disc,screw))
    for(const side of [-1,1]){
      box(.961*side,-.359,-1.043,.114,.236,.075,0,.017)
      {
        const y=-.414
        knob(.962*side,y,-1.006,.03,-side*.9)
        for(let k=-6;k<=6;k++){
          const a=.382*k
          box(.962*side+.047*Math.sin(a),y+.047*Math.cos(a),-1.003,.0025,k%3?.004:.008,.003,k===6?4:5).rotation.z=-a
        }
      }
      box(.845*side,-.518,-1.042,.331,.086,.083,1,.012)
      for(let j=0;j<6;j++){
        const x=side*(.72+j*.05)
        box(x,-.52,-.993,.041,.061,.026,3,.003)
        box(x,-.518,-.98,.032,.05,.018,0,.003).rotation.x=j%3?.19:-.19
        box(x,-.501,-.966,.017,.005,.004,j<4?statusLenses[j]:j===4?2:9)
        for(let h=0;h<3;h++)box(x,-.528-h*.004,-.967,.021,.001,.004,2)
      }
    }
    // Extended centre console below the screens on narrow displays.
    const lower=this.lower=new T.Group()
    s.add(lower)
    function panel(x,y,z,w,h,d,i,r=.008){
      const mesh=box(x,y,z,w,h,d,i,r);lower.add(mesh);return mesh
    }
    panel(0,-1.61,-1.18,4.7,2.17,.22,3)
    // Keep the raised keypad surround below the SA-07 plate on touch screens.
    panel(0,-.742,-1.02,.39,.314,.068,1,.019)
    panel(0,-.719,-.966,.35,.267,.058,0,.016)
    for(let i=0;i<5;i++)for(let j=0;j<4;j++){
      const x=(i-2)*.062,y=-.619-j*.059
      panel(x,y,-.92,.047,.044,.02,3,.004)
      panel(x,y+.005,-.906,.022,.004,.009,i===2&&j===0?4:2,.002)
    }
    for(const side of [-1,1]){
      panel(side*.393,-.74,-1.053,.321,.318,.089,0,.027)
      for(let j=0;j<4;j++){
        panel(side*.39,-.626-j*.071,-.992,.258,.046,.019,3)
        panel(side*.377,-.626-j*.071,-.973,.071,.043,.026,1)
      }
    }
    for(const side of [-1,1]){
      // Padded side bolsters with welt cord, finger recesses and lever detents.
      panel(.579*side,-.911,-.965,.156,.694,.224,6,.061)
      panel(.536*side,-.902,-.854,.015,.602,.013,1,.006)
      panel(.26*side,-.839,-.955,.125,.376,.063,3,.023)
      for(let j=0;j<21;j++){
        panel(.535*side,-.615-.028*j,-.846,.003,.016,.002,7,0)
        panel(.215*side,-.658-.016*j,-.918,j%5?.011:.02,.002,.004,j%5?2:7,0)
      }
      for(let j=0;j<4;j++)screw(.462*side,-.626-j*.071,-.978,lower)
    }
    // Padded sidewalls, twin footwells, inset tread plates and heel stops.
    panel(0,-1.246,-1.106,.645,.618,.132,6,.04)
    this.pedals=[]
    for(const side of [-1,1]){
      panel(side*.402,-1.134,-.981,.215,.44,.1,0,.025)
      const foot=new T.Group()
      foot.side=side;foot.tread=new T.Group();foot.add(foot.tread)
      this.pedals.push(foot);lower.add(foot)
      foot.add(panel(side*.146,-1.191,-.961,.206,.373,.114,1,.027))
      foot.add(panel(side*.146,-1.19,-.895,.173,.262,.013,3,.006))
      foot.add(panel(side*.146,-1.343,-.878,.203,.024,.094,2,.009))
      foot.add(panel(side*.146,-1.33,-.839,.189,.018,.019,6,.005))
      for(const sign of [-1,1])screw(side*.146+sign*.072,-1.037,-.902,foot)
    }
    const finish=this.finish=surface(sun)
    crystals(this,finish)
    for(const {needle} of this.standby)batch(needle,mats,finish)
    for(const group of [s,dash,lower,...this.pedals])batch(group,mats,finish)
    // The lower console enters the field of view in portrait and wide touch
    // layouts. The real 3D levers use the same input state as the flight model.
    const handle=this.handle=new T.Group(),lever=this.lever=new T.Group()
    lower.add(handle,lever)
    handle.position.set(.265,-.968,-.873)
    // Keep the raised grips clear of the panel throughout the extended arc.
    lever.position.set(-.266,-.883,-.786)
    const item=(parent,x,y,z,w,h,d,i,r=.006)=>parent.add(box(x,y,z,w,h,d,i,r))
    item(handle,0,.076,0,.033,.165,.036,2)
    item(handle,0,.175,0,.069,.179,.061,0,.018)
    item(handle,-.008,.264,0,.116,.073,.069,1,.014)
    item(handle,.014,.273,.042,.028,.023,.014,4)
    item(handle,-.038,.253,.042,.021,.013,.012,2)
    for(let i=0;i<4;i++)item(handle,0,.133+i*.021,.032,.056,.009,.007,2,.003)
    // Paired grips share a pivot. Recessed amber witness marks and the two
    // four-cell repeaters remain visible as the handles tip forwards.
    item(lever,0,.15,0,.106,.019,.032,6,.006)
    item(lever,0,.002,0,.119,.053,.068,6,.015)
    for(const s of [-1,1]){
      const x=s*.035
      item(lever,s*.03,.09,0,.024,.19,.029,2)
      item(lever,s*.03,.094,.015,.011,.104,.003,1,.001)
      item(lever,s*.03,.123,.017,.011,.009,.002,4,.001)
      item(lever,x,.194,0,.067,.079,.114,1,.017)
      item(lever,x,.194,.055,.056,.05,.006,6,.002)
      item(lever,x,.194,.059,.056,.008,.005,4,.002)
      item(lever,x,.224,.052,.054,.014,.008,3,.002)
      for(let j=0;j<4;j++)item(lever,x+s*(j-1.5)*.012,.224,.057,.009,.009,.003,boostLenses[j],.001)
      screw(s*.04,.002,.034,lever)
    }
    batch(handle,mats,finish);batch(lever,mats,finish)
    this.trim=trim(this,finish,fasteners)
    this.map=compassMap()
    const hud=this.hud=display(720,420)
    const glass=new T.Mesh(new T.PlaneGeometry(.81,.471),new T.MeshBasicMaterial({transparent:true,map:hud.texture,depthWrite:false}))
    glass.position.set(0,.054,-1.198);s.add(glass)
    const profile=new T.Shape()
    profile.moveTo(-.273,-.165);profile.lineTo(-.301,.116)
    profile.lineTo(-.25,.17);profile.lineTo(.25,.17)
    profile.lineTo(.301,.116);profile.lineTo(.273,-.165);profile.closePath()
    const laminate=new T.ExtrudeGeometry(profile,{depth:.0038,bevelSize:.002,bevelThickness:.0018,bevelSegments:2})
    const pane=new T.Mesh(laminate,optics(sun,finish.uniforms.boost))
    pane.position.set(0,.022,-1.079);pane.rotation.x=-.17
    const edge=new T.LineSegments(new T.EdgesGeometry(new T.ShapeGeometry(profile)),new T.LineBasicMaterial({color:0xc5f6e9,transparent:true,opacity:.43}))
    pane.renderOrder=2;edge.renderOrder=3;glass.renderOrder=4
    pane.add(edge);s.add(pane)
    this.pane=pane
  }
  paint(renderer,f,aspect,light,touch){
    const sun=this.sun
    sun.position.copy(light.u.uSun.value).applyQuaternion(f.inverse)
    sun.color.setRGB(light.u.uWarm.value.x,light.u.uWarm.value.y,light.u.uWarm.value.z)
    for(const dial of this.standby)dial.point(f)
    const portrait=aspect<.87,boost=boostState(f)
    const lamps=this.finish.uniforms
    lamps.boost.value=boost.level
    lamps.up.value.set(0,1,0).applyQuaternion(f.inverse)
    lamps.veil.value=light.u.uMist?.value??0
    lamps.state.value.set(+!!f.sas,+(f.gear>.96),+!!(f.ground?f.wheelBrake:f.airbrake),+(f.gear>.04&&f.gear<.96))
    // Switch badges immediately across the detent, keeping the normal 20 Hz
    // texture budget for gauge animation and small lever movements.
    if(Math.abs(f.time-this.last)>.049||this.portrait!==portrait||this.touch!==touch||this.ab!==boost.active){
      this.last=f.time;this.portrait=portrait;this.touch=touch;this.ab=boost.active
      refresh(this,f,portrait,boost,touch)
    }
    const landscapeTouch=touch&&aspect>=1.45
    const scale=portrait?Math.min(.397,aspect*.787):landscapeTouch?.776:1
    // Recess the dashboard on touch layouts so that controls do not cover the displays.
    this.dash.position.z=this.lower.position.z=1-1/scale
    this.lower.visible=scale<1
    const detailed=!light.u.uLow?.value
    for(const layer of this.trim)layer.visible=detailed
    // Drop individual yarns when the projected cloth is below sample size.
    for(const layer of this.weave)layer.visible=detailed&&(renderer.domElement?.height??Infinity)>=1100
    this.handle.rotation.set(f.stickPitch*.26,0,-f.stickRoll*.26)
    // Linear rudder slides, with a separate toe rotation about each heel.
    if(this.lower.visible)for(const foot of this.pedals){
      const a=f.wheelBrake&&f.ground?-.085:0,s=Math.sin(a),d=1-Math.cos(a)
      foot.rotation.x=a
      foot.position.set(0,-1.343*d-.878*s,-.878*d+1.343*s-foot.side*(f.pedal||0)*.033)
    }
    // The last 20% has its own travel and a gentle lift over the detent.
    this.lever.rotation.x=.43-.8*Math.min(1,boost.command)-.24*boost.requested
    this.lever.position.y=-.883+.014*T.MathUtils.smoothstep(boost.requested,0,.25)
    this.camera.fov=portrait?62:64
    this.camera.aspect=aspect;this.camera.updateProjectionMatrix()
    renderer.autoClear=false;renderer.clearDepth();renderer.render(this.scene,this.camera);renderer.autoClear=true
  }
}
