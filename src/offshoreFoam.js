import * as T from 'three'
import {instances,visible} from './offshoreKit.js'
import {bottomGLSL,shoreGuardGLSL} from './tide.js'
import {swellGLSL} from './swells.js'

const vertex=`
uniform float uTime;
uniform sampler2D uTerrain;
varying vec3 vP;
varying vec2 vMark;
${bottomGLSL}
${shoreGuardGLSL}
${swellGLSL}
void main(){
  #ifdef SURF_RING
    vP=(instanceMatrix*vec4(position,1.)).xyz;
  #else
    vP=position;
  #endif
  vMark=uv;
  float depth=-seaBed(vP.xz);
  float amp=swellWeight(vP.xz)*smoothstep(1.45,12.,depth);
  if(amp>0.)amp*=shoreGuard(vP.xz,0.,depth,4.);
  vP.y=amp*seaHeight(vP.xz,uTime)+.115;
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const fragment=`
varying vec3 vP;
varying vec2 vMark;
void main(){
  vec2 uv=vP.xz;
  vec3 a=texture2D(uNoise,uv*.014-uTime*vec2(.015,.007)).rgb;
  vec3 b=texture2D(uNoise,uv*.047+a.gr*.076+uTime*vec2(.01,-.02)).rgb;
  float grain=smoothstep(.26,.86,a.g*.41+b.r*.59);
  float foam=0.,dark=0.;
  #ifdef SURF_RING
    float radial=length(vMark-.5);
    float broken=radial+.042*(a.g-.48)+.023*cos(radial*26.-uTime*2.);
    foam=(1.-smoothstep(.003,.114,abs(broken-.217)))*(.46+.54*grain);
    dark=(1.-smoothstep(.16,.46,radial))*.55;
  #else
    // Coordinates measured in ship lengths from the bow. Separate bow
    // shoulders, diverging crests and the pale churn behind the transom.
    float dx=abs(vMark.x),s=vMark.y;
    float dist=s+.035*(a.g-.5);
    float fade=1.-smoothstep(1.37,3.06,s);
    float x=dx+.047*(a.r-.51)+.021*(b.b-.53);
    float bow=max(0.,dist);
    float side=.094*(1.-exp(-bow*18.));
    float Kelvin=x-side-.191*bow;
    float arc=1.-smoothstep(.002,.032+.048*bow,abs(Kelvin));
    float crossWave=.5+.5*cos(121.*Kelvin+13.*bow+5.*a.g-uTime*1.26);
    float second=1.-smoothstep(.003,.069,abs(x-side-.288*bow));
    float shoulder=1.-smoothstep(.01,.076,abs(x-side));
    float churn=(1.-smoothstep(.026,.11+.067*dist,x))*smoothstep(.834,1.074,dist);
    float crest=arc*(.36+.64*crossWave)+.43*second;
    foam=fade*(crest+.74*churn+.82*shoulder*(1.-smoothstep(.23,.56,bow)));
    foam*=smoothstep(-.039,.105,dist)*(.289+.973*grain);
    dark=.644*(1.-smoothstep(.073,.151,dx))*smoothstep(-.012,.204,s)*(1.-smoothstep(.86,1.082,s));
  #endif
  float range=1.-smoothstep(1800.,4290.,length(vP-cameraPosition));
  vec3 seafoam=vec3(.767,.922,.961)*(.66+.32*uWarm);
  vec3 color=mix(vec3(.011,.048,.069),seafoam,sat(foam*1.242));
  gl_FragColor=vec4(color,sat(foam+dark*(1.-foam))*.88*range);
}`
function material(light,ring=false){
  return light.material(vertex,fragment,{},{defines:ring?{SURF_RING:1}:{},transparent:true,depthWrite:false,
    polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2})
}

// A single streaming grid for all visible wakes. Sample the vessel's past
// course behind the transom so the trail turns gradually with the ship.
const rows=105,cols=45,vertices=rows*cols
export class Wakes{
  at={}
  constructor(scene,light,count,rings){
    const xyz=new Float32Array(vertices*count*3),uv=[],ix=[]
    for(let i=0;i<count;i++)for(let j=0;j<rows;j++)for(let k=0;k<cols;k++){
      const s=j/(rows-1)*3.17-.093
      uv.push((k/(cols-1)*2-1)*(.176+.342*Math.max(s,0)),s)
      const h=i*vertices+j*cols+k
      if(j&&k)ix.push(h-cols-1,h-1,h-cols,h-cols,h-1,h)
    }
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.BufferAttribute(xyz,3).setUsage(T.DynamicDrawUsage))
    g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
    g.setIndex(ix)
    const mat=material(light)
    const m=this.mesh=new T.Mesh(g,mat)
    m.name='Curved bow waves and propeller wash';m.renderOrder=4
    m.frustumCulled=false;scene.add(m)
    this.rings=instances(scene,new T.PlaneGeometry(1,1,6,6).rotateX(-Math.PI/2),material(light,true),rings,'Breaking water')
    this.rings.renderOrder=4;this.transform=new T.Matrix4()
    this.count=0;this.sites=0
  }
  ring(x,z,d){
    this.rings.setMatrixAt(this.sites++,this.transform.makeScale(d,1,d).setPosition(x,0,z))
  }
  add(ship,t){
    const g=this.mesh.geometry,p=g.attributes.position.array,uv=g.attributes.uv.array
    const len=ship.length
    let i=this.count++*vertices
    for(let j=0;j<rows;j++){
      const s=uv[i*2+1]
      const {x,z,yaw}=ship.pose(t-Math.max(0,s-1)*len/ship.speed,this.at)
      const a=Math.cos(yaw),b=Math.sin(yaw)
      const along=len*(.5-Math.min(1,s))
      for(let k=0;k<cols;k++,i++){
        const lateral=len*uv[i*2]
        p[3*i]=x+a*lateral+b*along
        p[3*i+2]=z-b*lateral+a*along
      }
    }
  }
  commit(){
    const g=this.mesh.geometry
    this.mesh.visible=this.count>0
    g.setDrawRange(0,this.count*(cols-1)*(rows-1)*6)
    if(this.count)g.attributes.position.needsUpdate=true
    visible(this.rings,this.sites)
    this.count=0;this.sites=0
  }
}
