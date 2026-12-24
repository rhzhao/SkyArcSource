import * as T from 'three'
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js'
import {compassMap} from './map.js'
import {gates} from './physics.js'

function display(w,h){
  const c=document.createElement('canvas')
  c.width=w;c.height=h
  const t=new T.CanvasTexture(c)
  t.colorSpace=T.SRGBColorSpace
  t.minFilter=T.LinearFilter;t.generateMipmaps=false
  return {c:c.getContext('2d'),texture:t}
}
function words(c,x,y,value,size=24,tint='#e6fbff'){
  c.fillStyle=tint;c.font='600 '+size+'px Menlo,monospace';c.textAlign='center';c.fillText(value,x,y)
}
function line(c,x,y,a,b,col='#d7fffe',width=2){
  c.strokeStyle=col;c.lineWidth=width;c.beginPath();c.moveTo(x,y);c.lineTo(a,b);c.stroke()
}
// Bake the many switches and fasteners once, preserving per-vertex material
// colours. Draw only one static mesh per moving console section.
function batch(group,mats,material){
  const pos=[],nor=[],col=[],uv=[],ix=[]
  const n=new T.Matrix3(),v=new T.Vector3()
  for(const part of [...group.children]){
    if(!mats.includes(part.material))continue
    part.updateMatrix()
    n.getNormalMatrix(part.matrix)
    const geom=part.geometry,attr=geom.attributes
    const base=pos.length/3
    const {r,g,b}=part.material.color
    for(let i=0;i<attr.position.count;i++){
      v.fromBufferAttribute(attr.position,i).applyMatrix4(part.matrix)
      pos.push(v.x,v.y,v.z)
      uv.push((v.x+.27*v.z)*4.5,(v.y+.429*v.z)*4.5)
      v.fromBufferAttribute(attr.normal,i).applyNormalMatrix(n)
      nor.push(v.x,v.y,v.z);col.push(r,g,b)
    }
    if(geom.index)for(const id of geom.index.array)ix.push(id+base)
    else for(let i=0;i<attr.position.count;i++)ix.push(base+i)
    group.remove(part)
    geom.dispose()
  }
  const geom=new T.BufferGeometry()
  for(const [key,array,num] of [['position',pos,3],['normal',nor,3],['color',col,3],['uv',uv,2]])geom.setAttribute(key,new T.Float32BufferAttribute(array,num))
  geom.setIndex(ix);group.add(new T.Mesh(geom,material))
}
function satin(){
  const surface=display(128,128),g=surface.c
  g.fillStyle='#f3f4f7';g.fillRect(0,0,128,128)
  for(let i=0;i<128;i+=2)for(let j=0;j<128;j+=2){
    g.fillStyle=((i+j)%6===0)?'#d5d9df':'#feffff';g.fillRect(i,j,1,2)
  }
  const t=surface.texture
  t.wrapS=t.wrapT=T.RepeatWrapping
  t.generateMipmaps=true;t.minFilter=T.LinearMipmapLinearFilter
  return new T.MeshStandardMaterial({map:t,vertexColors:true,roughness:.51,metalness:.26})
}
function dial(c,x,y,r,ratio,label){
  c.save();c.translate(x,y)
  for(let i=0;i<=30;i++){
    const a=Math.PI*(.76+i/30*1.48),dx=Math.cos(a),dy=Math.sin(a)
    const k=i%5?6:14
    line(c,dx*(r+6),dy*(r+6),dx*(r+k+6),dy*(r+k+6),i>25?'#ffb746':'#96bbc3',i%5?1.4:3)
  }
  for(const [q,color] of [[1,'#294a56'],[ratio,'#59eacd']]){
    c.strokeStyle=color;c.lineWidth=10;c.beginPath();c.arc(0,0,r,Math.PI*.76,Math.PI*(.76+1.48*q));c.stroke()
  }
  const a=Math.PI*(.76+1.48*ratio)
  line(c,Math.cos(a)*(r-20),Math.sin(a)*(r-20),Math.cos(a)*(r+7),Math.sin(a)*(r+7),'#fff9c2',4)
  words(c,0,13,Math.round(ratio*100)+'%',35)
  words(c,0,r-1,label,17,'#99b7c4');c.restore()
}
// This overlay uses its own near and far planes, keeping depth precision for small parts.
export class Cockpit{
  scene=new T.Scene()
  camera=new T.PerspectiveCamera(58,1,.02,4)
  displays=[];last=-1
  constructor(){
    const s=this.scene, dash=this.dash=new T.Group()
    s.add(dash)
    s.add(new T.HemisphereLight(0xe3eeff,0x7a838c,1.83))
    const sun=this.sun=new T.DirectionalLight(0xffe4c8,2.16);sun.position.set(-.7,1.6,.55);s.add(sun)
    const mats=[0x152131,0x2b3948,0x536376,0x080e15,0xffb443,0xa9b8c6].map(color=>new T.MeshStandardMaterial({color,metalness:.24,roughness:.59}))
    const boxGeometry=new T.BoxGeometry()
    const thread=new T.CylinderGeometry(.006,.007,.006,10)
    function screw(x,y,z,parent=dash){
      const head=new T.Mesh(thread,mats[5])
      head.position.set(x,y,z);head.rotation.x=Math.PI/2;parent.add(head)
      const slot=box(x,y,z+.003,.009,.0019,.001,3)
      slot.rotation.z=Math.sin(x*100+y*7);parent.add(slot)
    }
    function box(x,y,z,w,h,d,i=0,r=0){
      const mesh=new T.Mesh(r?new RoundedBoxGeometry(w,h,d,2,r):boxGeometry,mats[i])
      if(!r)mesh.scale.set(w,h,d)
      mesh.position.set(x,y,z);dash.add(mesh);return mesh
    }
    for(const side of [-1,1]){
      const path=new T.CatmullRomCurve3([new T.Vector3(side*.85,-.42,-.84),new T.Vector3(side*.982,.052,-1.02),new T.Vector3(side*.885,.442,-1.03),new T.Vector3(side*.57,.699,-1.05),new T.Vector3(0,.80,-1.1)])
      for(const [r,j,dy] of [[.042,0,0],[.010,2,-.036],[.006,5,.041]]){
        const rim=new T.Mesh(new T.TubeGeometry(path,40,r,8,false),mats[j]);rim.position.y=dy;s.add(rim)
      }
      for(let j=0;j<12;j++){
        const p=path.getPointAt(.105+.058*j)
        screw(p.x,p.y,p.z+.041,s)
      }
      for(const [r,j,dx] of [[.006,2,.052],[.004,5,.061],[.009,1,-.039]]){
        const trim=new T.Mesh(new T.TubeGeometry(path,48,r,8,false),mats[j])
        trim.position.set(side*dx,0,.022);s.add(trim)
      }
      box(.935*side,-.386,-1.035,.48,.22,.24,0,.033).rotation.z=side*.31
      box(.91*side,-.297,-1.032,.5,.019,.23,2,.006).rotation.z=side*.31
      box(.514*side,-.36,-1.18,.51,.22,.24,1,.034).rotation.z=side*.12
      // Vent bank, knurled adjustment wheels and guarded toggle switches.
      box(.561*side,-.192,-1.026,.289,.068,.085,3,.012).rotation.z=side*.1
      for(let j=0;j<16;j++){
        box(side*(.442+j*.016),-.203+j*.0016,-.981,.008,.045,.008,2).rotation.z=-.24*side
      }
      box(.786*side,-.251,-.989,.176,.042,.109,1,.009).rotation.z=side*.25
      for(let j=0;j<5;j++){
        const x=side*(.713+j*.035),y=-.246+j*.008
        box(x,y,-.941,.029,.017,.037,3,.003)
        box(x,y+.022,-.946,.008,.038,.009,5).rotation.x=j%2?.32:-.22
        box(x,y+.041,-.946,.018,.013,.022,j===1?4:2,.004)
      }
      for(let j=0;j<2;j++){
        const x=.277+j*.043
        const rim=new T.Mesh(new T.CylinderGeometry(.02,.021,.022,20),mats[3])
        rim.rotation.x=1.571;rim.position.set(x*side,-.202,-.929);dash.add(rim)
        for(let k=0;k<10;k++){
          const a=k*.628
          box((x+Math.cos(a)*.018)*side,-.202+.018*Math.sin(a),-.915,.004,.004,.018,k===3?4:2)
        }
      }
    }
    box(0,-.54,-1.30,2.8,.562,.36,3,.075)
    box(0,-.343,-1.18,1.54,.09,.26,0,.042)
    box(0,-.213,-1.12,.715,.113,.21,1,.034)
    box(0,-.157,-1.034,.77,.049,.292,0,.024)
    box(0,-.204,-.918,.31,.026,.022,3,.006)
    // Stitched glare shield, soft indicators and the angled glass combiner.
    for(let i=-31;i<=31;i++)box(.011*i,-.169,-.887,.007,.0014,.003,2)
    for(let side of [-1,1]){
      box(side*.239,-.145,-1.056,.036,.041,.157,2,.009)
      box(side*.241,-.117,-1.053,.022,.068,.092,3,.004).rotation.x=.22
      box(side*.241,-.117,-1.005,.009,.022,.012,5)
      screw(side*.355,-.167,-.89)
      screw(side*.191,-.2,-.921)
    }
    const annunciator=display(768,64)
    this.flags=annunciator
    const status=new T.Mesh(new T.PlaneGeometry(.296,.023),new T.MeshBasicMaterial({map:annunciator.texture}))
    status.position.set(0,-.204,-.902);dash.add(status)
    for(let k=-1;k<2;k++){
      const x=k*.45, y=k===0?-.363:-.377,z=-1.033
      box(x,y,z,.436,.31,.093,1,.017)
      box(x,y,z+.038,.391,.273,.033,3,.014)
      for(let j=0;j<6;j++){
        for(let d of [-1,1])box(x+d*.202,y+.107-j*.042,z+.049,.019,.019,.018,j===1&&d===1?4:2)
        box(x+(j-2.5)*.047,y+.143,z+.047,.032,.013,.009,2)
      }
      for(const sign of [-1,1]){
        for(const side of [-1,1])screw(x+side*.202,y+sign*.14,z+.048)
        box(x+sign*.186,y,z+.056,.003,.259,.003,2)
        box(x,y+sign*.129,z+.056,.369,.003,.003,2)
        for(let j=0;j<6;j++){
          box(x+sign*.202,y+.107-j*.042,z+.059,.012,.002,.003,5)
          if(sign===1)box(x+(j-2.5)*.047,y+.143,z+.053,.015,.002,.003,5)
        }
      }
      const sc=display(512,352)
      const m=new T.Mesh(new T.PlaneGeometry(.365,.251),new T.MeshBasicMaterial({map:sc.texture}))
      m.position.set(x,y,z+.056);dash.add(m);this.displays.push(sc)
    }
    const cap=new T.CylinderGeometry(.024,.027,.042,20)
    const rim=new T.CylinderGeometry(.032,.032,.026,20)
    for(let side of [-1,1]){
      for(let j=0;j<3;j++){
        const x=side*(.748+j*.073)
        for(const [g,i,z] of [[rim,2,-1.04],[cap,0,-1.014]]){
          const part=new T.Mesh(g,mats[i])
          part.rotation.x=Math.PI/2
          part.position.set(x,-.362,z);dash.add(part)
        }
        box(x,-.352,-.991,.004,.014,.004,5)
      }
      for(let j=0;j<5;j++){
        const x=side*(.693+j*.046)
        box(x,-.453,-1.018,.033,.042,.045,1,.004)
        box(x,-.443,-.992,.018,.007,.006,j===2?4:2)
      }
    }
    // Extended centre console below the screens on narrow displays.
    const lower=this.lower=new T.Group()
    s.add(lower)
    function panel(x,y,z,w,h,d,i,r=.008){
      const mesh=box(x,y,z,w,h,d,i,r);lower.add(mesh);return mesh
    }
    panel(0,-1.61,-1.18,4.7,2.17,.22,3)
    panel(0,-.73,-1.02,.39,.38,.068,1,.019)
    panel(0,-.702,-.966,.35,.286,.058,0,.016)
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
    const finish=satin()
    for(const group of [s,dash,lower])batch(group,mats,finish)
    // The lower console enters the field of view in portrait and wide touch
    // layouts. The real 3D levers use the same input state as the flight model.
    const handle=this.handle=new T.Group(),lever=this.lever=new T.Group()
    lower.add(handle,lever)
    handle.position.set(.265,-.968,-.873)
    lever.position.set(-.266,-.963,-.878)
    const item=(parent,x,y,z,w,h,d,i,r=.006)=>parent.add(box(x,y,z,w,h,d,i,r))
    item(handle,0,.076,0,.033,.165,.036,2)
    item(handle,0,.175,0,.069,.179,.061,0,.018)
    item(handle,-.008,.264,0,.116,.073,.069,1,.014)
    item(handle,.014,.273,.042,.028,.023,.014,4)
    item(handle,-.038,.253,.042,.021,.013,.012,2)
    for(let i=0;i<4;i++)item(handle,0,.133+i*.021,.032,.056,.009,.007,2,.003)
    for(const s of [-1,1]){
      item(lever,s*.03,.09,0,.024,.19,.029,2)
      item(lever,s*.035,.194,0,.067,.079,.114,1,.017)
      item(lever,s*.035,.194,.057,.058,.012,.005,4,.002)
    }
    batch(handle,mats,finish);batch(lever,mats,finish)
    this.map=compassMap()
    const hud=this.hud=display(720,420)
    const glass=new T.Mesh(new T.PlaneGeometry(.81,.471),new T.MeshBasicMaterial({transparent:true,map:hud.texture,depthWrite:false}))
    glass.position.set(0,.054,-1.198);s.add(glass)
    const profile=new T.Shape()
    profile.moveTo(-.273,-.165);profile.lineTo(-.301,.116)
    profile.lineTo(-.25,.17);profile.lineTo(.25,.17)
    profile.lineTo(.301,.116);profile.lineTo(.273,-.165);profile.closePath()
    const pane=new T.Mesh(new T.ShapeGeometry(profile),new T.MeshBasicMaterial({color:0x58fada,opacity:.052,transparent:true,depthWrite:false}))
    pane.position.set(0,.022,-1.079);pane.rotation.x=-.17
    const edge=new T.LineSegments(new T.EdgesGeometry(pane.geometry),new T.LineBasicMaterial({color:0xc5f6e9,transparent:true,opacity:.43}))
    pane.add(edge);s.add(pane)
    this.pane=pane
  }
  paint(renderer,f,aspect,light,touch){
    const sun=this.sun
    sun.position.copy(light.u.uSun.value).applyQuaternion(f.inverse)
    sun.color.setRGB(light.u.uWarm.value.x,light.u.uWarm.value.y,light.u.uWarm.value.z)
    sun.intensity=1.39+.97*Math.max(.15,sun.position.y)
    this.pane.material.opacity=.038+.07*Math.max(0,-sun.position.z)**10
    if(Math.abs(f.time-this.last)>.049){
      this.last=f.time
      const a=this.displays[0].c,c=this.displays[1].c,e=this.displays[2].c
      const flags=this.flags.c
      flags.fillStyle='#06121a';flags.fillRect(0,0,768,64)
      for(const [i,txt] of [f.activeAcro?'ACRO':f.sas?'STAB':'MAN',f.gearCmd?'DOWN':'UP',f.airbrake?'BRK':'NAV',Math.round(f.throttle*100)+'%'].entries()){
        flags.fillStyle='#1b2a38';flags.fillRect(192*i+2,4,188,56)
        words(flags,96+192*i,47,txt,43,(i===1&&f.gearCmd)||(i===2&&f.airbrake)?'#ffc048':'#88f7db')
      }
      this.flags.texture.needsUpdate=true
      a.fillStyle='#102837';a.fillRect(0,0,512,352)
      a.drawImage(this.map,256+f.p.x/64-140,256+f.p.z/64-96,280,192,0,0,512,352)
      if(f.route===3)for(const [x,,z] of gates)words(a,256+(x-f.p.x)/35,176+(z-f.p.z)/35,'○',25,'#ffbf39')
      a.save();a.translate(256,176);a.rotate(f.heading)
      words(a,0,13,'▲',41,'#ffd464');a.restore()
      a.save();a.translate(256,176)
      a.strokeStyle='#b3e8edc4';a.lineWidth=1.6
      for(let r of [76,150]){
        a.setLineDash([6,6]);a.beginPath();a.arc(0,0,r,0,Math.PI*2);a.stroke()
      }
      a.setLineDash([])
      for(let j=0;j<36;j++){
        const u=j*Math.PI/18
        line(a,150*Math.cos(u),150*Math.sin(u),160*Math.cos(u),160*Math.sin(u),'#f1fcff',2)
      }
      a.rotate(f.heading);line(a,0,-20,0,-146,'#ffdc8a',3);a.restore()
      a.fillStyle='#091720e6';a.fillRect(0,0,512,38);a.fillRect(0,318,512,34)
      words(a,64,26,'MAP   N↑',21);words(a,454,26,'5 KM',20,'#79f1d7')
      words(a,254,342,'E '+(f.p.x/1000).toFixed(2)+'     N '+(-f.p.z/1000).toFixed(2),21,'#a4e3e9')
      c.save();c.translate(256,176);c.rotate(-f.bank);c.translate(0,f.pitch*510)
      const sky=c.createLinearGradient(0,-200,0,0);sky.addColorStop(0,'#164579');sky.addColorStop(1,'#538ec2');c.fillStyle=sky;c.fillRect(-800,-1000,1600,1000)
      c.fillStyle='#715544';c.fillRect(-800,0,1600,1000)
      for(let i=-12;i<=12;i++){
        const y=i*47
        line(c,i?-46:-440,y,i?46:440,y)
        if(i)words(c,69,y+6,-i*5,16)
        line(c,-19,y+23.5,19,y+23.5)
      }
      c.restore()
      const vel=Math.round(f.speed*3.6),alt=Math.round(f.p.y)
      for(let side of [-1,1]){
        const x=256+side*196,n=side>0?alt:vel,d=side>0?50:10
        c.fillStyle='#0a2231b8';c.fillRect(x-44,18,88,313)
        for(let i=-3;i<=3;i++){
          let y=174+i*50+(n%d)*50/d
          if(y<18||y>337)continue
          line(c,x-side*45,y,x-side*34,y,'#b2f1ff',2)
          words(c,x+side*5,y+6,Math.floor(n/d)*d-i*d,18)
        }
      }
      c.fillStyle='#091720dc';c.fillRect(174,0,164,53)
      for(let x of [60,450]){c.fillStyle='#06111e';c.fillRect(x-57,139,114,66)}
      words(c,62,185,Math.round(f.speed*3.6),34);words(c,448,185,Math.round(f.p.y),34)
      words(c,256,48,Math.round((f.heading*180/Math.PI+360)%360)+'°',31)
      for(const d of [-1,1])line(c,256+d*20,177,256+d*84,177,'#ffbc31',7)
      e.fillStyle='#081723';e.fillRect(0,0,512,352)
      e.fillStyle='#122c3c';e.fillRect(0,0,512,43);e.fillRect(0,295,512,57)
      words(e,106,30,'ENG  1 + 2',21);words(e,416,30,f.activeAcro?'ACRO':f.sas?'STAB':'MANUAL',21,'#79f1d7')
      for(let i of [0,1])dial(e,133+246*i,160,74,f.power,'PWR '+(i+1))
      line(e,256,57,256,278,'#294654',2)
      words(e,130,272,'THR '+Math.round(f.throttle*100)+'%',22,'#97dade')
      words(e,381,272,'M '+f.mach.toFixed(2),22,'#97dade')
      words(e,135,333,'GEAR '+(f.gear<.04?'UP':f.gear>.96?'DOWN':' ...'),23,'#ffd277')
      words(e,385,333,'VS '+Math.round(f.v.y)+' M/S',21)
      const h=this.hud.c,col='#a1ffeb'
      h.clearRect(0,0,720,420);h.shadowColor='#002d24';h.shadowBlur=3
      h.save();h.translate(360,254);h.rotate(-f.bank);h.translate(0,f.pitch*975)
      for(let i=-10;i<=10;i++){
        let y=i*85,l=i===0?230:95
        if(Math.abs(y+f.pitch*975)>157)continue
        for(const side of [-1,1])line(h,side*33,y,side*l,y,col,2.2)
        if(i!==0)words(h,122,y+6,-5*i,17,col)
      }
      h.restore();h.beginPath();h.arc(360,254,12,0,Math.PI*2);h.strokeStyle=col;h.stroke()
      line(h,325,254,348,254,col,2.5);line(h,372,254,395,254,col,2.5)
      for(const m of [...this.displays,this.hud])m.texture.needsUpdate=true
    }
    const portrait=aspect<.87
    const landscapeTouch=touch&&aspect>=1.45
    const scale=portrait?Math.min(.397,aspect*.787):landscapeTouch?.776:1
    // Recess the dashboard on touch layouts so that controls do not cover the displays.
    this.dash.position.z=this.lower.position.z=1-1/scale
    this.lower.visible=scale<1
    this.handle.rotation.set(f.stickPitch*.26,0,-f.stickRoll*.26)
    this.lever.rotation.x=.45-.93*f.throttle
    this.camera.fov=portrait?62:64
    this.camera.aspect=aspect;this.camera.updateProjectionMatrix()
    renderer.autoClear=false;renderer.clearDepth();renderer.render(this.scene,this.camera);renderer.autoClear=true
  }
}
