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
// This overlay uses its own near and far planes, keeping depth precision for small parts.
export class Cockpit{
  scene=new T.Scene()
  camera=new T.PerspectiveCamera(58,1,.02,4)
  displays=[];last=-1
  constructor(){
    const s=this.scene, dash=this.dash=new T.Group()
    s.add(dash)
    s.add(new T.HemisphereLight(0xd6eaff,0x6a7885,1.44))
    const sun=new T.DirectionalLight(0xffe4c8,2.16);sun.position.set(-.7,1.6,.55);s.add(sun)
    const mats=[0x152131,0x2b3948,0x536376,0x080e15,0xffb443,0xa9b8c6].map(color=>new T.MeshStandardMaterial({color,metalness:.24,roughness:.59}))
    const boxGeometry=new T.BoxGeometry()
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
      box(.935*side,-.386,-1.035,.48,.22,.24,0,.033).rotation.z=side*.31
      box(.91*side,-.297,-1.032,.5,.019,.23,2,.006).rotation.z=side*.31
      box(.514*side,-.36,-1.18,.51,.22,.24,1,.034).rotation.z=side*.12
      for(let j=0;j<5;j++)box(side*(.715+j*.046),-.249+j*.011,-.92,.026,.031,.064,j===1?4:3,.004)
    }
    box(0,-.54,-1.30,2.8,.562,.36,3,.075)
    box(0,-.343,-1.18,1.54,.09,.26,0,.042)
    box(0,-.213,-1.12,.715,.113,.21,1,.034)
    box(0,-.157,-1.034,.77,.049,.292,0,.024)
    box(0,-.204,-.918,.31,.026,.022,3,.006)
    for(let i=0;i<7;i++)box((i-3)*.037,-.204,-.902,.021,.007,.005,i===3?4:2)
    for(let k=-1;k<2;k++){
      const x=k*.45, y=k===0?-.363:-.377,z=-1.033
      box(x,y,z,.436,.31,.093,1,.017)
      box(x,y,z+.038,.391,.273,.033,3,.014)
      for(let j=0;j<6;j++){
        for(let d of [-1,1])box(x+d*.202,y+.107-j*.042,z+.049,.019,.019,.018,j===1&&d===1?4:2)
        box(x+(j-2.5)*.047,y+.143,z+.047,.032,.013,.009,2)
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
    this.map=compassMap()
    const hud=this.hud=display(720,420)
    const glass=new T.Mesh(new T.PlaneGeometry(.81,.471),new T.MeshBasicMaterial({transparent:true,map:hud.texture,depthWrite:false}))
    glass.position.set(0,.054,-1.198);s.add(glass)
  }
  paint(renderer,f,aspect){
    if(Math.abs(f.time-this.last)>.049){
      this.last=f.time
      const a=this.displays[0].c,c=this.displays[1].c,e=this.displays[2].c
      a.fillStyle='#102837';a.fillRect(0,0,512,352)
      a.drawImage(this.map,256+f.p.x/64-140,256+f.p.z/64-96,280,192,0,0,512,352)
      if(f.route===3)for(const [x,,z] of gates)words(a,256+(x-f.p.x)/35,176+(z-f.p.z)/35,'○',25,'#ffbf39')
      a.save();a.translate(256,176);a.rotate(f.heading)
      words(a,0,13,'▲',41,'#ffd464');a.restore()
      words(a,73,37,'MAP  N↑',23)
      c.save();c.translate(256,176);c.rotate(-f.bank);c.translate(0,f.pitch*510)
      c.fillStyle='#286e9a';c.fillRect(-800,-1000,1600,1000)
      c.fillStyle='#715544';c.fillRect(-800,0,1600,1000)
      for(let i=-6;i<=6;i++)line(c,i?-47:-440,i*47,i?47:440,i*47)
      c.restore()
      for(let x of [60,450]){c.fillStyle='#06111e';c.fillRect(x-57,139,114,66)}
      words(c,62,185,Math.round(f.speed*3.6),34);words(c,448,185,Math.round(f.p.y),34)
      words(c,256,48,Math.round((f.heading*180/Math.PI+360)%360)+'°',31)
      for(const d of [-1,1])line(c,256+d*20,177,256+d*84,177,'#ffbc31',7)
      e.fillStyle='#091821';e.fillRect(0,0,512,352);words(e,256,39,'SKYARC   /   ENGINE',22)
      for(let i of [0,1]){
        let x=130+252*i
        for(const [ratio,color] of [[1,'#234856'],[f.power,'#69ebc2']]){
          e.strokeStyle=color;e.lineWidth=17;e.beginPath();e.arc(x,177,79,Math.PI*.78,Math.PI*(.78+1.44*ratio));e.stroke()
        }
        words(e,x,191,Math.round(f.power*100)+'%',36)
      }
      words(e,256,296,'GEAR '+(f.gear<.04?'UP':f.gear>.96?'DOWN':' ...'),29,'#ffd277')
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
    const landscapeTouch=matchMedia('(pointer:coarse)').matches&&aspect>=1.45
    const scale=portrait?Math.min(.397,aspect*.787):landscapeTouch?.776:1
    // Recess the dashboard on touch layouts so that controls do not cover the displays.
    this.dash.position.z=this.lower.position.z=1-1/scale
    this.lower.visible=scale<1
    this.camera.fov=portrait?62:64
    this.camera.aspect=aspect;this.camera.updateProjectionMatrix()
    renderer.autoClear=false;renderer.clearDepth();renderer.render(this.scene,this.camera);renderer.autoClear=true
  }
}
