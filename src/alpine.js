import * as T from 'three'
import {waterLevelGLSL} from './ground.js'
import {meadowFloor} from './meadow.js'
import {Coast,coastalSand} from './coast.js'

// One structural coordinate for the folded beds. The close-up relief and
// the material on the whole mountain follow the same dip and strike.
const folds=`
float bedHeight(vec3 p){
  return p.y+dot(p.xz,vec2(.217,-.136))
    +57.*sin(dot(p.xz,vec2(.00191,.00128)))
    +24.*sin(dot(p.xz,vec2(-.00238,.00417)));
}
`
const terrainFrame=`
varying vec3 vP,vN;
varying vec2 vLand;
uniform sampler2D uTerrain;
vec4 nodeAt(vec2 xz){
  return texelFetch(uTerrain,clamp(ivec2(floor(xz/32.+512.5)),ivec2(0),ivec2(1024)),0);
}
// Curvature is a smooth lighting mask also sampled on the 4 m overlay.
vec4 filteredNode(vec2 xz){
  return textureLod(uTerrain,(xz/32.+512.5)/1025.,0.);
}
float elevation(vec4 raw){
  vec2 bytes=floor(raw.rg*255.+.5);
  return dot(bytes,vec2(16.,.0625))-256.;
}
vec3 unpackNormal(vec4 raw){
  vec2 oct=raw.ba*2.-1.;
  return normalize(vec3(oct.x,max(.001,1.-abs(oct.x)-abs(oct.y)),oct.y));
}
// Signed curvature at the scale of a cirque, positive in gullies. This
// drives both sky occlusion and the deposition of snow below ridgelines.
float hollow(vec2 xz,float h){
  vec2 d=vec2(96.,0.);
  vec4 mean=.25*(filteredNode(xz+d)+filteredNode(xz-d)+filteredNode(xz+d.yx)+filteredNode(xz-d.yx));
  float hMean=dot(mean.rg,vec2(4080.,15.9375))-256.;
  return clamp((hMean-h)*.021,-1.,1.);
}
`
export const rockVertex=terrainFrame+`
void main(){
  vP=(modelMatrix*vec4(position,1.)).xyz;
  vec4 raw=nodeAt(vP.xz);
  float h=elevation(raw);
  vP.y+=h;
  vN=unpackNormal(raw);
  vLand=vec2(hollow(vP.xz,h),0.);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`

const faceVertex=terrainFrame+folds+waterLevelGLSL+`
uniform sampler2D uNoise;
uniform float uRockRange;
void main(){
  vec2 xz=(modelMatrix*vec4(position,1.)).xz;
  // Use the same diagonal as groundSource, including both halves of
  // each 32 m cell. Bilinear height sampling would leave floating ledges.
  vec2 cell=floor(xz/32.)*32.;
  vec2 f=(xz-cell)/32.;
  float other=step(1.,f.x+f.y);
  vec2 a=cell+32.*other;
  vec2 edge=vec2(32.-64.*other,0.);
  vec4 h0=nodeAt(a),h1=nodeAt(a+edge),h2=nodeAt(a+edge.yx);
  vec2 st=abs(f-other);
  vec3 w=vec3(1.-st.x-st.y,st);
  float h=dot(w,vec3(elevation(h0),elevation(h1),elevation(h2)));
  vP=vec3(xz.x,h,xz.y);
  vN=w.x*unpackNormal(h0)+w.y*unpackNormal(h1)+w.z*unpackNormal(h2);
  float angle=normalize(vN).y;
  float valley=hollow(xz,h);
  float mask=(1.-smoothstep(.65,.96,angle))*smoothstep(82.,245.,h);
  mask*=smoothstep(7.,36.,h-waterLevel(xz));
  vec2 field=abs(xz-vec2(1160.,6200.));
  if((field.x<500.&&field.y<2020.)||
     length((xz-vec2(2530.,-3000.))/vec2(1600.,2420.))<.94)mask=0.;
  mask*=1.-smoothstep(.59,1.,distance(cameraPosition,vP)/uRockRange);
  // Broken beds outcrop as shelves on the downhill wall. Transverse
  // joints remove wedges of rock, leaving a fan of narrower buttresses.
  vec4 face=textureLod(uNoise,xz*vec2(.0061,.0021)+h*.00046,1.5);
  float bed=bedHeight(vP)+12.*(face.r-.5);
  float lip=fract(bed*.03125);
  float shelf=smoothstep(.0,.17,lip)*(1.-smoothstep(.43,1.,lip));
  vec2 flutes=vec2(xz.x-.48*xz.y+.26*h,xz.y+.28*xz.x-.16*h);
  vec4 joint=textureLod(uNoise,flutes*vec2(.0081,.0038)+face.gr*.035,1.);
  float rib=smoothstep(.13,.73,.57*joint.r+.43*face.g);
  float relief=(.28+rib*(1.38+3.4*shelf)+1.42*joint.g)*mask;
  // Sink through the parent triangle outside the blend. The base terrain,
  // including the shore, roads, and all collision tests, stays unchanged.
  vP.y+=relief-.18;
  vLand=vec2(valley,mask);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`

export const rock=folds+waterLevelGLSL+meadowFloor+coastalSand+`
varying vec3 vP,vN;
varying vec2 vLand;

// A band-limited seam between beds. Suppress subpixel seams rather than
// letting a dense stack of horizontal lines shimmer in a fast pass.
float seam(float phase,float width){
  float footprint=fwidth(phase);
  float aa=min(.32,.64*footprint+.006);
  float d=abs(fract(phase+.5)-.5);
  return (1.-smoothstep(width-aa,width+aa,d))*(1.-smoothstep(.20,.57,footprint));
}
void main(){
  if(vP.y<-.02)discard;
  vec3 p=vP,N=normalize(vN);
  // Leave depth to the flat runways. At long distances the asphalt and
  // the ground can otherwise fall into the same depth-buffer bin.
  vec2 field=abs(p.xz-vec2(1160.,6200.));
  if((field.x<58.97&&field.y<1629.98)||
     (abs(p.x-1321.)<96.98&&abs(p.z-6140.)<929.98)
     ||(p.x>1218.96&&p.x<1224.04&&min(abs(p.z-5300.),min(abs(p.z-6140.),abs(p.z-7000.)))<33.47))discard;
  float dist=distance(cameraPosition,p);
  float valley=vLand.x;
  float nearRock=1.-smoothstep(1180.,4100.,dist);
  float closeUp=1.-smoothstep(340.,1370.,dist);
  vec2 uv=p.xz+vec2(.43,.83)*p.y;
  vec4 region=texture2D(uNoise,p.xz*.000186+vec2(.34,.09));
  vec4 a=texture2D(uNoise,uv*.00073);
  vec4 b=texture2D(uNoise,uv*.0038);
  vec4 c=texture2D(uNoise,uv*.018);
  vec4 grain=texture2D(uNoise,uv*.064);
  float n=a.r*.5+b.r*.27+c.g*.23;

  // Cliffs get their own projections. A profile through the beds and
  // a second across the joints stay continuous around changes in aspect.
  vec3 w=N*N;w*=w;w/=dot(w,vec3(1.));
  vec2 scale=vec2(.0043,.0021);
  vec4 face=w.x*texture2D(uNoise,p.zy*scale)+w.y*b+w.z*texture2D(uNoise,p.xy*scale);
  float strike=dot(p.xz,vec2(.81,.59));
  float bed=bedHeight(p)+38.*(a.r-.5)+13.*(face.r-.5)+5.*(c.r-.5);
  vec2 profile=vec2(strike,bed);
  vec4 layers=texture2D(uNoise,profile*vec2(.00116,.0067));
  vec2 pillar=vec2(p.x-.48*p.z+.26*p.y,p.z+.28*p.x-.16*p.y);
  vec4 flute=texture2D(uNoise,pillar*vec2(.0038,.0011)+.024*face.rg);
  float cut=smoothstep(.52,.81,.66*flute.g+.34*face.g);
  // Interrupt the bedding where scree fans and granite cut across it.
  float deposit=smoothstep(.25,.75,region.g*.79+a.r*.37);
  float phase=.03125*bed+.41*(layers.r-.5)+.3*(flute.b-.5);
  float fault=seam(phase,.042);
  float vein=seam(phase*2.26+.29*layers.g,.052)*smoothstep(.29,.64,layers.r);
  float shale=seam(phase*5.1+.44*face.g,.095)*nearRock;
  float cavity=1.-smoothstep(.16,.43,.53*face.r+.47*flute.r);
  float spall=face.g-.45+.36*(flute.r-.5);
  float rugged=sat(1.26-N.y*1.18+.36*spall-.14*valley);
  float slope=sat(N.y+.31*spall+.31*(b.r-.50)-.17*cut-.085*fault);
  vec3 dx=dFdx(p),dy=dFdy(p);
  vec3 facet=normalize(cross(dx,dy));
  if(dot(facet,N)<0.)facet=-facet;
  float exposed=1.-smoothstep(.48,.91,slope);
  vec3 normal0=normalize(mix(N,facet,(.16+.23*exposed+.28*vLand.y)*nearRock));

  // Calcite ribbons on rusty gneiss alternate with cooler, massive
  // granite, and the most recessive beds weather a darker blue-grey.
  float ferric=smoothstep(.29,.69,.72*region.r+.28*a.g+.12*(layers.g-.4));
  vec3 granite=mix(vec3(.249,.273,.298),vec3(.545,.539,.494),smoothstep(.18,.78,layers.r));
  vec3 gneiss=mix(vec3(.276,.206,.173),vec3(.638,.516,.369),smoothstep(.16,.84,layers.g));
  vec3 stone=mix(granite,gneiss,ferric*.84);
  vec3 intrusion=mix(vec3(.149,.161,.18),vec3(.568,.55,.514),smoothstep(.24,.78,flute.r*.32+face.r*.46+a.b*.22));
  stone=mix(intrusion,stone,.18+.62*deposit);
  stone+=vec3(.78,.88,.99)*(.28*(a.r-.5)+.16*spall+.10*(b.b-.5));
  stone*=1.04+.26*(flute.r-.5)+.32*(face.g-.46)-.28*cut-.25*cavity;
  stone*=1.-(.18*fault+.14*shale)*(.24+.76*deposit);
  stone+=vec3(.137,.13,.10)*vein*deposit;
  // Broad ochre beds are cut by the fault network; the denser grey
  // intrusions break along mostly vertical joints instead.
  float diabase=smoothstep(.37,.72,.69*region.g+.31*region.b-.21*deposit);
  float ledge=seam(phase*.47+.18*flute.r,.091);
  float joint=seam(.023*pillar.x+.73*flute.r+.38*face.g,.069);
  vec3 basalt=mix(vec3(.161,.197,.217),vec3(.405,.398,.362),face.r);
  basalt*=.99+.35*(flute.g-.41)-.33*joint-.19*cut;
  stone=mix(stone,basalt,diabase*(.43+.44*exposed));
  stone+=vec3(.123,.062,.029)*ledge*deposit*(1.-diabase);
  // Cushion plants and scree give way to grassy slopes, cool forest in
  // ravines, and warmer dry meadows on the exposed shoulders of valleys.
  float lee=dot(N.xz,vec2(.46,.88));
  float moisture=sat(.54*region.g+.46*a.r+.25*valley+.24*lee);
  float treeline=p.y-250.*(region.r-.5)-153.*(a.r-.48)+125.*lee;
  float alpine=smoothstep(675.,1085.,treeline);
  float meadow=smoothstep(.535,.845,slope+.21*(n-.47)+.086*valley)*(1.-alpine);
  float stand=smoothstep(.31,.69,.55*moisture+.45*b.r+.22*(c.g-.46))
    *smoothstep(25.,104.,p.y)*(1.-smoothstep(573.,888.,treeline));
  vec3 grass=mix(vec3(.498,.404,.226),vec3(.209,.349,.149),smoothstep(.14,.63,moisture));
  grass+=vec3(.21,.172,.077)*(n-.47)+vec3(.094,.091,.068)*(c.b-.50);
  grass=mix(grass,vec3(.458,.395,.285),alpine*.79);
  vec3 grove=mix(vec3(.044,.118,.105),vec3(.143,.234,.116),smoothstep(.31,.70,n));
  grass=mix(grass,grove,.92*stand);
  vec3 base=mix(stone,grass,meadow);
  base=mix(base,vec3(.69,.63,.49),1.-smoothstep(2.,14.,p.y+n*5.));
  base=meadowColour(base,p,meadow,stand,dist);

  // Snow is deposited in concave, sheltered chutes and on top of ledges.
  // At high elevations the steepest ribs still shed their snow. Ice shows
  // through on compressed blue aprons and in broken crevasses.
  float drift=182.*valley+109.*lee+303.*(a.r-.5)+309.*(flute.r-.5);
  float iceHeight=p.y+drift+545.*(slope-.76)+112.*(c.g-.49);
  float snow=smoothstep(1100.,1260.,iceHeight);
  float cling=.65-.19*smoothstep(1270.,2050.,p.y);
  snow*=smoothstep(cling-.121,cling+.096,slope+.075*valley-.109*cavity);
  float glacier=smoothstep(1410.,1890.,p.y)*smoothstep(.08,.83,valley+.23*lee);
  float crevasse=seam(.042*strike-.013*bed+.58*flute.r+.27*layers.r,.069)*glacier;
  float shear=seam(.014*pillar.x+.006*bed+.48*a.r+.42*face.r,.083);
  float driftLip=seam(.027*bed-.013*strike+.84*b.r+.24*flute.g,.18);
  float moraineIce=shear*glacier*smoothstep(.23,.65,flute.g);
  snow*=1.-.31*moraineIce-.193*cut*exposed;
  vec3 firn=mix(vec3(.896,.932,.97),vec3(.42,.719,.805),glacier*(.46+.54*crevasse));
  firn*=.97+.09*(b.r-.47)+.069*(layers.g-.49)-.094*cut-.23*crevasse-.14*moraineIce;
  firn+=vec3(.052,.046,.026)*driftLip*(1.-glacier);
  base=mix(base,firn,snow);

  float lake=waterLevel(p.xz);
  if(lake>0.){
    float shore=p.y-lake+1.94*(c.r-.5)+.93*(grain.g-.44);
    float moraine=1.-smoothstep(3.8,9.,shore+3.*exposed);
    float wet=1.-smoothstep(.25,2.36,shore);
    vec3 gravel=mix(vec3(.568,.535,.451),vec3(.64,.671,.677),step(1000.,lake));
    gravel*=.98+.24*(b.g-.44)+.31*(grain.r-.5)+.14*(grain.a-.5)-.29*wet;
    base=mix(base,gravel,moraine);
    snow*=1.-moraine;
    meadow*=1.-moraine;
  }

  // Derive a bump gradient on the actual surface, so grooves facing the
  // sun turn bright on only one side even on a near-vertical wall.
  // Differentiate only the underlying relief, never a filtered line mask
  // (higher-order screen derivatives are undefined in GLSL ES).
  float ridge=(.12+.66*deposit)*layers.r+.97*face.r+1.07*flute.r-.35*cut+.22*(b.a-.5);
  float bump=mix(.42*b.r,ridge,rugged);
  if(dist<4100.){
    vec4 chip=texture2D(uNoise,profile*vec2(.0074,.034)+.031*face.gr);
    vec4 grit=texture2D(uNoise,vec2(strike,p.y+.51*p.z-.31*p.x)*vec2(.081,.127)+chip.gr*.026);
    float flake=smoothstep(.53,.79,.62*chip.g+.38*grit.g);
    bump+=nearRock*(.156*chip.r+.039*grit.r-.083*flake);
    float textureMix=.38*(chip.r-.48)-.21*flake+.21*(grain.b-.5);
    textureMix+=closeUp*(.26*(grit.g-.45)+.13*(grit.a-.5)+.14*(grain.g-.46));
    base*=1.+textureMix*(1.-.82*snow)*nearRock;
    float grassTips=smoothstep(.42,.76,.19*b.a+.51*grain.r+.30*grit.g);
    base+=vec3(.064,.054,.015)*grassTips*meadow*closeUp*(1.-.67*stand);
  }
  float wetBeach=0.;
  if(p.y<33.){
    float coastal=smoothstep(0.,73.,max(field.x-495.,field.y-2010.));
    coastal*=smoothstep(.84,.99,length((p.xz-vec2(2530.,-3000.))/vec2(1600.,2420.)));
    vec3 inland=base;
    float dryBump=bump;
    wetBeach=tidalZone(p,N,region,a,b,c,grain,stone,base,bump)*coastal;
    base=mix(inland,base,coastal);
    bump=mix(dryBump,bump,coastal);
  }
  vec3 rx=cross(dy,normal0),ry=cross(normal0,dx);
  float det=dot(dx,rx);
  vec3 gradient=sign(det)*(rx*dFdx(bump)+ry*dFdy(bump))/max(.000001,abs(det));
  gradient*=1.-.79*snow;
  vec3 hn=normalize(normal0-gradient*min(1.65,.56/max(.0001,length(gradient))));
  float sunlight=max(0.,dot(hn,uSun));
  float cold=smoothstep(.82,1.,uWarm.b);
  float s=shade(p)*(1.-.68*cold);
  float sky=sat(.26+.70*N.y-.27*valley-.12*cavity);
  vec3 amb=mix(vec3(.31,.403,.553),vec3(.549,.655,.785),sky);
  amb*=.71+.30*uWarm.b;
  amb*=.82+.18*smoothstep(-.42,.77,dot(hn,uSun));
  amb*=1.-.18*max(0.,valley)-.18*s*(1.-cold);
  vec3 diffuse=amb+sunlight*uWarm*vec3(.976,.921,.864)*(1.-s);
  vec3 col=base*diffuse;
  vec3 eye=normalize(cameraPosition-p);
  float shine=max(0.,dot(reflect(-uSun,hn),eye));
  if(wetBeach>0.){
    float fresnel=pow5(1.-sat(dot(hn,eye)));
    col=mix(col,horizon(reflect(-eye,hn)),wetBeach*(.062+.355*fresnel));
    col+=wetBeach*uRadiance*pow(shine,54.)*.36*(1.-s);
  }
  float glint=pow(shine,24.)*(.045+.135*glacier);
  col+=uRadiance*snow*sunlight*(1.-s)*(glint+.028*pow5(1.-sat(dot(hn,eye))));
  // Keep facets visible on sunlit snow even at noon.
  vec3 bright=max(vec3(0.),col-.684);
  col-=snow*bright*(1.-1./(1.+2.46*bright));
  if(field.x<450.&&field.y<1920.&&p.y>15.){
    float cover=(1.-smoothstep(250.,450.,field.x))*(1.-smoothstep(1660.,1920.,field.y));
    float edge=abs(field.x-62.);
    float cut=.5+.5*sin(p.x*.63+p.z*.061+a.g*.96);
    vec3 strip=mix(vec3(.26,.32,.137),vec3(.43,.468,.215),n+.14*cut);
    strip*=.81+.18*grain.r+.11*b.a+.045*cut;
    strip=mix(strip,vec3(.36,.338,.273),1.-smoothstep(.74,3.8,edge+grain.g*.52));
    vec2 road=abs(p.xz-vec2(1170.,6200.))-vec2(207.,1704.);
    float r=length(max(road,0.))+min(max(road.x,road.y),0.)-23.;
    float curb=1.-smoothstep(3.9,4.7,abs(r));
    strip=mix(strip,vec3(.196,.213,.208)*(.86+.27*grain.r),curb);
    strip+=.16*(1.-smoothstep(.15,.42,abs(r)))*step(.46,fract((p.z+p.x)*.11));
    col=mix(col,strip*diffuse,cover*.9);
  }
  col*=(1.-planeShadow(p))*(1.-cityShade(p)*.42)*(1.-airportShade(p)*.46);
  col*=1.-.14*smoothstep(.54,.79,noise(p.xz*.000115+uTime*.00049))*uClouds;
  gl_FragColor=vec4(air(col,p),1.);
}
`

// Each exposed parent triangle gets 64 triangles (16 in low mode). All
// tiles share one vertex buffer, including the every-other-vertex LOD.
// The same step on either side of a tile edge keeps the relief watertight.
const pitch=256,segments=pitch/4,stride=segments+1
function surfaces(){
  const position=new T.BufferAttribute(new Float32Array(stride*stride*3),3)
  for(let j=0;j<=segments;j++)for(let i=0;i<=segments;i++){
    position.setXYZ(j*stride+i,i*4,0,j*4)
  }
  return [1,2].map(step=>{
    const g=new T.BufferGeometry(),index=[]
    for(let j=0;j<segments;j+=step)for(let i=0;i<segments;i+=step){
      const a=j*stride+i,b=a+step,c=a+step*stride
      index.push(a,c,b,b,c,c+step)
    }
    g.setAttribute('position',position)
    g.setIndex(index)
    return g
  })
}

export class Alpine{
  cells=[]
  limit={value:0}
  constructor(scene,light,ground,random){
    this.ground=ground
    this.coast=new Coast(scene,light,ground,random)
    this.surfaces=surfaces()
    const material=light.material(faceVertex,rock,{uRockRange:this.limit})
    for(let i=0;i<49;i++){
      const mesh=new T.Mesh(this.surfaces[0],material)
      mesh.boundingSphere=new T.Sphere()
      mesh.matrixAutoUpdate=false
      mesh.visible=false
      mesh.name='Alpine relief'
      scene.add(mesh)
      this.cells.push({mesh})
    }
  }
  sample(cell,i,j){
    const x=i*pitch,z=j*pitch
    cell.i=i;cell.j=j
    const obj=cell.mesh
    obj.position.set(x,0,z)
    obj.updateMatrix()
    let min=Infinity,max=-Infinity
    for(let v=0;v<=pitch;v+=32)for(let u=0;u<=pitch;u+=32){
      const h=this.ground(x+u,z+v)
      min=Math.min(min,h);max=Math.max(max,h)
    }
    cell.min=min-1
    cell.max=max+8
    cell.exposed=max>82&&max-min>7&&x>=-16384&&x<16384&&z>=-16384&&z<16384
    obj.boundingSphere.center.set(pitch/2,(min+max)*.5,pitch/2)
    obj.boundingSphere.radius=Math.hypot(pitch*.708,(max-min)*.5+8)
  }
  update(eye,low){
    this.coast.update(eye,low)
    const range=low?2:3,limit=this.limit.value=low?394:690
    const nearX=Math.floor(eye.x/pitch),nearZ=Math.floor(eye.z/pitch)
    if(this.x!==nearX||this.z!==nearZ||this.range!==range){
      this.x=nearX;this.z=nearZ;this.range=range
      for(const cell of this.cells)cell.active=cell.mesh.visible=false
      for(let i=nearX-range;i<=nearX+range;i++)for(let j=nearZ-range;j<=nearZ+range;j++){
        const cell=this.cells[(i%7+7)%7*7+(j%7+7)%7]
        if(cell.i!==i||cell.j!==j)this.sample(cell,i,j)
        cell.mesh.geometry=this.surfaces[low?1:0]
        cell.active=cell.exposed
      }
    }
    for(const cell of this.cells)if(cell.active){
      const dx=Math.max(0,Math.abs(eye.x-(cell.i+.5)*pitch)-pitch/2)
      const dz=Math.max(0,Math.abs(eye.z-(cell.j+.5)*pitch)-pitch/2)
      const dy=Math.max(0,eye.y-cell.max,cell.min-eye.y)
      cell.mesh.visible=dx*dx+dy*dy+dz*dz<limit*limit
    }
  }
}
