from pathlib import Path
def edit(file,pairs):
 p=Path('src/'+file);s=p.read_text()
 for a,b in pairs:
  assert a in s,a
  s=s.replace(a,b,1)
 p.write_text(s)
edit('volume.js',[
("import * as T", "import {CloudTrail,occupiedBox,curlField} from './cloudMotion.js'\nimport * as T"),
("attribute vec4 cloud;", "uniform vec3 uBoxLo[6],uBoxHi[6];\nattribute vec4 cloud;"),
("vec3 p=position*scale;", """int id=int(floor(cloud.w*.5));
  vec3 uv=mix(uBoxLo[id],uBoxHi[id],position+.5);
  vec3 p=(uv-.5)*vec3(flip,1.,1.)*scale;"""),
("vUVW=position*vec3(flip,1.,1.)+.5;","vUVW=uv;"),
("const fragment=cloudLighting+","const fragment=cloudLighting+curlField+"),
("uniform float uSamples;","uniform float uSamples,uCloudJitter;\nuniform vec3 uBoxLo[6],uBoxHi[6];"),
("bool inside=all(lessThanEqual(abs(vOrigin-.5),vec3(.5)));","""int id=int(vData.y+3.*vData.x+.5);
  vec3 lo=uBoxLo[id],hi=uBoxHi[id];
  bool inside=all(greaterThanEqual(vOrigin,lo))&&all(lessThanEqual(vOrigin,hi));"""),
("mix(origin,1.-origin,", "mix(origin-lo,hi-origin,"),
("float stepLen=min(end.x,min(end.y,end.z))/uSamples;","""float nearMix=1.-smoothstep(1900.,7700.,vData.z);
  float count=floor(mix(uSamples*.50,uSamples,nearMix)+.5);
  float stepLen=min(end.x,min(end.y,end.z))/count;"""),
("float first=(.24+.52*rnd)*stepLen;","""float first=(.13+.74*fract(rnd+uCloudJitter))*stepLen;
  float depthMoment=0.;"""),
("if(float(i)>=uSamples","if(float(i)>=count"),
("vec4 cell=textureLod(uField,atlasUV(p),0.);","""// A rising, sheared displacement shared with the CPU contact field.
    float wave=6.283185*vData.w+uTime*.154;
    float lift=sin(7.*p.x+4.*p.z+wave);
    vec3 q=p+nearMix*vec3(.012*(p.y-.5)*sin(wave),-.015*lift,.009*cos(6.*p.y-wave));
    vec4 cell=textureLod(uField,atlasUV(q),0.);"""),
("""      if(uFlow.w>.025){
        vec3 local=cameraPosition-uPlane+range*dir;
        float aft=clamp(dot(local,uFlow.xyz),0.,145.);
        float r=length(local-aft*uFlow.xyz);
        cell.x*=1.-.85*uFlow.w*(1.-smoothstep(3.,11.+aft*.028,r));
      }""","""      if(uSegments>0&&range<440.)cell.x*=rolledMist(cameraPosition+range*dir);"""),
("if(uLow<.5){","""if(uLow>.5&&nearMix>.48){
        float billow=textureLod(uNoise,q.xy*1.85+q.z*.74+phase+vec2(.003,-.005)*uTime,1.8).r;
        rho*=.57+.79*billow;
        direct=sat(direct+.17*(billow-.54));
      }
      if(uLow<.5){"""),
("p.xy*vec2(1.8,1.18)+p.z","q.xy*vec2(1.8,1.18)+q.z"),
("vec2(.00087,-.0011)","vec2(.0022,-.0045)"),
("p.zy*3.7","q.zy*3.7"),
("atlasUV(p+vSun*.046)","atlasUV(q+vSun*.046)"),
("direct=mix(direct,penumbra,.28)+.103*slope-.062*cell.r;","""direct=mix(direct,penumbra,.32)+.16*slope-.09*cell.r;
        if(nearMix>.45){
          vec4 outer=textureLod(uField,atlasUV(q+vSun*.108),0.);
          float bounce=sqrt(max(.0,dot(outer.gba,beam)))*(.46+.54*cell.g);
          direct=mix(direct,direct*exp(-.95*probe.r-.44*outer.r)+.20*bounce,.67*nearMix);
        }"""),
("trans-=weight;","depthMoment+=weight*range;\n      trans-=weight;"),
("  light/=alpha;","""  #ifdef CLOUD_BUFFER
  gl_FragDepth=clamp(depthMoment/(alpha*32768.),0.,.99999);
  #endif
  light/=alpha;"""),
("this.density=atlas.field","""this.density=atlas.field
    this.light=light
    this.trail=new CloudTrail()
    const boxes=Array.from({length:6},(_,i)=>occupiedBox(atlas.field,offset(i),width,height,depth,stride))
    const bounds={uBoxLo:{value:boxes.map(b=>new T.Vector3(...b.lo))},uBoxHi:{value:boxes.map(b=>new T.Vector3(...b.hi))}}"""),
("uSamples:this.samples","uSamples:this.samples,uCloudJitter:{value:0},...bounds,...this.trail.uniforms"),
("    const x=127*", "    let x=127*"),("    const y=63*","    let y=63*"),("    const z=63*","    let z=63*"),
("    if(x<0||x>=127", """    const seed=c.w*.0137+c.h*1.38*.0271+c.z*.0198
    const phase=(seed-Math.floor(seed))*2*Math.PI+this.light.u.uTime.value*.154
    const k=1-T.MathUtils.smoothstep(Math.sqrt(c.d),1900,7700)
    const lift=Math.sin(7*x/127+4*z/63+phase)
    x+=127*k*.012*(y/63-.5)*Math.sin(phase)
    z+=63*k*.009*Math.cos(6*y/63-phase)
    y-=63*k*.015*lift
    if(x<0||x>=127"""),
("low?14:36","low?18:36")])
edit('skyclouds.js',[
('vec3 col=mix(diffuse,direct,exposure);','''// Broad sky fill in the core, warm second-order light on the rim.
  float spill=sqrt(max(sunlit,0.))*(1.-exposure)*(.24+.76*skylight);
  vec3 col=mix(diffuse*(.87+.13*indirect),direct,exposure);
  col+=.21*spill*mix(upper,uRadiance,.54)*uStrength;'''),
('float edge=1.-opacity;','''float edge=1.-opacity;
  float rim=pow5(forward)*smoothstep(.06,.61,skylight+sunlit)*edge;
  col+=rim*uRadiance*.59*uStrength;''')])
edit('main.js',[
("import {FramePacing", "import {CloudPass} from './cloudPass.js'\nimport {FramePacing"),
("const shadow=new AircraftShadow", "const cloudPass=new CloudPass(scene,world.volume)\nconst shadow=new AircraftShadow"),
("chase.reset(f.q);airFX.reset();","chase.reset(f.q);airFX.reset();cloudPass.reset();"),
("  world.reflect(renderer,scene,camera)","""  cloudPass.quad.visible=false
  world.volume.trail.read(airFX.wake)
  world.reflect(renderer,scene,camera)
  cloudPass.draw(renderer,camera,world.volume,skyTime,weather,light.index)"""),
("if(entry==='surf')","if(entry==='cloud')select(6)\nelse if(entry==='surf')")])
edit('cloudPass.js',[("const shader=obj.material.clone()","const shader=new T.ShaderMaterial({vertexShader:obj.material.vertexShader,fragmentShader:obj.material.fragmentShader,side:T.DoubleSide,transparent:true})")])
edit('wake.js',[
("if(!low)this.strand(side,1,1)","if(!low||b.cloud>.01||b.t-this.lastWet<1.3)this.strand(side,1,low?3:1)"),
("this.prev.t=-1;", "this.lastWet=-Infinity;this.prev.t=-1;"),
("b.cloud=wet;b.shed=shed","b.cloud=wet;b.shed=shed\n    if(wet>.01)this.lastWet=b.t"),
("const swirl=(root?.68:.37)*d+age*3.1","const swirl=(root?.68:.37-.19*wet)*d+age*(3.1+wet*6.4)"),
("spiral?.73+wet*.89","spiral?.73+wet*(1.18+age*1.32)"),
("spiral?s.tip*.32","spiral?s.tip*(.32+.22*wet)"),
("spiral?.15+.012*d+.23*wet","spiral?.15+.012*d+.34*wet")])
for name in ['package.json','package-lock.json']:
 p=Path(name);p.write_text(p.read_text().replace('"version": "0.7.5"','"version": "0.7.6"',2))
