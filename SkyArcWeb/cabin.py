p='src/cockpit.js'
s=open(p).read()
a=s.index('// This overlay')
s=s[:a]+'''// Bake the many switches and fasteners once, preserving per-vertex material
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
''' +s[a:]
s=s.replace('const sun=new T.DirectionalLight','const sun=this.sun=new T.DirectionalLight').replace('s.add(new T.HemisphereLight(0xd6eaff,0x6a7885,1.44))','s.add(new T.HemisphereLight(0xe3eeff,0x7a838c,1.83))')
s=s.replace('const boxGeometry=new T.BoxGeometry()', '''const boxGeometry=new T.BoxGeometry()
    const thread=new T.CylinderGeometry(.006,.007,.006,10)
    function screw(x,y,z,parent=dash){
      const head=new T.Mesh(thread,mats[5])
      head.position.set(x,y,z);head.rotation.x=Math.PI/2;parent.add(head)
      const slot=box(x,y,z+.003,.009,.0019,.001,3)
      slot.rotation.z=Math.sin(x*100+y*7);parent.add(slot)
    }''')
s=s.replace('      box(.935*side', '''      for(let j=0;j<12;j++){
        const p=path.getPointAt(.105+.058*j)
        screw(p.x,p.y,p.z+.041,s)
      }
      for(const [r,j,dx] of [[.006,2,.052],[.004,5,.061],[.009,1,-.039]]){
        const trim=new T.Mesh(new T.TubeGeometry(path,48,r,8,false),mats[j])
        trim.position.set(side*dx,0,.022);s.add(trim)
      }
      box(.935*side''')
s=s.replace('      for(let j=0;j<5;j++)box(side*(.715+j*.046),-.249+j*.011,-.92,.026,.031,.064,j===1?4:3,.004)','''      // Vent bank, knurled adjustment wheels and guarded toggle switches.
      box(.561*side,-.243,-1.026,.289,.068,.085,3,.012).rotation.z=side*.1
      for(let j=0;j<16;j++){
        box(side*(.442+j*.016),-.254+j*.0016,-.981,.008,.045,.008,2).rotation.z=-.24*side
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
      }''')
s=s.replace('    for(let i=0;i<7;i++)box((i-3)*.037,-.204,-.902,.021,.007,.005,i===3?4:2)','''    // Stitched glare shield, soft indicators and the angled glass combiner.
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
    status.position.set(0,-.204,-.902);dash.add(status)''')
s=s.replace('      const sc=display(512,352)', '''      for(const sign of [-1,1]){
        for(const side of [-1,1])screw(x+side*.202,y+sign*.14,z+.048)
        box(x+sign*.186,y,z+.056,.003,.259,.003,2)
        box(x,y+sign*.129,z+.056,.369,.003,.003,2)
        for(let j=0;j<6;j++){
          box(x+sign*.202,y+.107-j*.042,z+.059,.012,.002,.003,5)
          if(sign===1)box(x+(j-2.5)*.047,y+.143,z+.053,.015,.002,.003,5)
        }
      }
      const sc=display(512,352)''')
s=s.replace('    this.map=compassMap()', '''    const finish=satin()
    for(const group of [s,dash,lower])batch(group,mats,finish)
    this.map=compassMap()''')
s=s.replace('    glass.position.set(0,.054,-1.198);s.add(glass)','''    glass.position.set(0,.054,-1.198);s.add(glass)
    const profile=new T.Shape()
    profile.moveTo(-.273,-.165);profile.lineTo(-.301,.116)
    profile.lineTo(-.25,.17);profile.lineTo(.25,.17)
    profile.lineTo(.301,.116);profile.lineTo(.273,-.165);profile.closePath()
    const pane=new T.Mesh(new T.ShapeGeometry(profile),new T.MeshBasicMaterial({color:0x58fada,opacity:.052,transparent:true,depthWrite:false}))
    pane.position.set(0,.022,-1.079);pane.rotation.x=-.17
    const edge=new T.LineSegments(new T.EdgesGeometry(pane.geometry),new T.LineBasicMaterial({color:0xc5f6e9,transparent:true,opacity:.43}))
    pane.add(edge);s.add(pane)
    this.pane=pane''')
s=s.replace('  paint(renderer,f,aspect){','''  paint(renderer,f,aspect,light,touch){
    const sun=this.sun
    sun.position.copy(light.u.uSun.value).applyQuaternion(f.inverse)
    sun.color.copy(light.u.uWarm.value)
    sun.intensity=1.39+.97*Math.max(.15,sun.position.y)
    this.pane.material.opacity=.038+.07*Math.max(0,-sun.position.z)**10''')
s=s.replace('sun.color.copy(light.u.uWarm.value)','sun.color.setRGB(...light.u.uWarm.value.toArray())')
s=s.replace('      a.fillStyle=', '''      const flags=this.flags.c
      flags.fillStyle='#06121a';flags.fillRect(0,0,768,64)
      for(const [i,txt] of [f.sas?'STAB':'MAN',f.gearCmd?'DOWN':'UP',f.airbrake?'BRK':'NAV',Math.round(f.throttle*100)+'%'].entries()){
        flags.fillStyle='#1b2a38';flags.fillRect(192*i+2,4,188,56)
        words(flags,96+192*i,47,txt,43,(i===1&&f.gearCmd)||(i===2&&f.airbrake)?'#ffc048':'#88f7db')
      }
      this.flags.texture.needsUpdate=true
      a.fillStyle=''')
s=s.replace("      words(a,73,37,'MAP  N↑',23)", """      a.save();a.translate(256,176)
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
      words(a,254,342,'E '+(f.p.x/1000).toFixed(2)+'     N '+(-f.p.z/1000).toFixed(2),21,'#a4e3e9')""")
s=s.replace("c.fillStyle='#286e9a';","const sky=c.createLinearGradient(0,-200,0,0);sky.addColorStop(0,'#164579');sky.addColorStop(1,'#538ec2');c.fillStyle=sky;")
s=s.replace("      for(let i=-6;i<=6;i++)line(c,i?-47:-440,i*47,i?47:440,i*47)", """      for(let i=-12;i<=12;i++){
        const y=i*47
        line(c,i?-46:-440,y,i?46:440,y)
        if(i)words(c,69,y+6,-i*5,16)
        line(c,-19,y+23.5,19,y+23.5)
      }""")
s=s.replace("      for(let x of [60,450])", """      const vel=Math.round(f.speed*3.6),alt=Math.round(f.p.y)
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
      for(let x of [60,450])""")
a=s.index("      e.fillStyle='#091821'")
b=s.index('      const h=this.hud',a)
s=s[:a]+'''      e.fillStyle='#081723';e.fillRect(0,0,512,352)
      e.fillStyle='#122c3c';e.fillRect(0,0,512,43);e.fillRect(0,295,512,57)
      words(e,106,30,'ENG  1 + 2',21);words(e,416,30,f.sas?'STAB':'MANUAL',21,'#79f1d7')
      for(let i of [0,1])dial(e,133+246*i,160,74,f.power,'PWR '+(i+1))
      line(e,256,57,256,278,'#294654',2)
      words(e,130,272,'THR '+Math.round(f.throttle*100)+'%',22,'#97dade')
      words(e,381,272,'M '+f.mach.toFixed(2),22,'#97dade')
      words(e,135,333,'GEAR '+(f.gear<.04?'UP':f.gear>.96?'DOWN':' ...'),23,'#ffd277')
      words(e,385,333,'VS '+Math.round(f.v.y)+' M/S',21)
''' +s[b:]
s=s.replace("const landscapeTouch=matchMedia('(pointer:coarse)').matches&&aspect>=1.45","const landscapeTouch=touch&&aspect>=1.45")
open(p,'w').write(s)
