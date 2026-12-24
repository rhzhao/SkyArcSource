import * as T from 'three'

// Deposited in world space, independent of both camera movement and bank.
// Resampling by distance prevents stretches or gaps on slower render frames.
const sectors=[.33,-.52,1.07,-1.24]
const SPACING=1.25, COUNT=144, LIFE=1.65
const clamp=x=>Math.max(0,Math.min(1,x))
function ramp(lo,hi,x){
  const u=clamp((x-lo)/(hi-lo))
  return u*u*(3-2*u)
}
function sample(){
  return {p:new T.Vector3(),q:new T.Quaternion(),t:0,d:0,tip:0,root:0,cloud:0,shed:0,lift:1}
}
function interpolate(out,a,b,k,d){
  out.p.lerpVectors(a.p,b.p,k)
  out.q.slerpQuaternions(a.q,b.q,k)
  out.t=a.t+(b.t-a.t)*k;out.d=d
  out.tip=a.tip+(b.tip-a.tip)*k
  out.root=a.root+(b.root-a.root)*k
  out.cloud=a.cloud+(b.cloud-a.cloud)*k
  out.shed=a.shed+(b.shed-a.shed)*k
  out.lift=a.lift+(b.lift-a.lift)*k
}

// Each bounding box encloses an elongated, overlapping volume. Transform
// the eye ray to a unit ball and integrate the density (1-r²)² along it.
// Its projected optical depth is proportional to (1-r_perp²)^(5/2).
const vertex=`
attribute vec4 startRadius,endOpacity;
varying vec3 vEye,vLocal,vWorld;
varying float vOpacity;
void main(){
  vec3 delta=endOpacity.xyz-startRadius.xyz;
  float s=max(.001,length(delta));
  vec3 centre=startRadius.xyz+delta*.5;
  vec3 axis=delta/s;
  vec3 side=normalize(cross(axis,abs(axis.y)<.95?vec3(0,1,0):vec3(1,0,0)));
  mat3 basis=mat3(side,cross(axis,side),axis);
  vec3 extent=vec3(startRadius.ww,max(startRadius.w,1.64*s));
  vWorld=centre+basis*(position*extent);
  vLocal=position;
  vEye=((cameraPosition-centre)*basis)/extent;
  vOpacity=endOpacity.w*smoothstep(2.5,8.,distance(cameraPosition,centre));
  gl_Position=projectionMatrix*viewMatrix*vec4(vWorld,1.);
}`
const fragment=`
varying vec3 vEye,vLocal,vWorld;
varying float vOpacity;
void main(){
  vec3 ray=vLocal-vEye;
  float at=-dot(ray,vEye)/max(1.e-7,dot(ray,ray));
  vec3 peak=vEye+ray*at;
  float h=1.-dot(peak,peak);
  if(h<=0.||at<=0.)discard;
  vec3 p=cameraPosition+(vWorld-cameraPosition)*at;
  vec2 q=p.xz+vec2(.36,.79)*p.y;
  vec3 eddy=texture2D(uNoise,q*.022+vec2(-.021,.008)*uTime).rgb;
  float grain=texture2D(uNoise,q*.094+eddy.gr*.12+vec2(.023,-.04)*uTime).r;
  float textureWeight=smoothstep(.09,.8,eddy.r*.62+grain*.38);
  float density=vOpacity*h*h*sqrt(h)*(.13+textureWeight*1.04);
  vec3 dir=normalize(vWorld-cameraPosition);
  float forward=pow5(max(dot(dir,uSun),0.));
  vec3 mist=mix(vec3(.61,.703,.815),vec3(.981,.986,1.),.5+.42*grain);
  mist+=uRadiance*(.082+.22*forward);
  gl_FragColor=vec4(mist,density);
}`

export class Wake{
  constructor(scene,light){
    this.ring=Array.from({length:COUNT},sample)
    this.prev=sample();this.live=sample()
    this.point=new T.Vector3();this.last=new T.Vector3()
    // Two tip cores, two entrained spirals, two shorter wing-root vortices,
    // plus eight short, transient filaments peeled off the collar.
    const data=this.data=new T.InstancedInterleavedBuffer(new Float32Array(14*COUNT*8),8)
    data.setUsage(T.DynamicDrawUsage)
    const g=this.geometry=new T.InstancedBufferGeometry()
    const box=new T.BoxGeometry(2,2,2)
    g.index=box.index;g.setAttribute('position',box.attributes.position)
    g.setAttribute('startRadius',new T.InterleavedBufferAttribute(data,4,0))
    g.setAttribute('endOpacity',new T.InterleavedBufferAttribute(data,4,4))
    const material=light.material(vertex,fragment,{},{
      side:T.FrontSide,transparent:true,depthWrite:false,depthTest:true
    })
    const mesh=this.mesh=new T.Mesh(g,material)
    mesh.frustumCulled=false;mesh.renderOrder=7
    scene.add(mesh)
    this.reset()
  }
  reset(){
    this.mesh.visible=false;this.geometry.instanceCount=0
    this.count=this.head=0;this.next=0
    this.lastWet=-Infinity;this.prev.t=-1;this.prev.d=0;this.lastShed=this.lastEmission=-Infinity
  }
  update(f,dt,low,cloud,moisture,active,shed=0){
    if(!active){this.reset();return}
    const a=this.prev,b=this.live
    if(f.time<a.t)this.reset()
    if(!(dt>0)||a.t===f.time)return
    const elapsed=f.time-a.t
    let step=f.p.distanceTo(a.p)
    if(a.t<0||elapsed>.35||step>Math.max(18,elapsed*f.speed*2.2)){
      this.reset()
      step=0
    }
    const angle=Math.abs(f.aoa||0),load=Math.abs(f.load||0)
    const flow=f.ground?0:ramp(39,100,f.speed)*(1-ramp(.65,1.42,angle))*(1-ramp(.28,1.3,Math.abs(f.slip||0)))
    const humid=ramp(.13,.89,clamp(moisture))
    const high=Math.max(ramp(.048,.22,angle),ramp(1.12,4.8,load))
    const wet=flow*ramp(.005,.83,clamp(cloud))
    b.p.copy(f.p);b.q.copy(f.q);b.t=f.time;b.d=a.d+step
    b.cloud=wet;b.shed=shed
    if(wet>.01)this.lastWet=b.t
    b.tip=Math.max(wet,flow*high*(.03+.97*humid))
    b.root=Math.max(.58*wet,flow*(.03+.97*humid)*Math.max(ramp(.085,.29,angle),ramp(2.25,6,load)))
    b.lift=Math.tanh((f.load||0)*.9)
    if(shed>.004)this.lastShed=b.t
    if(b.tip>.005||b.root>.005||shed>.004)this.lastEmission=b.t
    while(this.next<=b.d){
      const k=step>0?clamp((this.next-a.d)/step):1
      interpolate(this.ring[this.head],a,b,k,this.next)
      this.next+=SPACING
      this.head=(this.head+1)%COUNT
      this.count=Math.min(this.count+1,COUNT)
    }
    this.geometry.instanceCount=0
    if(b.t-this.lastEmission<LIFE){
      for(let side=-1;side<=1;side+=2){
        this.strand(side,0,low?2:1)
        if(!low||b.cloud>.01||b.t-this.lastWet<1.3)this.strand(side,1,low?3:1)
        this.strand(side,2,1)
        if(b.t-this.lastShed<.23){
          for(let arm=0;arm<(low?2:4);arm++)this.peel(side,arm)
        }
      }
    }
    const n=this.geometry.instanceCount
    this.mesh.visible=n>0
    if(n){
      this.data.clearUpdateRanges()
      this.data.addUpdateRange(0,n*8)
      this.data.needsUpdate=true
    }
    this.live=a;this.prev=b
  }
  // Sheets lifted off the cone keep their emission pose in world space.
  // Opposite curl directions, staggered origins and individual lifetimes
  // produce separated, thinning rolls rather than persistent contrails.
  peel(side,arm){
    const {live,point,last}=this,buffer=this.data.array
    let previous=0,width=0
    for(let i=-1;i<this.count;i++){
      const s=i<0?live:this.ring[(this.head-1-i+COUNT)%COUNT]
      const age=live.t-s.t,d=live.d-s.d
      if(age>.225||d>64)break
      if(i>=0&&d<.06)continue
      const frac=arm*.753+side*.66
      const u=.144*s.d+frac*3.74
      const roll=age*(33+arm*4)+.187*d+frac*2.3+.57*Math.sin(.079*s.d)
      const open=ramp(.1,17,d)
      const angle=sectors[arm]+.101*Math.sin(u*.61)+open*.135*Math.sin(roll)
      const radial=(4.78+.76*Math.sin(frac*2.8)+.39*Math.cos(u))+
        (1.14+Math.cos(roll)*.94)*open+.013*d
      point.set(side*radial*Math.cos(angle),radial*Math.sin(angle)*.9-.019*d,2.12+arm*.18)
      point.applyQuaternion(s.q).add(s.p)
      point.x+=age*1.9
      const phase=.54+.46*Math.sin(.205*s.d+frac*7.15)
      const fade=(1-ramp(.018,.115+.021*arm,age))*(1-ramp(7,58,d))
      const opacity=s.shed*(.12+.32*phase)*fade
      const radius=.64+.33*Math.sin(u*.55)+.033*d
      if(i>=0&&opacity+previous>.003&&last.distanceToSquared(point)>.0001){
        const k=this.geometry.instanceCount++*8
        buffer[k]=last.x;buffer[k+1]=last.y;buffer[k+2]=last.z;buffer[k+3]=(width+radius)*.5
        buffer[k+4]=point.x;buffer[k+5]=point.y;buffer[k+6]=point.z;buffer[k+7]=(previous+opacity)*.34
      }
      previous=opacity;width=radius;last.copy(point)
    }
  }
  strand(side,kind,stride){
    const {live,point,last}=this,root=kind===2,spiral=kind===1
    const array=this.data.array
    const limit=root?28:spiral?120:168
    let previous=0,width=0
    for(let i=-1;i<this.count;i=i<0?0:i+stride){
      const s=i<0?live:this.ring[(this.head-1-i+COUNT)%COUNT]
      const age=live.t-s.t,d=live.d-s.d
      if(age>LIFE||d>limit+stride*SPACING)break
      if(i>=0&&d<.06)continue
      const wet=s.cloud
      const swirl=(root?.68:.37-.19*wet)*d+age*(3.1+wet*6.4)
      const phase=swirl+.36*Math.sin(s.d*.117+side*.67)+.14*Math.sin(s.d*.61)
      const spiralRadius=(root?.26:spiral?.73+wet*(1.18+age*1.32):.19+wet*.23)*ramp(0,root?6:16,d)
      // The SA-07 mesh's trailing-edge corners and inner leading edges.
      const x=root?2.081+.84*(1-Math.exp(-d*.18)):7.38-.88*(1-Math.exp(-d*.042))
      const y=root?.107+.28*s.lift*ramp(0,5,d):-.25-s.lift*(age*1.7+.012*d)
      point.set(side*(x+spiralRadius*Math.cos(phase)),y+s.lift*spiralRadius*Math.sin(phase),root?-3.405:3.49)
      point.applyQuaternion(s.q).add(s.p)
      // Light lateral shear and diffusion, strongest at a cloud boundary.
      point.x+=age*(.68+.42*Math.sin(.14*s.d+side))
      point.y+=age*.33*Math.cos(.085*s.d-.4*side)
      const lifetime=root?.24:.68+wet*.97
      const fade=(1-ramp(.05*limit,limit,d))*(1-ramp(.24*lifetime,lifetime,age))
      const opacity=(root?s.root*.41:spiral?s.tip*(.32+.22*wet):s.tip*.37)*fade
      const radius=root?.18+.027*d:spiral?.15+.012*d+.34*wet:.145+.013*d+wet*(.25+.014*d)
      if(i>=0&&opacity+previous>.008&&last.distanceToSquared(point)>.0001){
        const k=this.geometry.instanceCount++*8
        array[k]=last.x;array[k+1]=last.y;array[k+2]=last.z;array[k+3]=(width+radius)*.5
        array[k+4]=point.x;array[k+5]=point.y;array[k+6]=point.z
        array[k+7]=(previous+opacity)*.32
      }
      last.copy(point);previous=opacity;width=radius
    }
  }
}
