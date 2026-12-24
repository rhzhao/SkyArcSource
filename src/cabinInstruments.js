import * as T from 'three'

// Centre, radius and face depth are shared by the chassis, trim and crystal.
// Four compact instruments fit the existing vent and selector cutouts.
const pi=Math.PI
const sweep=(low,high)=>v=>4.8*(T.MathUtils.clamp(v,low,high)-low)/(high-low)-2.4
export const instruments=[
  {name:'load',label:'G',unit:'LOAD',x:-.790,y:-.350,z:-.987,r:.081,
    read:f=>f.load,angle:sweep(-4,10),marks:[-4,-2,0,2,4,6,8,10],div:8},
  {name:'climb',label:'M/S',unit:'CLIMB',x:.790,y:-.350,z:-.987,r:.081,
    read:f=>f.v.y,angle:sweep(-100,100),marks:[-100,-75,-50,-25,0,25,50,75,100],div:5},
  {name:'speed',label:'M',x:-.529,y:-.178,z:-.961,r:.037,
    read:f=>f.mach,angle:sweep(0,1.6),marks:[0,.4,.8,1.2,1.6],div:4},
  {name:'height',label:'AGL',unit:'KM',x:.529,y:-.178,z:-.961,r:.037,
    read:f=>f.agl/1000,angle:v=>4.8*Math.sqrt(T.MathUtils.clamp(v,0,6)/6)-2.4,
    marks:[0,.5,1.5,3,6],div:4},
  {name:'heading',x:-.954,y:-.304,z:-.988,r:.037,read:f=>f.heading,angle:v=>v,
    marks:[0,pi/2,pi,pi*1.5,pi*2],text:['N','E','S','W'],div:9},
  {name:'roll',x:.954,y:-.304,z:-.988,r:.037,read:f=>f.bank,angle:v=>v,
    marks:[-pi,-pi/2,-pi/4,0,pi/4,pi/2,pi],text:['180','90','45','0','45','90'],div:3}
]

function scalePrint(spec){
  const {r,name,label,unit,angle,marks,div,text}=spec
  const compact=r<.05,size=compact?256:384
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=size
  const c=canvas.getContext('2d')
  c.translate(size*.5,size*.5);c.scale(size/384,size/384)
  const face=c.createRadialGradient(-18,-26,39,0,0,192)
  face.addColorStop(0,'#243344');face.addColorStop(.68,'#101f2a')
  face.addColorStop(.92,'#0b151f');face.addColorStop(1,'#02060c')
  c.fillStyle=face;c.fillRect(-192,-192,384,384)
  const band=(r,w,t,a=0,b=2*pi)=>{
    c.lineWidth=w;c.strokeStyle=t;c.beginPath();c.arc(0,0,r,a-pi/2,b-pi/2);c.stroke()
  }
  band(181,2,'#637988')
  if(name==='roll'){
    c.fillStyle='#5b402f';c.beginPath();c.arc(0,0,95,0,pi);c.fill()
    c.fillStyle='#296282';c.beginPath();c.arc(0,0,95,pi,2*pi);c.fill()
    band(96,3,'#bcdddf')
  }else if(name==='load'){
    band(179,7,'#ef8641',angle(-4),angle(-2))
    band(179,7,'#ef8641',angle(7),angle(10))
  }else if(name==='speed')band(180,9,'#ffac44',angle(1),angle(1.6))
  else if(name==='height')band(180,9,'#ffac44',angle(0),angle(.1))
  else if(name==='climb')band(180,6,'#56c1b9',angle(-10),angle(10))
  band(65,2,'#365363')
  c.textAlign='center';c.textBaseline='middle'
  c.shadowColor='#86eaff80';c.shadowBlur=4
  c.font='bold '+(compact?37:29)+'px Menlo,monospace'
  const circular=!!text
  for(let i=0;i<marks.length;i++){
    if(circular&&i===marks.length-1)break
    const a=angle(marks[i]),count=i===marks.length-1?1:div
    for(let j=0;j<count;j++){
      const v=marks[i]+(j?(marks[i+1]-marks[i])*j/div:0)
      c.save();c.rotate(angle(v))
      c.fillStyle=j?'#bbdce4':name==='heading'&&i===0?'#ffbe5a':'#f2fcff'
      const width=j?compact?4:3:compact?8:6
      c.fillRect(-width/2,-173,width,j?13:28)
      c.restore()
    }
    const d=compact?114:120
    c.fillStyle=name==='heading'&&i===0?'#ffbd57':'#effcff'
    c.fillText(text?text[i]:String(marks[i]),d*Math.sin(a),-d*Math.cos(a),compact?75:73)
  }
  if(label){
    c.fillStyle='#ffd28b';c.font='bold '+(compact?39:32)+'px Menlo,monospace'
    c.fillText(label,0,83)
    if(unit){
      c.font='bold '+(compact?30:21)+'px Menlo,monospace'
      c.fillStyle='#aacace';c.fillText(unit,0,129)
    }
  }
  const t=new T.CanvasTexture(canvas)
  t.colorSpace=T.SRGBColorSpace
  return t
}

export function gauge(dash,spec,box,disc,screw){
  const {x,y,z,r,name}=spec
  const compact=r<.05,k=r/.081
  const face=new T.Mesh(new T.CircleGeometry(r,64),new T.MeshBasicMaterial({map:scalePrint(spec)}))
  face.position.set(x,y,z);face.name='Face · '+name;dash.add(face)
  const w=compact?.103:.215,h=compact?.091:.225
  box(x,y,z-.047,w,h,.058,1,.013)
  for(const i of [-1,1])for(const j of [-1,1]){
    if(compact){
      disc(x+i*.043,y+j*.036,z-.015,.0045,.005,3)
      disc(x+i*.043,y+j*.036,z-.012,.003,.002,5,8)
    }else screw(x+i*.088,y+j*.09,z-.016)
  }
  for(const [radius,depth,finish] of [[.102,-.023,3],[.098,-.019,2],[.094,-.015,0],[.087,-.011,5],[.085,-.008,3]]){
    disc(x,y,z+depth*k,radius*k,.012*k,finish,48)
  }
  const needle=new T.Group()
  needle.name='Hand · '+name
  needle.position.set(x,y,z+.0025*k);dash.add(needle)
  const hand=(dx,dy,dz,w,h,d,m)=>needle.add(box(dx*k,dy*k,dz*k,w*k,h*k,d*k,m,.0005))
  if(name==='roll'){
    for(const s of [-1,1]){
      hand(s*.032,0,0,.049,.006,.003,10)
      hand(s*.052,.006,0,.007,.015,.003,10)
    }
    hand(0,.059,0,.008,.021,.003,8)
  }else{
    const w=compact?.008:.004
    hand(0,.025,0,w,.089,.0025,8)
    hand(0,.063,.001,w+.001,.017,.002,name==='heading'?10:9)
    hand(0,-.017,.001,.012,.011,.003,6)
    hand(0,-.017,.003,.008,.003,.001,7)
  }
  for(const [radius,depth,index] of [[.010,.002,3],[.008,.003,7],[.006,.004,1],[.002,.005,5]]){
    needle.add(disc(0,0,depth*k,radius*k,.0012*k,index,24))
  }
  return {needle,point(f){needle.rotation.z=-spec.angle(spec.read(f))}}
}

// Six convex covers share one glass mesh. The covers catch a narrow strip
// of daylight when the aircraft rolls without washing out the scales.
export function crystals(cabin,finish){
  const shell=new T.SphereGeometry(1,64,16,0,2*pi,0,pi/2).rotateX(pi/2)
  const material=new T.ShaderMaterial({
    transparent:true,depthWrite:false,
    uniforms:finish.uniforms,
    vertexShader:`
      varying vec3 p,n;
      varying float radius;
      void main(){
        p=(modelViewMatrix*instanceMatrix*vec4(position,1.)).xyz;
        n=normalize(vec3(position.xy*.19,position.z));
        radius=length(position.xy);
        gl_Position=projectionMatrix*vec4(p,1.);
      }`,
    fragmentShader:`
      uniform vec3 sun,warm,up;
      uniform float veil;
      varying vec3 p,n;
      varying float radius;
      void main(){
        vec3 ray=reflect(normalize(p),normalize(n));
        float rim=smoothstep(.78,1.,radius);
        float sky=dot(ray,up);
        float glint=pow(max(0.,dot(ray,sun)),82.)*(1.-veil);
        float streak=smoothstep(.09,.12,sky)*(1.-smoothstep(.12,.34,sky));
        float opacity=.014+.036*smoothstep(-.25,.2,sky)+.07*rim+.071*streak+.155*glint;
        gl_FragColor=vec4(mix(vec3(.34,.65,.88),warm,glint),opacity);
        #include <colorspace_fragment>
      }`
  })
  const lenses=new T.InstancedMesh(shell,material,instruments.length)
  lenses.name='Sapphire covers'
  for(const [i,{x,y,z,r}] of instruments.entries()){
    lenses.setMatrixAt(i,new T.Matrix4().makeScale(r,r,r*.19).setPosition(x,y,z+.0002))
  }
  lenses.computeBoundingSphere();lenses.renderOrder=1;cabin.dash.add(lenses)
}
