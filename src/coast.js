import * as T from 'three'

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

// One section through each jointed basalt column. A recessed band at
// wave height gives way to a chipped cornice and a split, sloping crown.
function profile(small){
  const shape=small?
    [[-1,.88],[.18,1],[.77,.78],[1,.39]]:
    [[-1,1.23],[0,1.08],[.13,.91],[.20,.975],[.63,.89],[.82,.84],[.94,.74],[1,.47]]
  const sides=small?5:7,p=[]
  for(let i=0;i<shape.length;i++)for(let k=0;k<sides;k++){
    const [h,r]=shape[i],a=2*Math.PI*k/sides+.112*h+.10*Math.sin(4*k)
    const w=r*(1+.084*Math.sin(k*23.2))
    p.push(Math.sin(a)*w,h,Math.cos(a)*w)
  }
  function stitch(rows){
    const indices=[]
    for(let i=1;i<rows.length;i++)for(let k=0;k<sides;k++){
      const n=rows[i-1]*sides+k,m=rows[i-1]*sides+(k+1)%sides
      const d=(rows[i]-rows[i-1])*sides
      indices.push(n,m,n+d,n+d,m,m+d)
    }
    const last=sides*(shape.length-1)
    for(let k=1;k<sides-1;k++)indices.push(last,last+k,last+k+1)
    return new T.Uint16BufferAttribute(indices,1)
  }
  return {position:new T.Float32BufferAttribute(p,3),
          fine:stitch(shape.map((_,i)=>i)),coarse:stitch(small?[0,2,3]:[0,1,4,7])}
}

const vertex=`
attribute vec4 site,stone;
uniform float uLow;
varying vec3 vP,vData;
void main(){
  float seed=stone.w,h=position.y;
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
  float crack=sin(31.*seed+dot(position.xz,vec2(6.7,3.1)));
  vec2 local=position.xz*(1.+.13*crack);
  float top=h;
  if(h>0.){
    top=h*(1.+.072*crack+.16*position.x+.093*position.z);
    #ifndef SHINGLE
      local+=h*vec2(.32*(seed-.5),.23*crack);
      local*=1.-h*.29*fract(seed*7.61);
    #endif
  }
  vP.xz=site.xz+mat2(axis.x,axis.y,-axis.y,axis.x)*(stone.xy*local);
  // The footing goes through the seabed, even below the trough of a wave.
  vP.y=h<0.?site.y-2.6*r-.42:anchor+site.w*top-fade*(2.1*r+site.w*1.5);
  vData=vec3(seed,top,r);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  if(fade>=1.)gl_Position=vec4(2.,2.,2.,1.);
}`
const fragment=`
varying vec3 vP,vData;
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
  #else
    float fissure=smoothstep(.54,.78,.67*bed.g+.33*chip.g);
    float flint=1.-smoothstep(.018,.065,abs(.75*bed.r+.25*chip.r-.68));
    float iron=smoothstep(.44,.79,seed*.75+bed.g*.25);
    vec3 base=mix(vec3(.235,.264,.288),vec3(.41,.319,.242),iron);
    base*=.993+.41*(bed.r-.49)+.31*(chip.g-.42)-.34*fissure+.16*(chip.a-.5);
    base+=vec3(.122,.115,.104)*flint;
    // Salt-bleached caps, oxidised lichens and the dark algal tide line.
    float cap=smoothstep(.57,.89,vData.y)*smoothstep(.36,.82,n.y);
    float growth=smoothstep(.43,.64,.57*bed.r+.43*chip.r)*smoothstep(2.,6.,vP.y);
    base=mix(base,vec3(.422,.435,.206),cap*growth*.79);
    base+=cap*.22*smoothstep(.41,.69,chip.g+.18*seed);
    base=mix(base,vec3(.122,.183,.135),.56*damp*smoothstep(.30,.73,bed.r));
  #endif
  float ao=.66+.34*smoothstep(-.17,.55,vData.y);
  n=normalize(n+vec3(chip.rg-.47,bed.g-.45)*.31);
  float light=max(.0,dot(n,uSun));
  vec3 ambient=vec3(.476,.548,.645)*(.77+.21*uWarm.b+.16*n.y);
  vec3 col=base*(1.-.36*damp)*(ambient+.72*light*uWarm)*ao;
  vec3 eye=normalize(cameraPosition-vP);
  float shine=pow(max(0.,dot(eye,reflect(-uSun,n))),29.);
  col+=damp*(.127*shine*uRadiance+.079*pow5(1.-sat(dot(eye,n)))*uHorizon);
  col*=(1.-.34*shade(vP))*(1.-planeShadow(vP));
  gl_FragColor=vec4(air(col,vP),1.);
}`

// The two meshes use immutable, spatially batched instance buffers. Only
// the small coastal sectors inside the viewing radius become draw calls.
function bank(scene,light,tiles,small){
  const base=profile(small),groups=new Map(),step=small?640:1152
  const mat=light.material(vertex,fragment)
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
    group.sizes.push(r,depth,angle,seed)
  }
  function finish(){
    for(const {sites,sizes} of groups.values()){
      const g=new T.InstancedBufferGeometry()
      g.index=base.fine
      g.setAttribute('position',base.position)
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
  return {add,finish}
}

export class Coast{
  tiles=[]
  constructor(scene,light,ground,random){
    const reefs=bank(scene,light,this.tiles,false),beach=bank(scene,light,this.tiles,true)
    const r=random(2761937)
    walk(ground,(x,z)=>{
      if(navigable(x,z))return
      const dx=ground(x+24,z)-ground(x-24,z),dz=ground(x,z+24)-ground(x,z-24)
      const len=Math.hypot(dx,dz)
      if(len<1)return
      const nx=dx/len,nz=dz/len,slope=len/48
      // Eroding promontories produce offshore fins. Sheltered coves get
      // intermittent strandlines of rounded shingle rather than a rock wall.
      const shelf=.5+.28*Math.sin(.0061*x+.0048*z)+.22*Math.cos(.0092*z-.0032*x)
      const exposure=Math.min(1,.78*slope+.53*shelf)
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
          reefs.add(u,v,y,height,width,width*(.41+.52*r()),angle+(r()-.5)*.81,.58*tint+.42*r())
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
    reefs.finish();beach.finish()
  }
  update(eye,low){
    for(const {mesh,small,count,major,base} of this.tiles){
      const g=mesh.geometry,b=g.boundingSphere
      const range=small?(low?270:540):(low?1950:3750)
      const d=b.center.distanceToSquared(eye)
      mesh.visible=d<(b.radius+range)**2
      if(!mesh.visible)continue
      // Both levels use the same footprint and silhouette vertices.
      g.index=low||d>(b.radius+(small?188:835))**2?base.coarse:base.fine
      g.instanceCount=low||(!small&&d>(b.radius+range*.63)**2)?major:count
    }
  }
}

// The slope approximates horizontal run-up from a measured height. A
// shallow beach develops wide dry and wet zones; exposed cliffs do not.
export const coastalSand=`
float tidalZone(vec3 p,vec3 n,vec4 region,vec4 a,vec4 b,vec4 c,vec4 grain,
                vec3 stone,inout vec3 base,inout float bump){
  float slope=length(n.xz)/max(.23,n.y);
  float shore=p.y+3.1*(a.r-.5)+.84*(c.g-.42);
  float reach=p.y/max(.20,.13+.85*slope);
  float width=9.+10.*region.r+4.5*(b.r-.42);
  float cover=1.-smoothstep(.54*width,width+5.,shore);
  float sand=1.-smoothstep(.39,.93,slope+.27*(a.g-.49)+.11*(b.r-.5));
  float wrack=reach+.76*(b.g-.45)+.39*(c.r-.49)+.11*(grain.a-.5);
  float wet=1.-smoothstep(1.66,6.06,wrack);
  float runup=1.-smoothstep(.12,1.09,abs(wrack-4.81));
  float shingle=smoothstep(.37,.73,.62*c.r+.38*grain.r+.19*(a.r-.5));
  // Oblique ripple trains and fine, water-sorted grains.
  float phase=dot(p.xz,vec2(1.92,.61))+7.68*b.r+3.56*c.r;
  float fine=1.-smoothstep(.17,1.63,fwidth(phase));
  float wave=sin(phase)*fine*(1.-wet*.69);
  vec3 dune=mix(vec3(.64,.505,.344),vec3(.906,.813,.625),smoothstep(.24,.68,.63*region.r+.37*b.r));
  dune*=.966+.11*(grain.b-.49)+.114*(c.g-.41)+.035*wave+.068*(grain.a-.5);
  dune*=1.-.087*shingle-.38*wet-.12*runup;
  dune=mix(dune,vec3(.259,.215,.143),runup*shingle*.58);
  vec3 bench=mix(stone,vec3(.312,.322,.294),.24);
  bench*=.93+.28*(grain.r-.45)-.43*wet;
  float fleck=smoothstep(.62,.75,grain.b+.16*(c.r-.5));
  bench+=vec3(.133,.134,.086)*fleck;
  base=mix(base,mix(bench,dune,sand),cover);
  bump=mix(bump,.104*c.r+.017*grain.g,cover*sand);
  return cover*wet*(.32+.68*sand);
}
`
