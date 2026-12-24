import * as T from 'three'
import {fittings} from './urbanJoinery.js'

// A finish describes the physical surface, independent of the building's shape.
// Use local UVs and dimensions so that floors, bays and window reveals terminate
// at corners even on a rotated building or a curved curtain wall.
export const F={
  plain:0, curtain:1, ribbon:2, brick:3, deco:4, glass:5, slate:6, paver:7,
  road:8, lawn:9, water:10, solar:11, shingle:12, lamp:13, vent:14,
  landing:15, pitch:16, fan:17, seat:18, parking:19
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
    #ifdef FITTINGS
      float limit=mix(735.,310.,uLow);
    #else
      float limit=mix(1520.,470.,uLow);
    #endif
    float fade=smoothstep(.82*limit,limit,d);
    P=mix(P,instanceMatrix[3].xyz,fade);
  #endif
  gl_Position=projectionMatrix*viewMatrix*vec4(P,1.);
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
    vec2 edge=span*.5-abs(q);
    float a=min(edge.x,edge.y),b=max(edge.x,edge.y);
    float straight=smoothstep(7.,9.,b);
    float crossing=lineAt(b-10.,1.73,aa)*lineAt(mod(a+.72,1.44)-.72,.385,aa)*step(a,5.65);
    float shoulders=lineAt(a-6.25,.14,aa)*straight;
    float lane=lineAt(a-3.48,.1,aa)*lineAt(mod(b,8.)-4.,1.84,aa);
    float stop=lineAt(b-13.,.21,aa)*step(a,6.);
    float yellow=lineAt(a-.22,.078,aa)*smoothstep(12.,13.,b);
    c*=.932+.21*grain-.11*lineAt(a-2.4,.85,aa)*straight;
    c+=detail*(vec3(.49,.47,.42)*(crossing+shoulders+stop+lane*straight)+vec3(.76,.51,.13)*yellow);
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
  }else if(mode>18.5){
    c+=vec3(.43)*detail*max(lineAt(mod(q.x,3.)-1.5,.087,aa),lineAt(abs(q.y)-4.,.08,aa));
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
  box,gable,...fittings,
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
  const materials=[{}, {SMALL:1},{SMALL:1,FITTINGS:1}].map(defines=>light.material(vertex,fragment,{}, {defines,side:T.FrontSide}))
  const batches=new Map()
  function record(tile){
    return function(x,y,z,w,h,d,color,mode=0,kind='box',yaw=0,roll=0,pitch=0){
      const stride=tile===2?600:480
      const key=tile?tile+':'+Math.floor(x/stride)+','+Math.floor(z/(stride-10))+kind:kind
      let batch=batches.get(key)
      if(!batch)batches.set(key,batch={kind,tile,parts:[]})
      batch.parts.push([x,y,z,w,h,d,color,mode,yaw,roll,pitch])
    }
  }
  const add=record(0),fine=record(1),fitting=record(2)
  function beam(x,y,z,x2,y2,z2,width,color,mode=0){
    const dx=x2-x,dy=y2-y,dz=z2-z
    add(.5*(x+x2),.5*(y+y2),.5*(z+z2),width,Math.hypot(dx,dy,dz),width,color,mode,'box',[dx,dy,dz])
  }
  function finish(){
    for(const {kind,tile,parts} of batches.values()){
      const shape=shapes[kind],g=new T.BufferGeometry()
      g.index=shape.index;g.attributes={...shape.attributes}
      const channel=new T.InstancedBufferAttribute(new Float32Array(parts.length*2),2)
      g.setAttribute('cladding',channel)
      const mesh=new T.InstancedMesh(g,materials[+tile],parts.length)
      const radial=kind==='box'||kind==='gable'||tile===2?0:1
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
        if(tile===2){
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
  return {add,fine,fitting,beam,finish}
}
