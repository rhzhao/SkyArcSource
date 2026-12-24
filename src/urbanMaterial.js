import {shellRoof} from './shellRoof.js'
import {frond} from './bayFrond.js'
import {frontage} from './frontage.js'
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
  landing:15, pitch:16, fan:17, seat:18, parking:19, signalX:20, signalZ:21, banner:22, shop:23,
  avenue:24, collector:25, localRoad:26, sidewalk:27, crossing:28
}
const vertex=`
attribute vec2 cladding;
varying vec3 P,N,base;
varying vec2 st,span;
varying vec2 props;
#ifdef SMALL
uniform float uLow;
varying float coverage;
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
  props=vec2(cladding.x,floor(seed*1024.));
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
    // Let MSAA resolve a smooth withdrawal in place. Pushing railings
    // through the wall as they leave range made coplanar faces sparkle.
    coverage=1.-smoothstep(.68*limit,limit,d);
  #endif
  gl_Position=projectionMatrix*(viewMatrix*vec4(P,1.));
  #ifdef SMALL
    if(coverage<=0.)gl_Position=vec4(2.,2.,2.,1.);
  #endif
}
`
const fragment=`
varying vec3 P,N,base;
varying vec2 st,span;
varying vec2 props;
#ifdef SMALL
varying float coverage;
#else
const float coverage=1.;
#endif
// Overlap of a stripe and a pixel in the stripe's own coordinates.
// aa is half the pixel width. Thin paint conserves area at a distance.
float lineAt(float d,float width,float aa){
  float r=max(aa,.0001);
  return clamp((min(d+r,width)-max(d-r,-width))/(2.*r),0.,1.);
}
// A unit-period pulse centred at an integer. Take a box integral before
// repeating, so a derivative never crosses a fract/mod discontinuity.
// Roll contrast off around Nyquist. Once the shape is unresolved only
// the mean duty survives, independent of the camera's subpixel offset.
float band(float x,float duty,float pixel){
  float w=clamp(pixel,.0005,1.);
  float a=fract(x+.5*duty)-.5*w;
  float b=a+w;
  float area=clamp(((floor(b)-floor(a))*duty+min(fract(b),duty)-min(fract(a),duty))/w,0.,1.);
  return area+(duty-area)*smoothstep(.32,.72,w);
}
float joints(vec2 x,vec2 duty,vec2 pixel){
  vec2 mask=vec2(band(x.x,duty.x,pixel.x),band(x.y,duty.y,pixel.y));
  return mask.x+mask.y-mask.x*mask.y;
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
  float occl=P.z>4660.?airportShade(P+n*1.48):cityShade(P+n*1.48);
  float sky=.79+.21*smoothstep(22.,72.,P.y);
  vec3 illum=(vec3(.487,.548,.632)+.186*n.y)*(.74+.26*uWarm.b);
  illum=diffuseGI(P,n,illum);
  illum+=uWarm*(sun*.77)*(1.-occl*.86);
  illum*=sky*(1.-occl*.22);
  float dusk=1.-smoothstep(.598,.812,uWarm.g);
  vec3 c=base,glow=vec3(0.);
  // No fractional interpolation error is allowed into the tenant hash.
  float mode=props.x,seed=floor(props.y+.5);
  vec2 q=(st-.5)*span;
  vec2 pixel=max(fwidth(st),vec2(.000001));
  vec2 wall=pixel*span;
  vec3 footprint=fwidth(P);
  float aa=max(.002,.5*length(footprint));
  float grain=noise((P.xz+P.y*vec2(.57,.68))*.132)-.5;
  if(mode>.5&&mode<5.5&&abs(n.y)<.6){
    bool tower=mode<1.5,strip=mode>1.5&&mode<2.5,brick=mode>2.5&&mode<3.5;
    bool deco=mode>3.5&&mode<4.5;
    float bay=tower?2.45:(strip?3.15:(brick?4.25:3.78));
    vec2 bays=max(vec2(1.),floor(span/vec2(bay,brick?3.52:3.87)+.5));
    vec2 f=st*bays;
    vec2 fw=pixel*bays;
    vec2 frame=tower?vec2(.033,.095):strip?vec2(.043,.163):brick?vec2(.205,.173):deco?vec2(.134,.115):vec2(.025,.046);
    vec2 aperture=1.-2.*frame;
    vec2 glass=vec2(band(f.x-.5,aperture.x,fw.x),band(f.y-.5,aperture.y,fw.y));
    float mask=glass.x*glass.y;
    // The bay and the floor lose contrast at independent distances.
    // Fade random window variation near cell edges before changing IDs.
    vec2 screen=1.-smoothstep(vec2(.13),vec2(.63),fw);
    vec2 boundary=min(fract(f),1.-fract(f))+.5*frame;
    screen*=smoothstep(vec2(0.),max(.85*fw,vec2(.001)),boundary);
    float visible=screen.x*screen.y;
    float tenant=room(floor(f)+vec2(seed,mod(seed,67.)));
    float level=room(vec2(floor(f.y),seed));
    float blindDepth=.225+.49*fract(tenant*23.);
    float blind=step(.73,tenant)*visible*band(f.y+blindDepth*.5,blindDepth,fw.y);
    float slat=band(f.y*29.,.56,fw.y*29.);
    vec3 ray=reflect(v,n);
    vec3 env=mix(vec3(.052,.098,.135),atmosphere(ray),smoothstep(-.55,.27,ray.y));
    env=reflectedCity(P,n,ray,env);
    float fres=pow5(1.-clamp(-dot(v,n),0.,1.));
    vec3 tint=tower?base:vec3(.112,.228,.291);
    if(mode>4.5)tint=mix(tint,base,.69);
    vec3 pane=.55*tint+env*(.295+.23*fres);
    pane*=.935+.18*(level-.5)*screen.y+.14*(tenant-.5)*visible;
    pane*=.68+.32*sky;
    pane+=uRadiance*.67*pow(max(0.,dot(ray,uSun)),72.);
    float lit=mix(.28,step(.72,tenant),visible)*mix(.69,step(.31,level),screen.y);
    pane+=vec3(.8,.49,.22)*(dusk+.032)*lit;
    pane=mix(pane,vec3(.651,.596,.507)*illum+env*.105,blind*(.49+.19*slat));
    // Recessed jambs and a small transom casting a shadow into the reveal.
    float reveal=band(f.y-.95+frame.y,.088,fw.y);
    float spine=band(f.x-.5,brick?.032:.018,fw.x);
    float transom=band(f.y-(strip?.719:.642),.022,fw.y);
    pane*=1.-.14*reveal-.113*transom-(brick?.47:.26)*spine;
    if(brick){
      vec2 tile=vec2(1.62,3.6),masonry=st*span*tile,brickPixel=wall*tile;
      masonry.x+=.5*mod(floor(masonry.y),2.);
      float blocks=1.-smoothstep(.15,.65,max(brickPixel.x,brickPixel.y));
      float mortar=joints(masonry,vec2(.036,.074),brickPixel);
      c*=.995+.17*(room(floor(masonry))-.5)*blocks;
      c=mix(c,vec3(.682,.634,.553),mortar*blocks*.34);
    }
    if(deco)c*=.78+.27*band(f.x,.22,fw.x);
    if(tower)c*=.52+.45*band(f.x,.08,fw.x);
    if(strip)c*=.88+.12*band(f.y-.61,.78,fw.y);
    c*=.81+.21*smoothstep(0.,.24,1.-st.y);
    // Recessed returns, centre sash and warm interior wall, sampled in
    // metres. Convolve each narrow feature before its bay becomes subpixel.
    vec2 uv=fract(f);
    vec2 recess=smoothstep(frame,frame+.068+fw*.41,min(uv,1.-uv));
    float mullion=band(f.x-.5,.024,fw.x);
    float lightWell=(.77+.23*recess.x*recess.y);
    float lining=band(f.x-.26,.084,fw.x)*step(.61,tenant)*.37;
    pane*=mix(1.,lightWell,visible);
    pane=mix(pane,vec3(.53,.41,.285)*illum,lining*visible);
    pane=mix(pane,(tower?vec3(.158,.204,.231):vec3(.63,.61,.55))*illum,
        .71*max(mullion,transom)*visible);
    c*=1.-.088*detail*smoothstep(.61,.8,noise(vec2(P.x-P.z,P.y*.24)*.18));
    vec3 facade=mix(c*illum,pane*(.97-.31*occl),mask);
    float sill=band(f.y-frame.y+.013,.026,fw.y);
    facade+=vec3(.146,.145,.126)*illum*sill*glass.x;
    gl_FragColor=vec4(air(facade*(1.-planeShadow(P)),P),coverage);
    return;
  }
  if(mode>5.5&&mode<7.5&&n.y>.85){
    // Roof membranes have wide seams. Streets use smaller dressed pavers.
    vec2 pitch=mode<6.5?vec2(3.4):vec2(.844,.522);
    vec2 grid=q/pitch,foot=wall/pitch;
    float grout=joints(grid+.5,vec2(.018)/pitch,foot);
    float stone=(room(floor(grid+.5))-.5)*(1.-smoothstep(.15,.74,max(foot.x,foot.y)));
    c*=.91+.12*noise(P.xz*.074)+.074*stone-.17*grout;
    if(mode<6.5)c*=.82+.18*smoothstep(.0,2.,min(.5*span.x-abs(q.x),.5*span.y-abs(q.y)));
  }else if(mode>7.5&&mode<8.5){
    c*=.865+.22*noise(P.xz*.031)+.17*grain;
  }else if(mode>8.5&&mode<9.5){
    c*=.79+.3*noise(P.xz*.022)+.23*grain;
  }else if(mode>9.5&&mode<10.5){
    // A long advancing wave and two shorter cross-wind trains. Keep
    // phase in world space so pieces of a winding river share the flow.
    vec2 advect=P.xz+uTime*vec2(.84,.31);
    vec2 wind=vec2(.8624,.5062),across=vec2(-wind.y,wind.x);
    float gust=noise(advect*.021);
    vec2 ripple=texture2D(uNoise,(advect+uTime*across*.35)*.027).gb-vec2(.42,.5);
    float stream=dot(wind,P.xz),lateral=dot(across,P.xz);
    float a=cos(stream*1.2+lateral*.23+uTime*3.4+gust*9.)*(1.-smoothstep(.42,1.83,aa));
    float b=cos(stream*3.8-lateral*.89+uTime*6.25+gust*12.)*(1.-smoothstep(.17,.65,aa));
    float d=cos(stream*7.73+lateral*4.71-uTime*9.08+4.8*gust)*(1.-smoothstep(.064,.29,aa));
    vec2 tilt=wind*(.071*a+.039*b+.033*d)+across*(.032*b-.023*d)+.117*ripple;
    vec3 ray=reflect(v,normalize(n+vec3(tilt.x,0.,tilt.y)));
    float fres=pow5(1.-clamp(-dot(v,n),0.,1.));
    c*=.806+.347*gust+.045*a;
    if(abs(n.y)<.88&&P.y>15.&&P.x>1300.&&P.z< -2000.){
      float flow=noise(vec2(P.z*.151,(P.y+uTime*9.)*.039));
      c=mix(c,vec3(.78,.934,.937),.29+.63*flow);
    }
    glow+=(.14+.33*fres)*atmosphere(ray)+.493*pow(max(0.,dot(ray,uSun)),48.)*uRadiance;
  }else if(mode>10.5&&mode<11.5){
    vec2 pitch=vec2(.98,.55);
    float cell=joints(q*pitch+.5,vec2(.043),wall*pitch);
    c+=.36*cell*detail;
    glow+=.13*atmosphere(reflect(v,n));
  }else if(mode>11.5&&mode<12.5){
    vec2 pitch=vec2(1.35,2.86);
    vec2 tile=q*pitch,foot=wall*pitch;
    float bond=1.-smoothstep(.18,.66,foot.y);
    tile.x+=.5*mod(floor(tile.y),2.)*bond;
    c*=.89+.15*noise(q*.33)+.108*band(tile.y-.695,.61,foot.y)-.174*joints(tile,vec2(.035,.061),foot);
  }else if(mode>12.5&&mode<13.5){
    glow+=base*(.42+1.36*dusk);
  }else if(mode>13.5&&mode<14.5){
    c*=.78+.31*band(q.y*2.7-.74,.52,wall.y*2.7);
  }else if(mode>14.5&&mode<15.5&&n.y>.8){
    vec2 h=abs(st-.5);
    float circle=lineAt(length(h)-.397,.02,.5*length(pixel));
    float mark=max(lineAt(h.x-.097,.023,.5*pixel.x)*lineAt(h.y,.19,.5*pixel.y),lineAt(h.x,.104,.5*pixel.x)*lineAt(h.y,.02,.5*pixel.y));
    c=mix(c,vec3(.98,.79,.36),max(circle,mark));
  }else if(mode>15.5&&mode<16.5){
    vec2 a=abs(q);
    float paint=max(lineAt(min(span.x*.5-2.-a.x,span.y*.5-2.-a.y),.22,aa),lineAt(a.x,.22,aa));
    vec2 goal=vec2(span.x*.5-15.-a.x,13.-a.y);
    paint=max(paint,lineAt(min(goal.x,goal.y),.21,aa)*step(2.,.5*span.x-a.x));
    paint=max(paint,lineAt(length(a)-7.,.28,aa));
    c*=.87+.16*band(q.x*.103-.75,.5,wall.x*.103);
    c=mix(c,vec3(.91,.94,.85),paint);
  }else if(mode>16.5&&mode<17.5){
    vec2 h=st-.5;
    float phase=atan(h.x,h.y+.00001)*1.909859;
    float pitch=length(pixel);
    float blades=band(phase-.745,.51,1.91*pitch/max(.001,length(h)));
    c*=.7+.38*blades+.26*band(length(h)*18.-.71,.58,pitch*18.);
  }else if(mode>17.5&&mode<18.5){
    c*=.68+.37*band(st.y*9.-.705,.59,pixel.y*9.);
  }else if(mode>18.5&&mode<19.5){
    c+=vec3(.43)*detail*max(band(q.x/3.-.5,.058,wall.x/3.),lineAt(abs(q.y)-4.,.08,.5*wall.y));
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
    float border=lineAt(max(m.x,m.y)-.435,.023,.5*max(pixel.x,pixel.y));
    float stripe=lineAt(m.y-.097,.042,.5*pixel.y)*lineAt(m.x,.28,.5*pixel.x);
    c=mix(c,vec3(.92,.913,.839),max(stripe,border));
  }
  // Road ribbons are in metres along and across the road. Differentiate
  // before folding the lanes so oblique views preserve long thin marks.
  if(mode>26.5&&mode<27.5){
    vec2 bond=vec2(.61,.315);
    vec2 paving=st/bond,foot=pixel/bond;
    float resolved=1.-smoothstep(.2,.85,max(foot.x,foot.y));
    paving.x+=.5*mod(floor(paving.y),2.)*resolved;
    float grout=joints(paving,vec2(.014)/bond,foot);
    float stone=(room(floor(paving))-.5)*resolved;
    float border=lineAt(abs(st.y)-.5*span.x+.137,.126,pixel.y*.5);
    float seam=band(st.x/1.04,.016,pixel.x/1.04);
    c=mix(base,vec3(.563,.542,.488),.33+.35*grain);
    c*=1.+.133*stone-.27*grout+.106*grain;
    c=mix(c,vec3(.607,.601,.569)*(.944-.31*seam+.133*grain),border);
  }else if(mode>23.5){
    float halfRoad=max(.5*span.x,1.);
    float halfPixel=.5*pixel.y;
    float a=abs(st.y),s=st.x;
    bool minor=mode>25.5&&mode<26.5;
    bool crossing=mode>27.5;
    float wide=step(14.5,span.x);
    float margin=halfRoad-.57;
    float laneWidth=margin/(1.+wide);
    float lane=abs(a-laneWidth*.5-wide*laneWidth*step(laneWidth,a));
    float rubber=lineAt(lane-min(.764,.241*laneWidth),.262,halfPixel);
    float edge=smoothstep(margin-.47,margin+.4,a);
    float patches=noise(P.xz*.0187);
    vec2 pavingUV=P.xz*mat2(.871,-.491,.491,.871);
    float repairs=smoothstep(.45,.62,noise(pavingUV*vec2(.004,.021)));
    float chips=texture2D(uNoise,pavingUV*.031).a;
    float cracks=band(s/8.73+.092*patches,.005,pixel.x/8.73);
    float repaired=repairs*(.45+.55*patches);
    vec3 asphalt=minor?vec3(.193,.195,.191):vec3(.141,.161,.178);
    c=mix(c,asphalt,.87)*(.846+.235*patches+.169*grain+.129*chips);
    c*=1.-.168*edge-.1*rubber-.13*cracks-(minor?.22:.133)*repaired;
    if(!minor){
      float centre=mode<24.5?lineAt(st.y-.187,.082,halfPixel)+lineAt(st.y+.187,.082,halfPixel):lineAt(st.y,.101,halfPixel);
      float dash=lineAt(a-laneWidth,.096,halfPixel)*band(s/8.4,.465,pixel.x/8.4)*wide;
      float shoulder=lineAt(a-margin,.114,halfPixel);
      float paint=shoulder+dash;
      if(crossing){
        centre=0.;
        paint=band(st.y/1.188,.497,pixel.y/1.188)*lineAt(st.y,margin-.227,halfPixel);
      }
      float wear=detail*(.647+.196*chips+.189*patches);
      c=mix(c,vec3(.902,.907,.853),sat(wear*paint));
      c=mix(c,vec3(.964,.659,.146),sat(wear*centre));
    }
    glow+=vec3(.39,.218,.079)*dusk*exp(-.019*pow(abs(mod(s,46.)-23.),2.))*smoothstep(2.,8.,a);
  }
  if(mode>22.5&&mode<23.5){
    float strip=band(st.x*11.-.73,.54,pixel.x*11.);
    c=mix(c,vec3(.897,.829,.688),strip*.84);
    glow+=dusk*c*.12;
  }
  c*=1.+grain*.074*detail;
  gl_FragColor=vec4(air(c*illum*(1.-planeShadow(P))+glow,P),coverage);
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
  shell0:shellRoof(0),shell1:shellRoof(1),shell2:shellRoof(2),
  box,gable,frond:frond(),...fittings,...frontage,...joinery,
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
  const materials=[{}, {SMALL:1},{SMALL:1,FITTINGS:1},{SMALL:1,FITTINGS:1,CLOSEUP:1}].map(defines=>light.material(vertex,fragment,{}, {defines,side:T.FrontSide,alphaToCoverage:!!defines.SMALL}))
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
        mesh.layers.enable(2);mesh.layers.enable(3);city.add(mesh)
      }
      parts.length=0
    }
    batches.clear()
    return {city,roofTiles}
  }
  return {add,fine,fitting,closeup,beam,finish,...paving}
}
