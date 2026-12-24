import * as T from 'three'
import {pavement,pavingVertex} from './urbanPaving.js'
import {joinery} from './urbanDetail.js'
import {fittings} from './urbanJoinery.js'

// A finish describes the physical surface, independent of the building's shape.
// Use local UVs and dimensions so that floors, bays and window reveals terminate
// at corners even on a rotated building or a curved curtain wall.
export const F={
  plain:0, curtain:1, ribbon:2, brick:3, deco:4, glass:5, slate:6, paver:7,
  road:8, lawn:9, water:10, solar:11, shingle:12, lamp:13, vent:14,
  landing:15, pitch:16, fan:17, seat:18, parking:19, signalX:20, signalZ:21, banner:22, shop:23
}
const vertex=`
attribute vec2 cladding;
varying vec3 P,N,base;
varying vec2 st,span;
varying vec2 props;
#ifdef SMALL
uniform float uLow;
#endif
void main(){
  mat3 m=mat3(instanceMatrix);
  vec3 size=vec3(length(m[0]),length(m[1]),length(m[2]));
  N=normalize(m*(normal/(size*size)));
  P=(instanceMatrix*vec4(position,1.)).xyz;
  base=instanceColor;
  #ifdef FITTINGS
    base*=uv.x;
  #endif
  float seed=fract(dot(instanceMatrix[3].xyz,vec3(.1319,.0781,.279)));
  props=vec2(cladding.x,seed);
  span=abs(normal.y)>.9?size.xz:vec2(abs(normal.x)>.9?size.z:size.x,size.y);
  if(cladding.y>.5&&abs(normal.y)<.9)span=vec2(1.570796*(size.x+size.z),size.y);
  st=uv;
  #ifdef SMALL
    float d=distance(instanceMatrix[3].xyz,cameraPosition);
    #ifdef CLOSEUP
      float limit=mix(245.,105.,uLow);
    #elif defined(FITTINGS)
      float limit=mix(735.,310.,uLow);
    #else
      float limit=mix(1520.,470.,uLow);
    #endif
    float fade=smoothstep(.82*limit,limit,d);
    #ifdef CLOSEUP
      P-=instanceMatrix[2].xyz*fade*1.215;
    #else
      P=mix(P,instanceMatrix[3].xyz,fade);
    #endif
  #endif
  gl_Position=projectionMatrix*viewMatrix*vec4(P,1.);
  #ifdef CLOSEUP
    if(fade>=1.)gl_Position=vec4(2.,2.,2.,1.);
  #endif
}
`
const fragment=`
varying vec3 P,N,base;
varying vec2 st,span;
varying vec2 props;
float lineAt(float d,float width,float aa){
  return 1.-smoothstep(max(0.,width-aa),width+aa,abs(d));
}
float room(vec2 v){
  vec3 a=fract(vec3(v.xyx)*vec3(.1031,.1030,.0973));
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z);
}
void main(){
  vec3 n=normalize(N),v=normalize(P-cameraPosition);
  float dist=length(P-cameraPosition);
  float detail=1.-smoothstep(440.,1800.,dist);
  float sun=max(0.,dot(n,uSun));
  float occl=cityShade(P+n*1.48);
  float sky=.79+.21*smoothstep(22.,72.,P.y);
  vec3 illum=(vec3(.487,.548,.632)+.186*n.y)*(.74+.26*uWarm.b);
  illum+=uWarm*(sun*.77)*(1.-occl*.86);
  illum*=sky*(1.-occl*.22);
  float dusk=1.-smoothstep(.598,.812,uWarm.g);
  vec3 c=base,glow=vec3(0.);
  float mode=props.x,seed=props.y;
  vec2 q=(st-.5)*span;
  float aa=clamp(.43*length(fwidth(P)),.02,1.8);
  float grain=noise((P.xz+P.y*vec2(.57,.68))*.132)-.5;
  if(mode>.5&&mode<5.5&&abs(n.y)<.6){
    bool tower=mode<1.5,strip=mode>1.5&&mode<2.5,brick=mode>2.5&&mode<3.5;
    bool deco=mode>3.5&&mode<4.5;
    float bay=tower?2.45:(strip?3.15:(brick?4.25:3.78));
    vec2 bays=max(vec2(1.),floor(span/vec2(bay,brick?3.52:3.87)+.5));
    vec2 f=st*bays;
    vec2 r=abs(fract(f)-.5);
    vec2 fw=clamp(fwidth(f)*.5,vec2(.003),vec2(.39));
    vec2 frame=tower?vec2(.033,.095):strip?vec2(.043,.163):brick?vec2(.205,.173):deco?vec2(.134,.115):vec2(.025,.046);
    vec2 panes=1.-smoothstep(.5-frame-fw,.5-frame+fw,r);
    float mask=panes.x*panes.y;
    float mean=(1.-frame.x*2.)*(1.-frame.y*2.);
    float blur=smoothstep(.26,.92,max(fwidth(f.x),fwidth(f.y)));
    mask=mix(mask,mean,blur);
    float tenant=room(floor(f)+floor(seed*321.));
    float level=room(vec2(floor(f.y),seed*82.));
    float shadeBlind=step(.73,tenant)*smoothstep(.13,.20,fract(f.y));
    vec3 ray=reflect(v,n);
    vec3 env=mix(vec3(.052,.098,.135),atmosphere(ray),smoothstep(-.55,.27,ray.y));
    float fres=pow5(1.-clamp(-dot(v,n),0.,1.));
    vec3 tint=tower?base:vec3(.112,.228,.291);
    if(mode>4.5)tint=mix(tint,base,.69);
    vec3 pane=.55*tint+env*(.295+.23*fres);
    pane*=mix(.76+.18*level+.14*tenant+.14*shadeBlind,.96,blur);
    pane*=.68+.32*sky;
    pane+=uRadiance*.67*pow(max(0.,dot(ray,uSun)),72.);
    pane+=vec3(.8,.49,.22)*(dusk+.032)*mix(step(.72,tenant)*step(.31,level),.193,blur);
    if(brick){
      vec2 masonry=st*span*vec2(1.62,3.6);
      masonry.x+=.5*mod(floor(masonry.y),2.);
      c*=.91+.17*room(floor(masonry))*detail;
    }
    if(deco)c*=.78+.27*smoothstep(.33,.45,r.x);
    if(tower)c*=.52+.45*step(.46,r.x);
    if(strip)c*=.88+.12*step(.22,fract(f.y));
    c*=.81+.21*smoothstep(0.,.24,1.-st.y);
    vec3 facade=c*illum;
    facade=mix(facade,pane*(.97-.31*occl),mask);
    float mullion=lineAt(r.x,.014,fw.x)*panes.y*(1.-blur)*detail;
    facade*=1.-mullion*(brick?.48:.18);
    gl_FragColor=vec4(air(facade*(1.-planeShadow(P)),P),1.);
    return;
  }
  if(mode>5.5&&mode<7.5&&n.y>.85){
    vec2 grid=abs(fract(q/(mode<6.5?3.4:1.9))-.5);
    c*=.91+.12*noise(P.xz*.074)-.17*lineAt(min(grid.x,grid.y),.009,.02)*detail;
    if(mode<6.5)c*=.82+.18*smoothstep(.0,2.,min(.5*span.x-abs(q.x),.5*span.y-abs(q.y)));
  }else if(mode>7.5&&mode<8.5&&n.y>.9){
    // World-space paint is continuous across separate approach slabs,
    // bridge decks and intersection polygons. The sign of side*along
    // identifies incoming traffic in the right-hand through lane.
    vec2 pitch=vec2(144.,140.);
    vec2 g=mod(st-vec2(1378.,-4710.)+.5*pitch,pitch)-.5*pitch;
    bool east=abs(g.x)>abs(g.y);
    vec2 e=east?g:vec2(g.y,-g.x);
    float a=abs(e.y),b=abs(e.x),incoming=step(e.x*e.y,0.);
    float straight=smoothstep(7.,8.,b);
    float mask=lineAt(a,6.44,aa);
    float zebra=lineAt(b-10.4,1.95,aa)*lineAt(mod(a+.665,1.33)-.665,.357,aa)*mask;
    float shoulders=lineAt(a-6.44,.143,aa)*straight;
    float lane=lineAt(a-3.52,.109,aa)*lineAt(mod(b,8.)-4.,1.93,aa)*step(14.,b);
    float stop=lineAt(b-13.68,.228,aa)*mask*incoming;
    float yellow=lineAt(a-.182,.083,aa)*smoothstep(13.,14.,b);
    float stem=lineAt(b-25.,2.36,aa)*lineAt(a-1.81,.19,aa);
    float chevron=lineAt(abs(a-1.81)-.417*(b-20.4),.185,aa)*lineAt(b-21.66,1.36,aa);
    float arrow=max(stem,chevron)*incoming;
    float asphaltPatch=noise(P.xz*.019);
    float rubber=lineAt(abs(a-1.85)-.81,.325,aa)*straight;
    float grit=noise(P.xz*.48);
    c*=.776+.28*asphaltPatch+.26*grain+.16*grit-.147*rubber;
    c*=1.-.33*smoothstep(6.25,7.,a)*straight;
    float paint=clamp(zebra+shoulders+stop+lane+arrow,0.,1.);
    float coverage=detail*(.79+.2*grit);
    c=mix(c,vec3(.927,.912,.82),coverage*paint);
    c=mix(c,vec3(.991,.664,.137),coverage*yellow);
    // Warm pools are centred beneath the cantilevers on both verges.
    float halfBlock=east?72.:70.;
    float lampDist=min(abs(b-halfBlock),abs(b-halfBlock+50.));
    vec2 d=vec2(lampDist,(a-5.56)*1.22);
    glow+=vec3(.46,.241,.095)*dusk*exp(-.025*dot(d,d))*detail;
  }else if(mode>8.5&&mode<9.5){
    c*=.79+.3*noise(P.xz*.022)+.23*grain;
  }else if(mode>9.5&&mode<10.5){
    float w=noise(P.xz*vec2(.076,.32)+uTime*.014);
    vec3 ray=reflect(v,normalize(n+vec3(.08*grain,0.,.12*(w-.5))));
    c*=.75+.56*w;
    glow+=.2*atmosphere(ray)+.59*pow(max(0.,dot(ray,uSun)),39.)*uRadiance;
  }else if(mode>10.5&&mode<11.5){
    vec2 cell=abs(fract(q*vec2(.98,.55))-.5);
    c+=.36*lineAt(min(cell.x,cell.y),.02,.044)*detail;
    glow+=.13*atmosphere(reflect(v,n));
  }else if(mode>11.5&&mode<12.5){
    c*=.89+.15*noise(q*.33)+.108*step(.39,fract(q.y*2.86))*detail;
  }else if(mode>12.5&&mode<13.5){
    glow+=base*(.42+1.36*dusk);
  }else if(mode>13.5&&mode<14.5){
    c*=.78+.31*step(.48,fract(q.y*2.7))*detail;
  }else if(mode>14.5&&mode<15.5&&n.y>.8){
    vec2 h=abs(st-.5);
    float circle=lineAt(length(h)-.397,.02,.008);
    float mark=max(lineAt(h.x-.097,.023,.008)*step(h.y,.19),step(h.x,.104)*lineAt(h.y,.02,.01));
    c=mix(c,vec3(.98,.79,.36),max(circle,mark));
  }else if(mode>15.5&&mode<16.5){
    vec2 a=abs(q);
    float paint=max(lineAt(min(span.x*.5-2.-a.x,span.y*.5-2.-a.y),.22,aa),lineAt(a.x,.22,aa));
    vec2 goal=vec2(span.x*.5-15.-a.x,13.-a.y);
    paint=max(paint,lineAt(min(goal.x,goal.y),.21,aa)*step(2.,.5*span.x-a.x));
    paint=max(paint,lineAt(length(a)-7.,.28,aa));
    c*=.87+.16*step(.5,fract(q.x*.103));
    c=mix(c,vec3(.91,.94,.85),paint);
  }else if(mode>16.5&&mode<17.5){
    vec2 h=st-.5;
    c*=.7+.38*step(.49,fract(atan(h.x,h.y+.00001)*1.92))+.26*step(.42,fract(length(h)*18.));
  }else if(mode>17.5&&mode<18.5){
    c*=.68+.37*step(.41,fract(st.y*9.));
  }else if(mode>18.5&&mode<19.5){
    c+=vec3(.43)*detail*max(lineAt(mod(q.x,3.)-1.5,.087,aa),lineAt(abs(q.y)-4.,.08,aa));
  }
  if(mode>19.5&&mode<21.5&&abs(n.y)<.1){
    float phase=mod(uTime+(mode>20.5?7.:0.),14.);
    float lens=floor(st.y*3.);
    vec2 uv=vec2(st.x-.5,fract(st.y*3.)-.5);
    float lit=1.-step(.5,abs(lens-(phase<6.1?0.:phase<7.?1.:2.)));
    vec3 tint=lens<.5?vec3(.024,.969,.479):lens<1.5?vec3(.971,.583,.102):vec3(.976,.063,.037);
    float glass=1.-smoothstep(.292,.422,length(uv));
    c=mix(c,.27*tint,glass);
    glow=tint*lit*(.42+1.17*glass);
  }
  if(mode>21.5&&mode<22.5&&abs(n.y)<.5){
    vec2 m=abs(st-.5);
    float border=lineAt(max(m.x,m.y)-.435,.023,.013);
    float stripe=lineAt(m.y-.097,.042,.013)*lineAt(m.x,.28,.012);
    c=mix(c,vec3(.92,.913,.839),max(stripe,border));
  }
  if(mode>23.5){
    float a=abs(st.y);
    float edge=lineAt(a-(span.x*.5-.7),.172,aa);
    float centre=lineAt(a-.223,.091,aa);
    float dash=lineAt(a-4.42,.111,aa)*lineAt(mod(st.x,9.)-4.5,2.32,aa)*step(17.,span.x);
    c*=.91+.16*noise(P.xz*.064);
    c+=detail*(vec3(.694,.701,.681)*(edge+dash)+vec3(.835,.626,.139)*centre);
    glow+=vec3(.39,.218,.079)*dusk*exp(-.019*pow(abs(mod(st.x,46.)-23.),2.))*smoothstep(3.,8.,a);
  }
  if(mode>22.5&&mode<23.5){
    float strip=step(.46,fract(st.x*11.));
    c=mix(c,vec3(.897,.829,.688),strip*.84);
    glow+=dusk*c*.12;
  }
  c*=1.+grain*.074*detail;
  gl_FragColor=vec4(air(c*illum*(1.-planeShadow(P))+glow,P),1.);
}
`

const box=new T.BoxGeometry()
// Infill beneath a pitched roof. The two triangular faces are separate
// from the overhanging eaves and use the wall's own material.
const gable=new T.BufferGeometry()
gable.setAttribute('position',new T.Float32BufferAttribute([
  -.5,-.5,.5, .5,-.5,.5, 0,.5,.5, .5,-.5,-.5, -.5,-.5,-.5, 0,.5,-.5
],3))
gable.setAttribute('uv',new T.Float32BufferAttribute([0,0,1,0,.5,1,0,0,1,0,.5,1],2))
gable.setIndex([0,1,2,3,4,5]);gable.computeVertexNormals()
const shapes={
  box,gable,...fittings,...joinery,
  octagon:new T.CylinderGeometry(.5,.5,1,8),
  vault:new T.CylinderGeometry(.5,.5,1,18,1,false,Math.PI/2,Math.PI).rotateX(Math.PI/2),
  drum:new T.CylinderGeometry(.5,.5,1,20),
  tank:new T.CylinderGeometry(.5,.5,1,10),
  taper:new T.CylinderGeometry(.34,.5,1,16),
  cone:new T.CylinderGeometry(.006,.5,1,16),
  flare:new T.CylinderGeometry(.5,.3,1,20),
  dome:new T.SphereGeometry(.5,20,7,0,Math.PI*2,0,Math.PI/2),
  rim:new T.TorusGeometry(.47,.03,6,40),
  loop:new T.TorusGeometry(.495,.005,5,56)
}
// The cap UVs of cylinders use the full unit square. Circular deck markings
// deliberately use these UVs, while vertical curtain walls use circumference.
const tmp=new T.Object3D(),rgb=new T.Color(),up=new T.Vector3(0,1,0),axis=new T.Vector3()
export function fabric(scene,light){
  const city=new T.Group(),roofTiles=[]
  city.name='Harbour City'
  scene.add(city)
  const materials=[{}, {SMALL:1},{SMALL:1,FITTINGS:1},{SMALL:1,FITTINGS:1,CLOSEUP:1}].map(defines=>light.material(vertex,fragment,{}, {defines,side:T.FrontSide}))
  const paving=pavement()
  const batches=new Map()
  function record(tile){
    return function(x,y,z,w,h,d,color,mode=0,kind='box',yaw=0,roll=0,pitch=0){
      const stride=tile===3?240:tile===2?600:480
      const key=tile?tile+':'+Math.floor(x/stride)+','+Math.floor(z/(stride-10))+kind:kind
      let batch=batches.get(key)
      if(!batch)batches.set(key,batch={kind,tile,parts:[]})
      batch.parts.push([x,y,z,w,h,d,color,mode,yaw,roll,pitch])
    }
  }
  const add=record(0),fine=record(1),fitting=record(2),closeup=record(3)
  function beam(x,y,z,x2,y2,z2,width,color,mode=0){
    const dx=x2-x,dy=y2-y,dz=z2-z
    add(.5*(x+x2),.5*(y+y2),.5*(z+z2),width,Math.hypot(dx,dy,dz),width,color,mode,'box',[dx,dy,dz])
  }
  function finish(){
    paving.draw(city,light.material(pavingVertex,fragment,{}, {side:T.DoubleSide}))
    for(const {kind,tile,parts} of batches.values()){
      const shape=shapes[kind],g=new T.BufferGeometry()
      g.index=shape.index;g.attributes={...shape.attributes}
      const channel=new T.InstancedBufferAttribute(new Float32Array(parts.length*2),2)
      g.setAttribute('cladding',channel)
      const mesh=new T.InstancedMesh(g,materials[+tile],parts.length)
      const radial=kind==='box'||kind==='gable'||tile>=2?0:1
      parts.forEach(([x,y,z,w,h,d,color,mode,yaw,roll,pitch],i)=>{
        tmp.position.set(x,y,z);tmp.scale.set(w,h,d)
        if(Array.isArray(yaw))tmp.quaternion.setFromUnitVectors(up,axis.fromArray(yaw).normalize())
        else tmp.rotation.set(pitch,yaw,roll,'YXZ')
        tmp.updateMatrix()
        mesh.setMatrixAt(i,tmp.matrix)
        mesh.setColorAt(i,rgb.setRGB(...color))
        channel.setXY(i,mode,radial)
      })
      mesh.name=(tile?'Street & roof detail · ':'City · ')+kind
      mesh.computeBoundingSphere()
      mesh.matrixAutoUpdate=false
      if(tile){
        if(tile===3){
          mesh.userData.lowRange=153
          mesh.userData.range=305
          mesh.userData.joinery=true
        }else if(tile===2){
          mesh.userData.lowRange=345
          mesh.userData.range=795
        }
        roofTiles.push(mesh);scene.add(mesh)
      }else{
        mesh.layers.enable(2);city.add(mesh)
      }
      parts.length=0
    }
    batches.clear()
    return {city,roofTiles}
  }
  return {add,fine,fitting,closeup,beam,finish,...paving}
}
