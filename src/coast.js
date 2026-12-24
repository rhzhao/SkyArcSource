import {tidalRocks} from './tidalCove.js'
import {ReefWash} from './reefWash.js'
import {Spindrift,surfGLSL} from './surf.js'
import * as T from 'three'
import {formations,facies,selectedRock,CloseRocks} from './scree.js'

// The airport, harbour entrance, built waterfront and the full low-pass
// corridor are kept clear, including the radius of the largest skerries.
function navigable(x,z){
  return (z>-5280&&z<10100&&Math.abs(x)<605)
    || (x>508&&x<1820&&z>3920&&z<8510)
    || (x>-1940&&x<-830&&z>3400&&z<4240)
    || (x>390&&x<4520&&z>-5860&&z<40)
}

// Follow terrain edges through zero. An edge belongs to exactly one cell.
// All samples are on the true terrain triangles, including isolated islets.
function walk(ground,visit){
  const minX=-6144,maxX=6144
  const above=new Float32Array((maxX-minX)/32+1)
  for(let z=-12288;z<=12800;z+=32){
    let prev=0
    for(let x=minX,i=0;x<=maxX;x+=32,i++){
      const h=ground(x,z)
      if(i>0&&(prev<0)!==(h<0))visit(x-32*h/(h-prev),z)
      if(z>-12288&&(above[i]<0)!==(h<0))visit(x,z-32*h/(h-above[i]))
      prev=above[i]=h
    }
  }
}

// Stacks and cobbles inherit the strata of the adjacent headland.
const vertex=selectedRock+`
attribute vec4 site,stone;
uniform float uLow;
varying vec3 vP,vData;
varying float vStyle;
void main(){
  vStyle=floor(stone.w);
  vec3 shape=formation(vStyle);
  float seed=fract(stone.w),h=shape.y;
  float anchor=max(0.,site.y);
  float r=stone.x;
  #ifdef SHINGLE
    float range=mix(540.,270.,uLow);
  #else
    float range=mix(3750.,1950.,uLow)*mix(.46,1.,smoothstep(1.,8.,r));
  #endif
  float dist=distance(cameraPosition,vec3(site.x,anchor,site.z));
  float fade=smoothstep(range*.73,range,dist);
  vec2 axis=vec2(cos(stone.z),sin(stone.z));
  float crack=sin(31.*seed+dot(shape.xz,vec2(6.7,3.1)));
  vec2 local=shape.xz*(1.+.049*crack);
  float top=h;
  if(h>0.){
    top=h*(1.+.047*crack+.115*shape.x+.08*shape.z);
    #ifndef SHINGLE
      local+=h*vec2(.24*(seed-.5),.062*crack);
      local*=1.-h*.29*fract(seed*7.61);
    #endif
  }
  vP.xz=site.xz+mat2(axis.x,axis.y,-axis.y,axis.x)*(stone.xy*local);
  // The footing goes through the seabed, even below the trough of a wave.
  vP.y=h<0.?site.y-2.6*r-.42:anchor+site.w*top-fade*(2.1*r+site.w*1.5);
  vData=vec3(seed,top,r);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  if(fade>=1.||distance(site.xyz,uCloseRock.xyz)<uCloseRock.w)gl_Position=vec4(2.,2.,2.,1.);
}`
const fragment=surfGLSL+`
varying vec3 vP,vData;
varying float vStyle;
void main(){
  vec3 n=normalize(cross(dFdx(vP),dFdy(vP)));
  vec2 q=vec2(vP.x+.69*vP.z,vP.y+.184*vP.x-.203*vP.z);
  vec4 chip=texture2D(uNoise,q*vec2(.047,.086));
  vec4 bed=texture2D(uNoise,q*vec2(.0043,.047)+chip.gr*.014);
  float damp=1.-smoothstep(.42,2.56,vP.y+.74*(chip.r-.5));
  float seed=vData.x;
  #ifdef SHINGLE
    vec3 base=mix(vec3(.167,.172,.179),vec3(.71,.611,.476),seed);
    base=mix(base,vec3(.772,.743,.682),smoothstep(.82,.96,seed));
    base*=.93+.25*(chip.g-.41)+.14*(bed.r-.5);
    float band=abs(fract(vData.y*1.69+.74*seed+.22*chip.r)-.5);
    float ribbon=1.-smoothstep(.012,.076,band);
    base+=vec3(.187,.183,.161)*ribbon*smoothstep(.54,.66,seed);
    base*=mix(vec3(.99,.974,.916),vec3(.794,.867,.94),smoothstep(1.,4.,vStyle));
  #else
    float fissure=smoothstep(.54,.78,.67*bed.g+.33*chip.g);
    float flint=1.-smoothstep(.018,.065,abs(.75*bed.r+.25*chip.r-.68));
    float iron=smoothstep(.44,.79,seed*.75+bed.g*.25);
    vec3 base=mix(vec3(.235,.264,.288),vec3(.41,.319,.242),iron);
    base*=.993+.41*(bed.r-.49)+.31*(chip.g-.42)-.34*fissure+.16*(chip.a-.5);
    base+=vec3(.122,.115,.104)*flint;
    // Columnar basalt, soft tuff, blue slate, ferruginous sandstone,
    // rounded granite and fractured chalk weather differently at sea.
    float lift=smoothstep(.12,.69,bed.r+.13*chip.g);
    float seam=abs(fract(.59*q.y+.38*bed.r+.27*chip.g)-.5);
    float crack=1.-smoothstep(.021,.096,seam);
    float salt=smoothstep(.52,.79,.29*bed.g+.71*chip.r);
    if(vStyle<.5){
      base*=vec3(.78,.893,.998);
      base+=vec3(.102,.082,.053)*salt;
    }else if(vStyle<1.5){
      base=mix(base,vec3(.527,.399,.268),.64*lift);
      base*=1.-.22*crack;
    }else if(vStyle<2.5){
      base=base*vec3(.78,.93,1.067)+vec3(.096,.104,.126)*lift;
      base*=1.-.18*crack;
    }else if(vStyle<3.5){
      base=mix(base,vec3(.553,.325,.186),.48+.24*lift);
      base*=.987+.139*cos(vData.y*22.)+.24*flint-.29*crack;
    }else if(vStyle<4.5){
      base+=vec3(.149,.14,.131)*(.52*chip.b+.48*salt);
      base*=1.+.17*(bed.a-.5);
    }else{
      base=mix(base,vec3(.773,.724,.617),.3+.38*lift);
      base*=1.-.24*fissure-.12*crack;
    }
    // Salt-bleached caps, oxidised lichens and the dark algal tide line.
    float cap=smoothstep(.57,.89,vData.y)*smoothstep(.36,.82,n.y);
    float growth=smoothstep(.43,.64,.57*bed.r+.43*chip.r)*smoothstep(2.,6.,vP.y);
    base=mix(base,vec3(.422,.435,.206),cap*growth*.79);
    base+=cap*.22*smoothstep(.41,.69,chip.g+.18*seed);
    base=mix(base,vec3(.122,.183,.135),.56*damp*smoothstep(.30,.73,bed.r));
  #endif
  float impact=pow(max(0.,sin(arrival(vP.xz,uTime))),2.);
  float crown=.29+(2.9*impact+.38)*(.5+.57*chip.r);
  float brine=1.-smoothstep(crown-.72,crown+.12,vP.y);
  base=mix(base,vec3(.81,.929,.964),brine*(.42+.51*chip.b)*(.37+.63*impact));
  float ao=.59+.41*smoothstep(-.12,.58,vData.y);
  // A rough barnacle belt catches light just above the splash zone.
  float tide=vP.y+.63*(bed.g-.45)+.19*(chip.b-.5);
  float belt=smoothstep(.12,.39,tide)*(1.-smoothstep(.67,1.32,tide));
  base+=vec3(.192,.169,.127)*belt*smoothstep(.47,.71,chip.r+.22*(chip.a-.5));
  n=normalize(n+vec3(chip.rg-.47,bed.g-.45)*.31);
  float light=max(.0,dot(n,uSun));
  vec3 ambient=vec3(.476,.548,.645)*(.77+.21*uWarm.b+.16*n.y);
  vec3 col=base*(1.-.36*damp)*(diffuseGI(vP,n,ambient)+.72*light*uWarm)*ao;
  vec3 eye=normalize(cameraPosition-vP);
  float shine=pow(max(0.,dot(eye,reflect(-uSun,n))),29.);
  col+=damp*(.127*shine*uRadiance+.079*pow5(1.-sat(dot(eye,n)))*uHorizon);
  col*=(1.-.34*shade(vP))*(1.-planeShadow(vP));
  gl_FragColor=vec4(air(col,vP),1.);
}`

// The two meshes use immutable, spatially batched instance buffers. Only
// the small coastal sectors inside the viewing radius become draw calls.
function bank(scene,light,tiles,small){
  const base=formations(small?'shingle':'stack'),groups=new Map(),step=small?640:1152
  const close=new CloseRocks(scene,light,base,vertex,fragment,'stone',small?78:238,small)
  const mat=light.material(vertex,fragment,{uCloseRock:close.center})
  if(small)mat.defines={SHINGLE:1}
  function add(x,z,h,height,r,depth,angle,seed){
    if(navigable(x,z))return
    const i=Math.floor(x/step),j=Math.floor(z/step),id=i*256+j
    let group=groups.get(id)
    if(!group){
      group={sites:[],sizes:[]}
      groups.set(id,group)
    }
    group.sites.push(x,h,z,height)
    group.sizes.push(r,depth,angle,facies(x,z,seed)+seed)
  }
  function finish(){
    for(const {sites,sizes} of groups.values()){
      const g=new T.InstancedBufferGeometry()
      g.index=base.medium
      g.attributes={...base.attributes}
      const site=new T.InstancedBufferAttribute(new Float32Array(sites.length),4)
      const stone=new T.InstancedBufferAttribute(new Float32Array(sizes.length),4)
      g.setAttribute('site',site)
      g.setAttribute('stone',stone)
      const count=g.instanceCount=sites.length/4
      const box=new T.Box3(),point=new T.Vector3()
      let major=0,minor=count
      for(let k=0;k<sites.length;k+=4){
        const j=sizes[k]>(small?.38:3.43)?major++:--minor
        site.setXYZW(j,sites[k],sites[k+1],sites[k+2],sites[k+3])
        stone.setXYZW(j,sizes[k],sizes[k+1],sizes[k+2],sizes[k+3])
        box.expandByPoint(point.set(sites[k],0,sites[k+2]))
      }
      const c=box.getCenter(new T.Vector3())
      let radius=0
      for(let k=0;k<sites.length;k+=4){
        radius=Math.max(radius,Math.hypot(sites[k]-c.x,sites[k+2]-c.z)+2.9*sizes[k]+Math.abs(sites[k+1])+sites[k+3])
      }
      g.boundingSphere=new T.Sphere(c,radius)
      const mesh=new T.Mesh(g,mat)
      mesh.name=small?'Shingle drifts':'Basalt skerries'
      mesh.matrixAutoUpdate=false;mesh.visible=false
      scene.add(mesh)
      tiles.push({mesh,small,count,major,base})
    }
  }
  return {add,finish,close,base}
}

export class Coast{
  tiles=[]
  constructor(scene,light,ground,random){
    this.reef=new ReefWash()
    this.spray=new Spindrift(scene,light)
    const reefs=bank(scene,light,this.tiles,false),beach=bank(scene,light,this.tiles,true)
    const r=random(2761937)
    walk(ground,(x,z)=>{
      if(navigable(x,z)&&!(x>1010&&x<2210&&z> -480))return
      const dx=ground(x+24,z)-ground(x-24,z),dz=ground(x,z+24)-ground(x,z-24)
      const len=Math.hypot(dx,dz)
      if(len<1)return
      const nx=dx/len,nz=dz/len,slope=len/48
      // Eroding promontories produce offshore fins. Sheltered coves get
      // intermittent strandlines of rounded shingle rather than a rock wall.
      const shelf=.5+.28*Math.sin(.0061*x+.0048*z)+.22*Math.cos(.0092*z-.0032*x)
      const exposure=Math.min(1,.78*slope+.53*shelf)
      if(slope<.61&&ground(x-nx*6,z-nz*6)<0){
        this.spray.add(x-nx*4,z-nz*4,nx,nz,.24+.71*exposure,false)
      }
      if(r()<.028+.33*exposure*exposure){
        const detached=r()<.39,wide=detached?24+r()*81:r()*23-6
        const angle=Math.atan2(nz,nx)+(r()-.5)*1.61,ax=Math.cos(angle),az=Math.sin(angle)
        const size=3.1+exposure*(3.5+10.2*r())
        const high=r()<.32?1.29+r()*.81:.31+r()*.65
        const startX=x-nx*wide,startZ=z-nz*wide
        const tint=r(),count=5+Math.floor(r()*10)
        for(let k=0;k<count;k++){
          const t=k/count,run=(t-.22)*size*(2.9+1.44*r()),cross=(r()-.5)*size*(1.05+t)
          const u=startX-ax*run-az*cross,v=startZ-az*run+ax*cross
          const y=ground(u,v)
          if(y<-89||y>17)continue
          const width=size*(.57+.57*r())*(1.-.77*t)
          const height=1.82+high*width*(.64+.64*r())
          if(y<.28&&width>2.3){
            const px=u-nx*.72*width,pz=v-nz*.72*width
            if(ground(px,pz)<-.12)this.spray.add(px,pz,-nx,-nz,.72+Math.min(.7,width/19),true)
          }
          const depth=width*(.41+.52*r()),yaw=angle+(r()-.5)*.81
          if(y<.28&&width>1.4)this.reef.add(u,v,width,depth,yaw)
          reefs.add(u,v,y,height,width,depth,yaw,.58*tint+.42*r())
        }
      }
      if(r()<.65){
        const offset=1.15+r()*Math.min(23,8/slope)
        const size=.16+.64*r()+.71*Math.min(.8,slope),count=13+Math.floor(14*r())
        const direction=Math.atan2(nz,nx)+Math.PI/2
        for(let k=0;k<count;k++){
          const l=(r()+r()-1)*16,w=offset+(r()-.5)*6
          const u=x+nx*w-nz*l,v=z+nz*w+nx*l
          const y=ground(u,v)
          if(y<.14||y>13)continue
          const radius=size*(.14+.93*r()**2)
          beach.add(u,v,y,radius*(.26+r()*.58),radius,radius*(.38+.56*r()),direction+r()*1.7-.85,r())
        }
      }
    })
    this.cove=tidalRocks(ground,random,reefs,beach,this.reef,this.spray)
    reefs.finish();beach.finish()
    this.stacks=reefs.close;this.shingle=beach.close
  }
  update(eye,low){
    this.reef.update(eye)
    this.spray.update(eye,low,this.pass)
    for(const {mesh,small,count,major,base} of this.tiles){
      const g=mesh.geometry,b=g.boundingSphere
      const range=small?(low?270:540):(low?1950:3750)
      const d=b.center.distanceToSquared(eye)
      mesh.visible=d<(b.radius+range)**2
      if(!mesh.visible)continue
      // Both levels use the same footprint and silhouette vertices.
      g.index=low||d>(b.radius+(small?188:835))**2?base.coarse:base.medium
      g.instanceCount=low||(!small&&d>(b.radius+range*.63)**2)?major:count
    }
    this.stacks.update(eye,low,this.tiles)
    this.shingle.update(eye,low,this.tiles)
  }
}

// The slope approximates horizontal run-up from a measured height. A
// shallow beach develops wide dry and wet zones; exposed cliffs do not.
export const coastalSand=surfGLSL+`
float tidalZone(vec3 p,vec3 n,vec4 region,vec4 a,vec4 b,vec4 c,vec4 grain,
                vec3 stone,inout vec3 base,inout float bump){
  float slope=length(n.xz)/max(.23,n.y);
  float shore=p.y+3.1*(a.r-.5)+.84*(c.g-.42);
  float reach=p.y/max(.20,.13+.85*slope);
  float width=9.+10.*region.r+4.5*(b.r-.42);
  float cover=1.-smoothstep(.54*width,width+5.,shore);
  float sand=1.-smoothstep(.39,.93,slope+.27*(a.g-.49)+.11*(b.r-.5));
  float wrack=reach+.76*(b.g-.45)+.39*(c.r-.49)+.11*(grain.a-.5);
  float arrivalPhase=arrival(p.xz,uTime);
  float height=washHeight(p.xz,arrivalPhase);
  float wet=1.-smoothstep(1.66+height,6.06+height,wrack);
  float runup=1.-smoothstep(.12,1.09,abs(wrack-4.81));
  float shingle=smoothstep(.37,.73,.62*c.r+.38*grain.r+.19*(a.r-.5));
  // Oblique ripple trains and fine, water-sorted grains.
  float phase=dot(p.xz,vec2(1.92,.61))+7.68*b.r+3.56*c.r;
  float fine=1.-smoothstep(.17,1.63,fwidth(phase));
  float wave=sin(phase)*fine*(1.-wet*.69);
  vec3 dune=mix(vec3(.64,.505,.344),vec3(.906,.813,.625),smoothstep(.24,.68,.63*region.r+.37*b.r));
  dune*=.966+.11*(grain.b-.49)+.114*(c.g-.41)+.035*wave+.068*(grain.a-.5);
  // Short scalloped runnels crop out where the retreating tide drains
  // into the swash zone. The silt-rich back beach is a warmer colour.
  float scallop=sin(2.41*wrack+.73*phase+4.8*b.g);
  float track=1.-smoothstep(.09,.33,abs(scallop+.58*grain.g));
  float darkMineral=smoothstep(.59,.81,.51*region.r+.32*a.g+.17*c.r);
  dune=mix(dune,vec3(.324,.302,.285)*(.92+.24*c.r),darkMineral*.82);
  dune*=1.-.087*shingle-.38*wet-.12*runup-.13*track*fine*wet;
  dune+=vec3(.078,.054,.023)*smoothstep(6.,12.,shore)*b.r;
  dune=mix(dune,vec3(.259,.215,.143),runup*shingle*.58);
  vec3 bench=mix(stone,vec3(.312,.322,.294),.24);
  bench*=.93+.28*(grain.r-.45)-.43*wet;
  float fleck=smoothstep(.62,.75,grain.b+.16*(c.r-.5));
  bench+=vec3(.133,.134,.086)*fleck;
  float slump=smoothstep(.34,.73,.45*b.g+.55*c.r);
  vec3 oxide=vec3(.433,.245,.132)*(.76+.28*c.g+.2*grain.r);
  bench=mix(bench,oxide,.48*slump*(1.-wet));
  base=mix(base,mix(bench,dune,sand),cover);
  bump=mix(bump,.104*c.r+.017*grain.g,cover*sand);
  // The moving lace is shaded directly on the sand. The terrain and wet
  // mask still meet exactly, including when the mesh origin snaps by a cell.
  float margin=p.y-height+.26*(c.r-.5)+.39*(grain.g-.41)+.09*sin(dot(p.xz,vec2(1.17,.89)));
  float roll=(1.-smoothstep(-.04,.13,margin))*smoothstep(-.12,.16,p.y);
  float band=1.-smoothstep(.026,.29,abs(margin+.14));
  float churn=smoothstep(.26,.81,grain.b*.6+.4*b.r);
  float fade=1.-smoothstep(400.,2150.,distance(cameraPosition,p));
  base=mix(base,vec3(.22,.519,.534),roll*.57*fade);
  base=mix(base,vec3(.885,.952,.96),roll*(band*.69+churn*.52)*fade);
  return cover*wet*(.32+.68*sand);
}
`
