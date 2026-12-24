from pathlib import Path
p=Path('src/lighting.js')
s=p.read_text().replace('this.u={uCityDepth:', 'this.u={uTrace:{value:0},uTerrain:{value:null},uCityDepth:')
i=s.index('uniform sampler2D uCityDepth;')
s=s[:i]+'''uniform sampler2D uTerrain;
uniform float uTrace;
float altitude(vec2 xz){
  return dot(textureLod(uTerrain,(xz/32.+512.5)/1025.,0.).rg,vec2(4080.,15.9375))-256.;
}
// One bounded reflection ray against the packed world height field. Linear
// interpolation of the two unorm bytes is linear in decoded elevation too.
vec3 bounce(vec3 start,vec3 ray,vec3 sky){
  if(uTrace<.5||ray.y>.68)return sky;
  float t=20.,lo=0.;
  vec3 p;
  bool hit=false;
  for(int i=0;i<26;i++){
    p=start+ray*t;
    if(p.y>4000.||max(abs(p.x),abs(p.z))>16360.||t>12500.)break;
    float gap=p.y-max(0.,altitude(p.xz));
    if(gap<0.){hit=true;break;}
    lo=t;t+=max(24.+t*.181,min(695.,gap*.48));
  }
  if(!hit)return sky;
  for(int i=0;i<4;i++){
    float mid=(lo+t)*.5;
    p=start+ray*mid;
    if(p.y<max(0.,altitude(p.xz)))t=mid;else lo=mid;
  }
  p=start+ray*t;
  vec3 ground=mix(vec3(.058,.15,.118),vec3(.335,.318,.28),smoothstep(240.,1120.,p.y));
  ground=mix(ground,vec3(.845,.91,.98),smoothstep(1040.,1650.,p.y+noise(p.xz*.0008)*340.));
  ground*=.93-.43*shade(p);
  if(p.y<0.)ground=vec3(.044,.215,.279);
  return mix(ground,sky,.085+.915*smoothstep(550.,12300.,t));
}
'''+s[i:]
p.write_text(s)
p=Path('src/world.js')
s=p.read_text().replace("import vapour", "import {CloudVolume} from './volume.js'\nimport vapour")
s=s.replace('varying vec3 vP,vN;\nvoid main(){\n  vP=position;vN=normal;', '''varying vec3 vP,vN;
uniform sampler2D uTerrain;
void main(){
  vP=(modelMatrix*vec4(position,1.)).xyz;
  vec4 raw=textureLod(uTerrain,(vP.xz/32.+512.5)/1025.,0.);
  vP.y+=dot(raw.rg,vec2(4080.,15.9375))-256.;
  vec2 oct=raw.ba*2.-1.;
  vN=normalize(vec3(oct.x,max(.001,1.-abs(oct.x)-abs(oct.y)),oct.y));''')
s=s.replace('  vec2 faceUV=vec2(p.x-p.z*.69,p.y+p.z*.28);\n  vec4 face=texture2D(uNoise,faceUV*.005);','''  // Triplanar mapping avoids texture stretching on steep cliff faces.
  vec3 weights=pow(abs(N),vec3(4.));weights/=dot(weights,vec3(1.));
  vec2 faceUV=vec2(p.x-p.z*.69,p.y+p.z*.28);
  vec2 scale=vec2(.0043,.0021);
  vec4 face=weights.x*texture2D(uNoise,p.zy*scale)+weights.y*b+weights.z*texture2D(uNoise,p.xy*scale);
  vec2 bedding=vec2(p.x+p.z*.49,p.y+.29*p.x-.183*p.z);
  vec4 strata=texture2D(uNoise,bedding*vec2(.0016,.012)+.042*(face.rg-.5));
  float cracks=smoothstep(.54,.89,face.g*.64+strata.g*.36);
  float cavity=1.-smoothstep(.16,.47,face.r+.19*(b.g-.5));''')
s=s.replace('vec3 hn=normalize(N+vec3(a.r-b.g,b.r-.48,c.g-b.r)*.39);','''vec3 fine=vec3(face.g-strata.r,strata.g-face.r,face.r-c.r);
  vec3 hn=normalize(N+vec3(a.r-b.g,b.r-.48,c.g-b.r)*.27+fine*mix(.57,.23,N.y));''')
s=s.replace('1080.,1260.', '1110.,1245.').replace('snow*=smoothstep(.14,.61,slope);','''snow*=smoothstep(.16,.65,slope+.22*(face.r-.5)-cracks*.29);''')
s=s.replace('  base*=.93+.15*grain.b;', '''  base*=.93+.15*grain.b;
  base*=1.+(1.-meadow)*(.39*(strata.r-.5)-.39*cracks-.28*cavity);
  float stand=smoothstep(.24,.73,a.b*.35+b.r*.65)*smoothstep(24.,100.,p.y)*(1.-smoothstep(595.,876.,p.y))*meadow;
  base=mix(base,vec3(.066,.148,.116)+.13*(c.g-.43),stand*.83);''')
s=s.replace('(.92+.09*ice)','(.885+.112*ice+.087*(strata.g-.5)-.073*cavity)')
s=s.replace('uniform sampler2D uDepth;', '').replace('float land=texture2D(uDepth,(q/32.+512.5)/1025.).r;', 'float land=sat((altitude(q)+140.)/140.);')
s=s.replace('  vec3 col=mix(water,reflection,.21+f*.46)', '''  if(dist<10500.&&ray.y>.001){
    vec3 traced=bounce(p+vec3(0,2.,0),ray,reflection);
    reflection=mix(traced,reflection,smoothstep(6500.,10500.,dist));
  }
  vec3 col=mix(water,reflection,.235+f*.54)''')
i=s.index('function patch(')
j=s.index('export class World',i)
s=s[:i]+'''// Four index buffers share one local grid and one height/normal texture.
// Skirts live below the collision surface and cover cracks between LODs.
function patchGrid(){
  const a=new Float32Array(4485*3)
  for(let j=0;j<=64;j++)for(let i=0;i<=64;i++){
    let k=(j*65+i)*3
    a[k]=(i-32)*32;a[k+2]=(j-32)*32
  }
  for(let e=0;e<4;e++)for(let i=0;i<=64;i++){
    const k=(4225+65*e+i)*3,j=[i,i+4160,i*65,64+i*65][e]*3
    a[k]=a[j];a[k+1]=-370;a[k+2]=a[j+2]
  }
  const position=new T.BufferAttribute(a,3)
  return [1,2,4,8].map(step=>{
    const g=new T.BufferGeometry()
    g.setAttribute('position',position);g.setIndex(indices(step))
    g.boundingSphere=new T.Sphere(new T.Vector3(0,1510,0),2830)
    return g
  })
}
export function packedGround(){
  const map=new Uint8Array(1025**2*4)
  for(let j=0;j<1025;j++)for(let i=0;i<1025;i++){
    const k=(j*1025+i)*4,h=(node(i,j)+256)*16
    const x=node(i-1,j)-node(i+1,j),z=node(i,j-1)-node(i,j+1)
    const f=127.5/(64+Math.abs(x)+Math.abs(z))
    map[k]=h>>8;map[k+1]=h&255
    map[k+2]=Math.round(127.5+x*f);map[k+3]=Math.round(127.5+z*f)
  }
  const t=tex(map,1025);t.generateMipmaps=false;t.minFilter=T.LinearFilter
  return t
}
'''+s[j:]
i=s.index('    const terrain=light')
j=s.index('    sea.renderOrder',i)
s=s[:i]+'''    light.u.uTerrain.value=packedGround()
    const terrain=light.material(rockVertex,rock)
    this.grid=patchGrid()
    for(let z=0;z<1024;z+=64)for(let x=0;x<1024;x+=64){
      let peak=-Infinity
      for(let j=z;j<=z+64;j++)for(let i=x;i<=x+64;i++)peak=Math.max(peak,node(i,j))
      if(peak<0)continue
      const p=new T.Mesh(this.grid[3],terrain)
      p.position.set((x-480)*32,0,(z-480)*32)
      p.boundingSphere=new T.Sphere(new T.Vector3(0,peak*.5,0),Math.hypot(1450,peak*.5+390))
      p.updateMatrix();p.matrixAutoUpdate=false
      this.patches.push(p);scene.add(p)
    }
    const sea=new T.Mesh(new T.PlaneGeometry(60000,60000).rotateX(-Math.PI/2),light.material(pass,ocean))
'''+s[j:]
s=s.replace('      const b=p.geometry.boundingSphere\n      const d=Math.hypot(b.center.x-eye.x,b.center.z-eye.z)','      const d=Math.hypot(p.position.x-eye.x,p.position.z-eye.z)').replace('p.geometry.setIndex(indices(d<3000?1:d<(this.low?4250:6800)?2:d<10200?4:8))','p.geometry=this.grid[d<3200?0:d<(this.low?4600:7200)?1:d<11200?2:3]')
p.write_text(s)
