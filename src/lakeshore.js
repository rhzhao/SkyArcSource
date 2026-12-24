import {QuayKit} from './quayKit.js'
import {emerald} from './quayEmerald.js'
import {glacierCamp} from './quayGlacier.js'
import * as T from 'three'

// The original island and ice share a base mesh at each lake. Faces remain unshared so
// an ice fracture, a roof seam and a plank can have independent materials.
const vertex=`
attribute vec3 albedo;
varying vec3 vP,vBase;
void main(){
  vP=position;vBase=albedo;
  gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
}
`
const fragment=`
varying vec3 vP,vBase;
void main(){
  vec3 n=normalize(cross(dFdx(vP),dFdy(vP)));
  float grain=texture2D(uNoise,(vP.xz+vec2(.34,1.24)*vP.y)*.041).g;
  float ambient=.64+.14*n.y+.16*(grain-.44);
  vec3 lit=vec3(ambient)*(.75+.25*uWarm.b)+uWarm*max(0.,dot(n,uSun))*.58;
  vec3 col=vBase*lit*(1.-.24*shade(vP));
  gl_FragColor=vec4(air(col*(1.-planeShadow(vP)),vP),1.);
}
`
const snow=[.918,.966,.992],red=[.735,.135,.079],coal=[.097,.112,.128]
const slate=[.206,.248,.251],glass=[.087,.255,.344],timber=[.414,.244,.126]
const oak=[.721,.499,.286],white=[.895,.881,.784],amber=[1,.714,.301]
const tau=Math.PI*2

function batch(){
  const pos=[],rgb=[]
  function tri(a,b,c,color){
    pos.push(...a,...b,...c)
    rgb.push(...color,...color,...color)
  }
  function quad(a,b,c,d,color){
    tri(a,b,c,color);tri(c,d,a,color)
  }
  function box(x,y,z,w,h,d,color){
    const ring=t=>[[x-w/2,t,z-d/2],[x+w/2,t,z-d/2],[x+w/2,t,z+d/2],[x-w/2,t,z+d/2]]
    const a=ring(y-h/2),b=ring(y+h/2)
    for(let i=0;i<4;i++){
      const j=(i+1)%4
      quad(a[i],a[j],b[j],b[i],color)
    }
    quad(...b,color);quad(...a,color)
  }
  return {tri,quad,box,geometry(){
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
    g.setAttribute('albedo',new T.Uint8BufferAttribute(rgb.map(c=>Math.round(255*c)),3,true))
    g.computeBoundingSphere()
    return g
  }}
}

// Split gables, wraparound balconies, stone foundations and chimney caps.
function lodge(b,x,y,z,w,h,d,roof,floors){
  const {box,tri,quad}=b
  const top=y+h,peak=top+w*.31
  box(x,y-2.3,z,w+1,5,d+1,slate)
  box(x,y+h/2,z,w,h,d,timber)
  for(const k of [-1,1]){
    const e=x+k*(w*.5+1.3),front=z+k*d/2
    tri([x-w/2,top,front],[x+w/2,top,front],[x,peak,front],oak)
    quad([e,top-.8,z-d/2-1.5],[e,top-.8,z+d/2+1.5],
      [x,peak,z+d/2+1.5],[x,peak,z-d/2-1.5],roof)
    box(e,top-.95,z,.45,.58,d+3.1,white)
    box(x,top+.95,front,2.5,1.34,.35,glass)
    for(let f=0;f<floors;f++){
      const base=y+f*h/floors
      box(x,base+.36,front+k*.65,w+1,.43,2.6,oak)
      box(x,base+1.56,front+k*1.78,w+.56,.2,.22,white)
      for(let i=-1;i<=1;i++){
        box(x+i*w*.3,base+2.19,front,Math.min(5,w*.21),2.5,.29,i===0&&f===0?coal:glass)
        box(x+i*w*.3,base+2.26,front,.18,2.5,.43,white)
      }
      for(let i=-2;i<=2;i++)box(x+i*w*.24,base+.9,front+k*1.78,.2,1.45,.22,white)
      for(let i=-1;i<=1;i++)box(x+k*w/2,base+2.2,z+i*d*.3,.3,2.3,d*.19,glass)
    }
  }
  box(x,peak,z,.52,.45,d+3.4,roof)
  box(x+w*.29,peak-1.3,z-d*.23,1.8,6.8,1.9,slate)
  box(x+w*.29,peak+2.15,z-d*.23,2.2,.36,2.3,coal)
}

function yacht(b,x,z,size,angle,color){
  const {box,quad,tri}=b,c=Math.cos(angle),s=Math.sin(angle)
  const p=(u,y,v)=>[x+size*(u*c-v*s),738+size*y,z+size*(u*s+v*c)]
  for(const k of [-1,1]){
    const bow=p(8,1.64,0),edge=p(2,1.47,k*2.45),aft=p(-6,1.29,k*1.92)
    quad(aft,edge,bow,p(-6,1.29,0),white)
    quad(aft,edge,p(2,-.43,k*1.47),p(-6,-.43,k*1.44),color)
    quad(edge,bow,p(6,-.32,0),p(2,-.43,k*1.47),color)
  }
  box(x,738+size*10,z,.22,20*size,.22,coal)
  // Two tensioned cloth panels, a bright leech and a curved belly.
  const a=p(0,19.8,0),d=p(-6,3,0),e=p(-2.3,8,1.25),f=p(0,3,0)
  tri(a,d,e,white);tri(a,e,f,snow);tri(f,e,d,color)
  tri(p(0,16,0),p(7.6,2.1,0),p(1.2,2.3,.76),color)
}

function archipelago(b,ground){
  const {box,tri}=b
  lodge(b,-7430,756,4070,27,13,33,red,3)
  for(const k of [-1,1]){
    lodge(b,-7430+k*24,756,4065,17,8,25,red,2)
    lodge(b,-7430+k*71,756,4113,14,5,17,slate,1)
  }
  // Bell tower with an open belfry, four copper facets and a gold finial.
  const x=-7430,z=4050
  box(x,771,z,11,31,11,white)
  box(x,786,z,13.4,.8,13.4,slate)
  box(x,789,z,9.1,5.5,9.1,coal)
  const tip=[x,809,z]
  for(const k of [-1,1]){
    for(const j of [-1,1])box(x+k*4.8,789,z+j*4.8,.94,6.1,.94,white)
    tri([x+7*k,792,z-7],[x+7*k,792,z+7],tip,[.151,.386,.323])
    tri([x-7,792,z+7*k],[x+7,792,z+7*k],tip,[.113,.314,.289])
  }
  box(x,810,z,.54,4.1,.54,amber)
  // The footpath follows the actual terrain triangles down to the jetty.
  for(let i=0;i<65;i++){
    const v=4088+2*i,y=ground(x,v)
    box(x,y-.38,v,4.3,1.33,2.04,i%2?oak:[.644,.467,.298])
  }
  box(x,739.41,4249,6.4,1.15,69,oak)
  box(x,739.41,4286,51,1.16,6.3,oak)
  for(let i=0;i<4;i++){
    box(x-15,739.37,4241+i*12,24,.91,3.8,oak)
    for(const k of [-1,1])box(x+3*k,735,4241+i*12,.69,12,.69,timber)
    box(x-26,735,4241+i*12,.77,12,.77,timber)
    box(x-14,738.8,4235+i*12,12,2,4.23,i%2?white:red)
    box(x-13,740.4,4235+i*12,5.7,1.24,3.14,glass)
  }
  for(const [u,v,s,a,c] of [[-7420,4257,.86,1.51,amber],[-7503,4281,1.1,-.7,red],
    [-7775,4551,1.31,.59,red],[-7849,4503,1.05,-.6,amber],[-8015,4492,.82,.49,white],
    [-6580,4551,1.37,.23,amber],[-5280,3955,1.18,-.8,red]])yacht(b,u,v,s,a,c)
}

// Ice calving from the moraine at the far end of the cirque. Each block
// has a submerged skirt, a blue fracture face and a tilted snow crust.
function ice(b,rng,x,z,w,h,d){
  const {tri,quad}=b
  const n=5+Math.floor(3*rng()),base=[],cap=[]
  const a=rng()*tau,tilt=.65*rng(),c=Math.cos(a),s=Math.sin(a)
  for(let i=0;i<n;i++){
    const angle=i*tau/n,r=.73+.3*rng()
    const u=w*r*Math.cos(angle),v=d*r*Math.sin(angle)
    const px=u*c-v*s,pz=u*s+v*c
    base.push([x+px,1264-h*.43,z+pz])
    cap.push([x+px*.86,1264+h*(.86+.21*rng()+tilt*Math.cos(angle)),z+pz*.86])
  }
  // Meltwater hollows a waist near the surface. Above it a compressed
  // stripe of blue ice runs through the facets below a broken snow lip.
  const ring=(scale,level)=>base.map(([u,,v],i)=>[
    x+(u-x)*scale,1264+(cap[i][1]-1264)*level,z+(v-z)*scale])
  const waist=ring(.923,.12),edge=ring(.945,.23)
  const layer=ring(.918,.51),blue=ring(.9,.566),crown=ring(.875,.855)
  const crest=[x,1264+1.04*h,z]
  for(let i=0;i<n;i++){
    const j=(i+1)%n
    const seam=(a,b,c)=>quad(a[i],a[j],b[j],b[i],c)
    seam(base,waist,[.17,.604,.713])
    seam(waist,edge,[.448,.812,.849])
    seam(edge,layer,i%2?[.39,.782,.872]:[.591,.844,.925])
    seam(layer,blue,[.34,.67,.791])
    seam(blue,crown,i%3?[.61,.839,.921]:[.81,.928,.966])
    seam(crown,cap,[.782,.907,.946])
    tri(cap[i],cap[j],crest,i%3?snow:[.781,.893,.942])
  }
}
function glacier(b,l,ground,rng){
  const {box}=b
  // Clustered ice fields break up into small drifting pieces away from shore.
  for(const [u,v,n,r] of [[1640,272,63,425],[1170,-622,28,362],[-912,-430,38,299],
    [-1285,249,26,286],[-432,215,13,204],[735,-251,9,183]]){
    for(let i=0;i<n;i++){
      const a=rng()*tau,s=r*Math.sqrt(rng())
      const du=u+Math.cos(a)*s,dv=v+Math.sin(a)*s
      const x=l.x+du*l.c+dv*l.s,z=l.z-du*l.s+dv*l.c
      const depth=l.y-ground(x,z)
      if(depth<1.2)continue
      const w=3+(1-s/r)*rng()**2*88
      ice(b,rng,x,z,w,w*(.055+rng()**2*.49),w*(.33+.74*rng()))
    }
  }
  for(let i=0;i<37;i++){
    const u=1720+rng()*230,v=43+rng()*273
    const x=l.x+u*l.c+v*l.s,z=l.z-u*l.s+v*l.c
    ice(b,rng,x,z,23+42*rng(),26+53*rng(),37+45*rng())
  }
  // Detached brash ice is concentrated in streaks near the glacier.
  for(let i=0;i<236;i++){
    const u=1128+762*rng(),v=-510+416*Math.sin(.0065*u)+123*rng()
    const x=l.x+u*l.c+v*l.s,z=l.z-u*l.s+v*l.c
    if(ground(x,z)>l.y-1.5)continue
    const w=1.7+10.1*rng()
    ice(b,rng,x,z,w,.28+1.48*rng(),w*(.36+.4*rng()))
  }
  // Bright red mountain refuge and radio mast on exposed rock.
  const x=8829,z=-7332,y=1319
  box(x,y-4.8,z,32,10,16,slate)
  lodge(b,x,y,z,16,8,12,red,2)
  box(x+12,y+11,z,1.03,23,1.03,white)
  for(let k=0;k<3;k++){
    box(x+12,y+8+6*k,z,1.16,3,1.16,red)
    box(x+12,y+9+6*k,z,.38,.38,7-1.5*k,coal)
  }
  box(x+12,y+23,z,1.17,1.3,1.17,amber)
}

export function lakeshore(l,ground,rng,light){
  const b=batch()
  if(l.cold)glacier(b,l,ground,rng)
  else archipelago(b,ground)
  const mesh=new T.Mesh(b.geometry(),light.material(vertex,fragment))
  mesh.matrixAutoUpdate=false
  const kit=new QuayKit(ground,l.y)
  const near=new T.Group()
  mesh.name=l.cold?'Glacier plateau':'Emerald islands'
  mesh.add(near)
  const animate=l.cold?glacierCamp(kit,ground,light,mesh):null
  if(!l.cold)emerald(kit,ground)
  const boxes=kit.build(mesh,near,light)
  const fixtures=kit.updateFixtures
  const anchor=l.cold?new T.Vector3(8829,1319,-7332):new T.Vector3(-7430,756,4070)
  const ice=new T.Vector3(8241,1321,-9881)
  mesh.updateShore=(eye,low,time)=>{
    const d=Math.min(anchor.distanceTo(eye),l.cold?ice.distanceTo(eye):Infinity)
    near.visible=d<(low?790:1550)
    boxes.count=d<(low?1490:2350)?boxes.instanceMatrix.count:boxes.userData.structural
    if(near.visible)fixtures(eye,low)
    if(animate)animate(time)
  }
  return mesh
}
