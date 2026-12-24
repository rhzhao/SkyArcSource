@group(2) @binding(0) var reflected:texture_2d<f32>;
struct Survey{
 @location(0) p:vec3f, @location(1) type_normal:vec4i, @location(2) u:f32,
 @location(3) vw:vec2i, @location(4) info:f32,
}
fn unpack_survey(vertex:Survey)->MeshIn{
 let tag=vertex.type_normal.w;
 let n=vertex.type_normal.xyz;
 let normal=select(vec3f(n)/127.,vec3f(.6,-.8,0.),all(n==vec3i(0)));
 return MeshIn(vertex.p,normal,vec4f(vertex.u,vec2f(vertex.vw)/1024.,vertex.info),select(f32(tag),3.5,tag==127));
}
@vertex fn district_vs(v:Survey)->@builtin(position) vec4f{return g.district*vec4f(v.p-g.origin.xyz,1.);}
// No moving models or local horizon gather on the coarse 32 m survey.
// Preserve the full coastline, sun mask and mountain silhouettes in mirrors.
@vertex fn ridge_vs(input:Survey)->Surface {
 let v=unpack_survey(input);
 let p=v.p-g.origin.xyz;
 // Twilight and night: the baked solar ridge mask casts no shadow.
 let painted=vec4f(0.,0.,0.,select(select(v.c.y,v.c.x,g.sun.w>.5),0.,no_direct_sun()));
 return Surface(g.vp*vec4f(p,1.),p,v.n,painted,v.p,0.,vec2f(0.));
}
// A common set of warped erosion channels, bedding planes and fracture
// lines on the two sides of the LOD transition. Project in three dimensions
// so even the steepest cliffs retain a grain at grazing view angles.
// M03: crags split into its world-locked core and the footprint fade.
// The core depends on position only, so the 32 m ridge reuses the exact
// value already sampled by the near terrain in the LOD blend band.
struct Crag{body:vec3f,bands:f32,grain:f32,tail:f32}
fn crag_core(p:vec3f)->Crag{
 let t=vec2f(.77*p.x-.64*p.z,.81*p.y+.17*p.x+.072*p.z);
 let warp=noise(p.xz*.011+vec2f(p.y*.004))-.5;
 let q=t+vec2f(warp*14.,5.*warp);
 let fault=noise3(p*vec3f(.017,.016,.013));
 let joint=.54*noise(q*vec2f(.053,.014))+.46*fault;
 let gully=abs(joint-.44);
 let fold=abs(noise(vec2f(q.x*.021+joint*.58,q.y*.087+warp))-.49);
 let scree=noise3(p*.098+vec3f(warp));
 let grain=noise3(p*vec3f(.67,.88,.59));
 let cut=smoothstep(.014,.108,gully);
 let stone=.72+.34*cut+.63*(scree-.5)+.5*(fold-.21);
 let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));
 // A long, tilted gneiss bed cut by two sets of steep joints.
 let bedrock=p.y+.26*p.x-.11*p.z+75.*noise3(p*.0037)+13.*fault;
 let layers=noise(vec2f(.049*bedrock,.007*q.x+fault*.25));
 let splits=abs(noise(vec2f(q.x*.043+warp,.005*p.y))-.49);
 let patina=mix(vec3f(.087,.105,.126),vec3f(.231,.204,.18),smoothstep(.14,.86,.37*layers+.41*joint+.22*fault));
 let ledge=1.-smoothstep(.03,.12,abs(layers-.48));
 return Crag(patina*stone,bands,grain,.72+.33*smoothstep(.012,.095,splits)+.10*ledge);
}
fn crag_finish(k:Crag,foot:f32)->vec3f{
 let fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(k.bands-.5)+.34*(k.grain-.5));
 return k.body*fine*k.tail;
}
// A 320 m melt band follows elevation. A fixed, continuous offset lets
// nearby ridges share snowfields without a straight horizontal paint line.
// Keep in sync with Studio's snow_cover. No slope, camera, tile or time input.
const SNOW_BASE=1600.;
const SNOW_BAND=160.;
const SNOW_MARGIN=100.;
const SNOW_START=SNOW_BASE-SNOW_BAND-SNOW_MARGIN;
fn snow_coverage(xz:vec2f,height:f32)->f32{
 if height<=SNOW_START {return 0.;}
 if height>=SNOW_BASE+SNOW_BAND+SNOW_MARGIN {return 1.;}
 let mountain=noise(xz/815.);
 let bowl=noise(xz/173.+vec2f(17.,-9.));
 let drift=noise(xz/39.+vec2f(-4.,56.));
 let offset=SNOW_MARGIN*clamp(3.1*(.58*mountain+.28*bowl+.14*drift-.5),-1.,1.);
 return smoothstep(-SNOW_BAND,SNOW_BAND,height-SNOW_BASE-offset);
}
// M03: snow colour without its coverage. Coverage is evaluated first and
// the colour only where it is non-zero (mix by 0 returns the rock exactly).
fn snow_drifts(p:vec3f)->f32{return noise(p.xz*.015+vec2f(p.y*.026));}
fn snow_flake(p:vec3f)->f32{return noise3(p*vec3f(.17,.09,.18));}
fn snow_tint(p:vec3f,n:vec3f,variation:f32,drifts:f32,flake:f32)->vec3f{
 let fold=noise3(p*.036+variation);
 let ice=mix(vec3f(.407,.524,.642),vec3f(.855,.88,.91),smoothstep(.21,.77,fold*.63+drifts*.37));
 let relief=1.-.34*(1.-smoothstep(.10,.62,n.y))*(.46+.54*fold);
 return ice*relief*(.94+.14*flake);
}
// The low coastal terraces use the same height band in both terrain LODs.
// Preserve the cliffs above the tide line and feather into the dunes.
fn sand_region(p:vec3f)->bool{
 return !(p.x< -805. || p.x>429. || p.z< -2410. || p.z> -1210. || p.y>6.8);
}
fn sand_blend(base:vec3f,p:vec3f,n:vec3f,drift:f32,r:f32)->vec3f{
 let shelf=(1.-smoothstep(3.,5.85,p.y+1.33*(drift-.5)+.64*(r-.5)))
    *smoothstep(.924,.991,n.y)*smoothstep(-.42,.36,p.y);
 let sand=vec3f(.74,.56,.33)*(.77+.23*drift+.18*r)*(.52+.48*smoothstep(.26,1.95,p.y));
 return mix(base,sand,shelf);
}
fn resort_sand(base:vec3f,p:vec3f,n:vec3f)->vec3f{
 if !sand_region(p) {return base;}
 return sand_blend(base,p,n,noise(p.xz*.043),noise(p.xz*.121));
}
// M03: position-only intermediates the near terrain may hand to the ridge
// in the LOD blend band. Never cached across fragments or frames.
struct TerraShare{crag:Crag,crag_ok:bool,cover:f32,cover_ok:bool,drifts:f32,flake:f32,snow_ok:bool}
fn terra_none()->TerraShare{return TerraShare(Crag(vec3f(0.),0.,0.,0.),false,0.,false,0.,0.,false);}
// rgb: ridge albedo, a: snow coverage (0 at or below SNOW_START).
fn terra_ridge(p:vec3f,n:vec3f,k:TerraShare)->vec4f{
 let v=noise((p.xz+vec2f(p.y*.16,p.y*.10))*.015);
 let c=noise(p.xz*.0024);
 let rock=smoothstep(.166,.51,1.-n.y+.163*v);
 let grass=mix(vec3f(.082,.123,.051),vec3f(.011,.056,.033),smoothstep(.39,.66,.4*v+.6*c));
 let scale=length(p-g.origin.xyz-g.eye.xyz)*.0013;
 let clump=noise(p.xz*.049+vec2f(c,.08*p.y));
 let trees=mix(.87+.29*c,.49+.92*clump,smoothstep(.09,.38,v)*(1.-smoothstep(700.,1120.,p.y)));
 var ridge=grass*trees;
 if rock!=0. {
    var core=k.crag;
    if !k.crag_ok {core=crag_core(p);}
    ridge=mix(grass*trees,crag_finish(core,scale)*(.65+.48*v+.31*c),rock);
 }
 var stone=ridge;
 var cover=0.;
 if p.y>SNOW_START{
    cover=k.cover;
    if !k.cover_ok {cover=snow_coverage(p.xz,p.y);}
    if cover!=0. {
       var drifts=k.drifts;
       var flake=k.flake;
       if !k.snow_ok {drifts=snow_drifts(p);flake=snow_flake(p);}
       stone=mix(ridge,snow_tint(p,n,v,drifts,flake),cover);
    }
 }
 return vec4f(resort_sand(mix(vec3f(.50,.376,.198),stone,smoothstep(.55,5.8,p.y+2.*c)),p,n),cover);
}
fn a217_crags(p:vec3f,foot:f32)->vec3f{
 let t=vec2f(.77*p.x-.64*p.z,.81*p.y+.17*p.x+.072*p.z);
 let warp=noise(p.xz*.011+vec2f(p.y*.004))-.5;
 let q=t+vec2f(warp*14.,5.*warp);
 let fault=noise3(p*vec3f(.017,.016,.013));
 let joint=.54*noise(q*vec2f(.053,.014))+.46*fault;
 let gully=abs(joint-.44);
 let fold=abs(noise(vec2f(q.x*.021+joint*.58,q.y*.087+warp))-.49);
 let scree=noise3(p*.098+vec3f(warp));
 let grain=noise3(p*vec3f(.67,.88,.59));
 let cut=smoothstep(.014,.108,gully);
 let stone=.72+.34*cut+.63*(scree-.5)+.5*(fold-.21);
 let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));
 let fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(bands-.5)+.34*(grain-.5));
 // A long, tilted gneiss bed cut by two sets of steep joints.
 let bedrock=p.y+.26*p.x-.11*p.z+75.*noise3(p*.0037)+13.*fault;
 let layers=noise(vec2f(.049*bedrock,.007*q.x+fault*.25));
 let splits=abs(noise(vec2f(q.x*.043+warp,.005*p.y))-.49);
 let patina=mix(vec3f(.087,.105,.126),vec3f(.231,.204,.18),smoothstep(.14,.86,.37*layers+.41*joint+.22*fault));
 let ledge=1.-smoothstep(.03,.12,abs(layers-.48));
 return patina*stone*fine*(.72+.33*smoothstep(.012,.095,splits)+.10*ledge);
}
// A 320 m melt band follows elevation. A fixed, continuous offset lets
// nearby ridges share snowfields without a straight horizontal paint line.
// Keep in sync with Studio's snow_cover. No slope, camera, tile or time input.
fn a217_snow_coverage(xz:vec2f,height:f32)->f32{
 if height<=SNOW_START {return 0.;}
 if height>=SNOW_BASE+SNOW_BAND+SNOW_MARGIN {return 1.;}
 let mountain=noise(xz/815.);
 let bowl=noise(xz/173.+vec2f(17.,-9.));
 let drift=noise(xz/39.+vec2f(-4.,56.));
 let offset=SNOW_MARGIN*clamp(3.1*(.58*mountain+.28*bowl+.14*drift-.5),-1.,1.);
 return smoothstep(-SNOW_BAND,SNOW_BAND,height-SNOW_BASE-offset);
}
fn a217_snowpack(p:vec3f,n:vec3f,variation:f32)->vec4f {
 let fold=noise3(p*.036+variation);
 let drifts=noise(p.xz*.015+vec2f(p.y*.026));
 let flake=noise3(p*vec3f(.17,.09,.18));
 let ice=mix(vec3f(.407,.524,.642),vec3f(.855,.88,.91),smoothstep(.21,.77,fold*.63+drifts*.37));
 let relief=1.-.34*(1.-smoothstep(.10,.62,n.y))*(.46+.54*fold);
 return vec4f(ice*relief*(.94+.14*flake),a217_snow_coverage(p.xz,p.y));
}
// The low coastal terraces use the same height band in both terrain LODs.
// Preserve the cliffs above the tide line and feather into the dunes.
fn a217_resort_sand(base:vec3f,p:vec3f,n:vec3f)->vec3f{
 if p.x< -805. || p.x>429. || p.z< -2410. || p.z> -1210. || p.y>6.8 {return base;}
 let drift=noise(p.xz*.043);
 let r=noise(p.xz*.121);
 let shelf=(1.-smoothstep(3.,5.85,p.y+1.33*(drift-.5)+.64*(r-.5)))
    *smoothstep(.924,.991,n.y)*smoothstep(-.42,.36,p.y);
 let sand=vec3f(.74,.56,.33)*(.77+.23*drift+.18*r)*(.52+.48*smoothstep(.26,1.95,p.y));
 return mix(base,sand,shelf);
}
fn ridge_color(p:vec3f,n:vec3f)->vec3f{
 let v=noise((p.xz+vec2f(p.y*.16,p.y*.10))*.015);
 let c=noise(p.xz*.0024);
 let rock=smoothstep(.166,.51,1.-n.y+.163*v);
 let grass=mix(vec3f(.082,.123,.051),vec3f(.011,.056,.033),smoothstep(.39,.66,.4*v+.6*c));
 let scale=length(p-g.origin.xyz-g.eye.xyz)*.0013;
 let clump=noise(p.xz*.049+vec2f(c,.08*p.y));
 let trees=mix(.87+.29*c,.49+.92*clump,smoothstep(.09,.38,v)*(1.-smoothstep(700.,1120.,p.y)));
 let ridge=mix(grass*trees,a217_crags(p,scale)*(.65+.48*v+.31*c),rock);
 var stone=ridge;
 if p.y>SNOW_START{
    let snow=a217_snowpack(p,n,v);
    stone=mix(ridge,snow.rgb,snow.a);
 }
 return a217_resort_sand(mix(vec3f(.50,.376,.198),stone,smoothstep(.55,5.8,p.y+2.*c)),p,n);
}
// Secondary cleavages split the sunlit and shaded sides of an arête.
// Filter subpixel fissures and keep water, snow fields and lowlands smooth.
fn rock_face(p:vec3f,n:vec3f,fp:f32)->vec3f{
  let alpine=smoothstep(540.,1600.,p.y)*smoothstep(.018,.31,1.-n.y);
  if alpine<.01 || fp>15. {return n;}
  let joint=vec3f(.684,.323,-.655);
  let fault=vec3f(-.269,.522,-.796);
  let v=vec2f(dot(joint,p),dot(fault,p));
  // Aperiodic fracture patches affect light only. The undisturbed survey
  // normal drives rock and canopy coverage. Snow depends on elevation alone.
  let bend=noise3(p*.009)-.5;
  let edge=vec2f(noise(v*vec2f(.048,.019)+bend*1.8),
                 noise(rotate(v,.81)*vec2f(.021,.064)-bend*1.4))-.5;
  let chisel=joint*edge.x+fault*edge.y;
  return normalize(n+(chisel-n*dot(n,chisel))*(.33*alpine*(1.-smoothstep(2.,15.,fp))));
}
fn night_rock(p:vec3f,n:vec3f,eye:vec3f)->vec3f{
 let rock=ridge_color(p,n);
 let snow=a217_snow_coverage(p.xz,p.y);
 let base=rock*vec3f(.011,.021,.043)*(.7+.3*n.y);
 if snow<=0. {return base;}
 let amount=sat(dot(n,MOON))*moon_strength()*snow;
 let facets=noise3(p*.021);
 let ice=pow(sat(dot(reflect(-eye,n),MOON)),49.)*smoothstep(.29,.77,facets);
 // Halfway between the ambient-only and the moonlit snow in linear light.
 let ambient=rock*vec3f(.012,.028,.064)*(.7+.3*n.y);
 let lit=base+vec3f(.57,.74,1.)*amount*(rock*(.048+.073*facets)+.23*ice);
 return mix(lit,ambient,.5*snow);
}
fn moon_water(r:vec3f,nv:f32)->vec3f{
 let fresnel=pow(1.-sat(nv),3.);
 let shine=sat(dot(r,MOON));
 let flash=(.033*pow(shine,88.)+.52*pow(shine,1470.))*moon_strength();
 return vec3f(.00036,.0011,.0023)+skyBase(r)*(.047+.16*fresnel)+vec3f(.62,.77,1.)*flash;
}
// Reuse the apron joints and aggregate on downtown hardscape.
fn slab_finish(p:vec2f,fp:f32)->f32{
 let slab=abs(fract(p*.25)-.5);
 let joint=1.-smoothstep(.003,.014+fp*.095,min(slab.x,slab.y));
 return .728+.15*noise(p*1.32)-.17*joint*(1.-smoothstep(.4,2.,fp));
}
fn city_floor(base:vec3f,p:vec3f,fp:f32)->vec3f{
 if p.x<512.||p.x>4550.||p.z< -5600.||p.z> -510.||p.y<1. {return base;}
 let grid=(p.xz+vec2f(2048.,7168.))/64.;
 let cell=vec2u(grid);
 let sub=vec2u(fract(grid)*6.);
 let bit=sub.x+6u*sub.y;
 let flags=blocks[arrayLength(&blocks)-16384u+cell.x+128u*cell.y].zw;
 if (u32(select(flags.x,flags.y,bit>=18u)) & (1u<<(bit%18u)))==0u{return base;}
 return vec3f(.29,.28,.26)*slab_finish(p.xz,fp);
}
// Both the permanent survey and the streaming tiles use the same paving.
// No dependency on residency of a nearby tile, including in the mirror.
fn steady_hills(s:Surface,footprint:f32)->vec4f{
 let n=normalize(s.n);let p=s.local;
 let q=p.xz-g.pavement[0].xy;
 let airport=abs(q.x+150.)<710. && abs(q.y)<2210. && p.y>20.;

 if at_night(){
    if airport || all(abs(p.xz-vec2f(2496.,-3072.))<vec2f(2048.,2560.)) {return tonemap(fog(night_scene(s,p,n,footprint),s.p));}
    return tonemap(fog(night_rock(p,n,normalize(g.eye.xyz-s.p)),s.p));
 }
 var rock=city_floor(ridge_color(p,n),p,footprint);
 if airport {rock=runway(rock,q,.5,length(s.p-g.eye.xyz),footprint);}
 // No direct sun (twilight): no direct term, no cloud shadow projected
 // along a below-horizon sun. The sky fill below is unchanged.
 let nosun=no_direct_sun();
 var direct=0.;
 var cloud=1.;
 if !nosun {
    direct=sat(dot(n,g.sun.xyz))*(1.-.97*s.paint.w);
    cloud=1.-.52*smoothstep(.42,.72,noise((p.xz+g.sun.xz*(2600.-p.y)/max(.02,g.sun.y))*.0005));
 }
 let dusk=twilight();
 let lit=rock*(1.-s.paint.w*.2)*(sunColor()*(direct*(1.19+.64*dusk)*cloud)+late_fill()*vec3f(.184,.225,.266)*(.67+.33*n.y)*(1.-dusk*select(.51-.31*direct,.24,nosun)));
 return tonemap(fog(lit,s.p));
}
fn hills(s:Surface)->vec4f{return steady_hills(s,max(.01,length(fwidth(s.local))));}
@fragment fn ridge_fs(s:Surface)->@location(0) vec4f{return hills(s);}
@fragment fn mirror_ridge_fs(s:Surface)->@location(0) vec4f{if s.local.y<0.{discard;}return hills(s);}
// Direct sun and reflected skylight have different visibility. Keep a dim
// sky in the umbra and soften the transition across the penumbra.
fn water_light(exposure:f32)->f32{
 return mix(.18,1.,smoothstep(.045,.83,exposure));
}
fn water_shadow(p:vec3f)->f32{
 // A below-horizon sun would march every ray into the terrain.
 if no_direct_sun() {return 0.;}
 if !period_has(PERIOD_SUNSET_RIDGES) || g.optics.x>=0. {return ridge_eclipse(p);}
 // Economy has no scene rays. A few height samples at water vertices
 // approximate the silhouette of the mountains.
 var shade=0.;
 var t=36.;
 for(var i=0;i<8;i++){
    let q=p+g.sun.xyz*t;
    if any(abs(q.xz)>vec2f(24574.)){break;}
    let width=2.+.022*t;
    shade=max(shade,smoothstep(-width,width,bed(q.xz)-q.y-1.55));
    t*=2.12;
 }
 return shade;
}
// Short crests cross the depth contours toward dry land. Keep the carrier
// phase in world space so foam and the nearby spray break together.
fn wash_phase(xz:vec2f,t:f32,lake:f32)->f32{
 return t*mix(.294,.412,lake)+noise(xz*.038)*.81+noise(xz*.115)*.24;
}
fn shore_wash(xz:vec2f,depth:f32,dist:f32,lake:f32,grain:f32)->f32{
 let d=max(0.,depth)*mix(1.,1.85,lake);
 let reach=1.-smoothstep(1.5,7.6,d);
 let fine=1.-smoothstep(95.,530.,dist);
 let crest=wash_phase(xz,g.eye.w,lake)+d*.367;
 let lace=noise(xz*.38+vec2f(.21,-.32)*g.eye.w);
 let lip=abs(fract(crest+.21*(lace-.5)+.08*(grain-.5))-.5);
 let head=1.-smoothstep(.03,.15,lip);
 let back=1.-smoothstep(.09,.36,lip);
 let speckle=noise(xz*1.96+vec2f(.56,-.64)*g.eye.w);
 let streak=smoothstep(.33,.68,.43*lace+.32*grain+.25*speckle);
 let churn=(1.-smoothstep(.20,1.75,d))*(.09+.40*streak)*(.43+.57*lace);
 // Filter small crests into irregular patches instead of flickering lines.
 return sat((churn+reach*mix(.25*streak,head*(.18+.88*streak)+back*streak*.48,fine))*
     (1.-smoothstep(810.,1960.,dist))*mix(1.,.92,lake));
}
fn surface_swell(xz:vec2f)->vec3f{
 return swell(xz,g.eye.w)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));
}
@vertex fn settlement_vs(input:Survey)->Surface{return place(unpack_survey(input));}
@vertex fn land_vs(v:MeshIn)->Surface{
 let p=v.p-g.origin.xyz;
 let payload=vec4f(terrain_irradiance(v.p,v.n),grove_occlusion(v.c,v.p));
 return Surface(g.vp*vec4f(p,1.),p,v.n,payload,v.p,0.,vec2f(0.));
}
fn place(v:MeshIn)->Surface{
 var world=v.p;var normal=v.n;
 if v.part==4. && v.c.w==2. {
    // A bounded projected footprint keeps the lamps legible on approach.
    let q=v.p.xz-g.pavement[0].xy;
    let axis=select(-g.parallel_field.x,0.,q.x>-.5*g.parallel_field.x);
    let center=vec3f(g.pavement[0].x+axis+round(q.x-axis),25.535,v.p.z);
    let radius=clamp(length(center-g.eye.xyz-g.origin.xyz)*select(.00195,.00255,at_night()),1.,select(10.,4.5,at_night()));
    world+=vec3f((v.p.xy-center.xy)*(radius-1.),0.);
 }
 if v.part==88.{
    // Wind flexes the suspension. Chainage and lane are quantised so
    // every panel of a car follows one rigid lateral displacement.
    let along=dot(world.xz-vec2f(-7968.,5088.),vec2f(-.36,.9329523));
    let phase=round(along/32.)*.76;
    let sway=sin(g.eye.w*1.62+phase)*(.026+.012*g.climate.x);
    world+=vec3f(.9329523,0.,.36)*sway;
 }else if v.part==87.{
    let q=vec2f(-7936.+(v.c.w-2.5)*4.8,4905.2);
    let roll=.046*sin(g.eye.w*1.86+v.c.w*1.73);
    let a=rotate(world.xy-vec2f(q.x,738.),roll);
    let bob=.076*sin(g.eye.w*1.25+1.51*v.c.w);
    world=vec3f(a+vec2f(q.x,738.+bob),world.z);
    normal=vec3f(rotate(v.n.xy,roll),v.n.z);
 }else if v.part>=70.&&v.part<84.{
   let bits=u32(v.c.w);
   let delta=(vec2f(f32(bits&4095u),f32(bits>>12u))-2048.)/16.;
   let centre=round(v.p.xz*16.)/16.-delta;
   let reach=length(centre-g.origin.xz-g.eye.xz);
   if reach<1008.{
     let wave=surface_swell(centre)*(1.-smoothstep(690.,1008.,reach));
     let strength=select(.76,.39,v.part>=79.);
     world.y+=strength*(wave.x+dot(wave.yz,delta)*.22);
   }
 }else if v.part>9.5&&v.part<58.{
   let k=i32(v.part)-10;
   let park=k/16;let i=f32((k%16)/4);let j=f32(k%4);
   var farm=vec4f(-855.,8490.,-448.,-475.);
   if park==1{farm=vec4f(1820.,9360.,421.,453.);}
   if park==2{farm=vec4f(-2690.,5280.,457.,480.);}
   let centre=farm.xy+vec2f(i*farm.z+j*31.,j*farm.w-i*79.);
   let a=hash(v.part)*6.28+g.eye.w*(.77+.11*hash(v.part+.3));
   let pos=vec3f(rotate(v.p.xy,a),v.p.z)+vec3f(0.,128.,8.31);
   let xz=rotate(pos.xz,-.486)+centre;
   world=vec3f(xz.x,pos.y,xz.y);
   let n=vec3f(rotate(v.n.xy,a),v.n.z);let nn=rotate(n.xz,-.486);
   normal=vec3f(nn.x,n.y,nn.y);
 }else if v.part==6.{
   world.y+=surface_swell(round(v.p.xz/10.)*10.).x*.5;
 }
 let payload=v.c;
 let p=world-g.origin.xyz;
 // Preserve small derivatives on building faces even when a sightseeing
 // camera is several kilometres from the aircraft and world origin.
 let local=select(world,p-g.eye.xyz,v.part==3.5);
 // Twilight and night: no baked or traced solar occlusion on water and rock.
 var ridge=0.;
 if !no_direct_sun() {
    if v.part==7. {
       if v.c.w<=-1. {ridge=-1.-v.c.w;}
       else {ridge=water_shadow(world);}
    }
    else if v.part==86. || v.part==89. {ridge=ridge_eclipse(world);}
 }
 return Surface(g.vp*vec4f(p,1.),p,normal,payload,local,v.part,vec2f(ridge,0.));
}
// Identical footprint to sky_world::pavement. Keep threshold numerals clear.
fn runway(c:vec3f,q:vec2f,grit:f32,dist:f32,fp:f32)->vec3f{
 let cs=g.parallel_field;
 let field=g.pavement[0];let taxi=g.pavement[1];let crossway=g.pavement[2];
 let p=vec2f(min(abs(q.x),abs(q.x+cs.x)),abs(q.y));
 if p.x>550.||p.y>2180.{return c;}
 let inner=abs(q.x+.5*cs.x)<.5*cs.x;
 let dz=min(min(min(abs(p.y-crossway.x),abs(p.y-crossway.y)),p.y),min(abs(p.y-cs.y),abs(p.y-cs.z)));
 let dx=abs(p.x-taxi.x);
 let link=inner||abs(p.y-crossway.x)<cs.w||abs(p.y-crossway.y)<cs.w||(q.x< -cs.x&&abs(p.y-cs.z)<cs.w);
 let side=min(dx,max(p.x-field.z+taxi.y,0.));
 let fillet=length(max(vec2f(0.),cs.ww-vec2f(side,dz)));
 let diagonal=abs(p.y-920.-1.75*(p.x-field.z))*.49614;
 let endCap=length(max(vec2f(0.),vec2f(p.x-taxi.x,p.y-cs.y)))<taxi.y;
 let taxiway=p.x<=cs.x*.5&&p.y<=cs.y+taxi.y&&((dx<taxi.y&&endCap)||((p.x<=taxi.x||link)&&fillet>cs.w-taxi.y)||(p.x<taxi.x&&diagonal<taxi.y));
 if !taxiway && (p.x>=field.z||p.y>=field.w){
   // Reserve turf exclusively for the strips inside the taxi network.
   if p.y<cs.y && p.x>field.z && p.x<taxi.x {
      return vec3f(.089,.108,.046)*(.8+.042*sin(q.x*.32)+.16*noise(q*.028)+.1*grit);
   }
   let u=q.x+150.;
   let rim=select(572.-clamp((p.y-1220.)*.82,0.,185.),573.-clamp((p.y-1335.)*1.2,0.,208.),u>0.);
   let bank=min(min(rim-abs(u),1792.-p.y),(2050.-abs(u)-p.y)*.7071);
   let cell=vec2f(7.,9.);
   let uv=q/cell;
   let seam=abs(fract(uv+.5)-.5)*cell;
   let joint=curb_line(min(seam.x,seam.y),.044,fp);
   let weather=.775+.14*noise(floor(uv))+.19*grit+.095*noise(q*.037);
   let slab=vec3f(.341,.328,.302)*(weather-.19*joint);
   let asphalt=vec3f(.104,.117,.127)*weather;
   let edge=vec3f(.159,.154,.142)*(.56+.58*noise(floor(q*vec2f(.37,.46)))+.21*grit);
   if bank<2. {return mix(edge,slab,curb_line(bank,.86,fp));}
   let service=abs(bank-18.);
   let parallelRoad=abs(abs(u)-337.);
   let lane=min(service,select(1000.,parallelRoad,p.y<1460.));
   let grid=abs(fract((q.y+29.)/145.+.5)-.5)*145.;
   let linkRoad=select(100.,grid,abs(u)>337.&&p.y<1450.);
   let road=min(lane,linkRoad);
   let white=curb_line(road-5.45,.22,fp);
   let dash=curb_line(road,.23,fp)*select(0.,1.,fract((q.x+q.y)/10.)<.54);
   let servicePaint=mix(asphalt,vec3f(.78,.756,.655),max(white,dash));
   let gate=curb_line(dz,.36,fp)*select(0.,1.,link&&p.x<193.);
   let pad=mix(slab,vec3f(.88,.49,.06),gate);
   let strip=mix(pad,slab*.64,smoothstep(310.,319.,abs(u)));
   let endZone=select(0.,1.,p.y>1620.&&p.x<47.);
   let chevron=curb_line(abs(fract((p.y-.52*p.x)/29.)-.5)*29.,.75,fp);
   let blast=mix(asphalt,vec3f(.87,.55,.07),chevron);
   return mix(servicePaint,mix(strip,blast,endZone),smoothstep(6.,6.9,road));
 }
 // Joint cuts, aggregate and rubber are band limited to one pixel.
 let near=1.-smoothstep(.18,1.35,fp);
 let slabs=vec2f(q.x/5.4,(q.y+7.)/9.);
 let stitch=abs(fract(slabs+.5)-.5)*vec2f(5.4,9.);
 let aa=max(.012,fp*.48);
 let gap=1.-smoothstep(.015,.027+aa,min(stitch.x,stitch.y));
 let wear=noise(floor(slabs)+vec2f(42.,136.));
 let grit2=noise(q*21.);
 let grain=mix(.5,grit2,1.-smoothstep(.024,.092,fp));
 let aggregate=.926+.085*wear+.036*noise(q*.177);
 var asphalt=vec3f(.154,.16,.166)*aggregate*(1.-gap*.317*near);
 asphalt*=.76+.29*grit+.19*grain;
 let crack=noise(vec2f(q.x*.54+noise(q*.455),q.y*.014));
 asphalt*=1.-.17*near*smoothstep(.696,.82,crack);
 var color=c;
 if p.x<field.z&&p.y<field.w {
   color=asphalt;
   if p.x>41.||p.y>1580.{color*=1.28;}
   let lane=fract((q.y+5.)/47.)<.57&&p.y<1474.;
   let bars=p.y>1550.&&p.y<1599.&&p.x<37.&&fract(p.x*.19)>.29;
   let mark=p.y>1230.&&p.y<1283.&&abs(p.x-18.)<4.;
   let shortmark=abs(p.x-22.)<4.&&abs(p.y-1410.)<9.;
   let wheels=exp(-.17*sq(p.x-3.7))*(1.-smoothstep(0.,600.,abs(p.y-970.)));
   let track=abs(p.x-3.61+noise(q*.02)*.59);
   let rubber=1.-smoothstep(.18,.5+aa,track);
   let line=1.-smoothstep(.018,.034+aa,abs(track-.43));
   let strip=noise(vec2f(p.x*14.,q.y*.15));
   color*=1.-.3*wheels-(.095+.22*wheels)*(rubber+.74*line)*(.42+strip)*near;
   let centerlight=length(vec2f(p.x-.98,abs(fract(q.y/15.)-.5)*15.));
   color=mix(color,vec3f(.88,.805,.533),near*(1.-smoothstep(.062,.13+aa,centerlight)));
   // Lead-off arcs tangent to the runway and the perpendicular links.
   let lead=abs(length(vec2f(47.-p.x,47.-dz))-47.);
   let fastLead=abs(p.y-920.-1.75*(p.x-field.z))*.49614;
   if p.x>2. {color=mix(color,vec3f(.91,.56,.063),curb_line(fastLead,.28,fp));}
   if dz<47. && p.x>1. && p.y<cs.y {
     color=mix(color,vec3f(.91,.56,.063),curb_line(lead,.28,fp));
   }
   let threshold=abs(p.y-1601.)<1.55 && p.x<38.;
   // Read from either approach, east is 18L / 36R.
   let rx=select(q.x+cs.x,q.x,q.x> -.5*cs.x)*sign(q.y);
   let left=(q.x> -.5*cs.x)!=(q.y>0.);
   let dy=1510.-p.y;
   var ident=0.;
   if abs(dy)<32.&&p.x<22.{
     let tens=select(1u,3u,q.y>0.);
     let ones=select(8u,6u,q.y>0.);
     ident=max(digit(vec2f((rx+8.)/18.,dy/22.),tens),digit(vec2f((rx-8.)/18.,dy/22.),ones));
     let letter=vec2f(rx,dy-23.);
     let l=(abs(letter.x+4.)<1.4&&abs(letter.y)<7.)||(abs(letter.y+6.)<1.35&&abs(letter.x)<5.);
     let r=(abs(letter.x+4.)<1.4&&abs(letter.y)<7.)||(abs(letter.x)<5.&&(abs(letter.y)<1.1||abs(letter.y-6.)<1.1))||(abs(letter.x-4.)<1.35&&letter.y>0.&&letter.y<6.)||(letter.y<0.&&letter.y> -7.&&abs(letter.x+.7*letter.y)<1.6);
     if select(r,l,left){ident=1.;}
   }
   let bars_aa=select(select(0.,1.,bars),.67,fp>3.2&&p.y>1550.&&p.y<1599.&&p.x<37.);
   let edge=max(curb_line(p.x-38.,.71,fp),select(0.,curb_line(p.x,.84,fp),lane));
   color=mix(color,vec3f(.94,.912,.842),.94*max(max(edge,ident),max(bars_aa,select(0.,1.,threshold||mark||shortmark))));
 }else{
    color=vec3f(.345,.323,.289)*aggregate*(.79+.26*grit+.14*grain-.21*gap*near);
    let curve=select(100.,abs(length(cs.ww-vec2f(dx,dz))-cs.w),dx<=cs.w&&dz<=cs.w&&(p.x<taxi.x||link)&&p.y<cs.y);
    let through=select(100.,dz,p.x<=taxi.x||link);
    let fast=select(100.,diagonal,p.x<=taxi.x);
    let center=min(min(through,fast),min(curve,dx));
    let stop=abs(p.x-73.)<2.2&&dz<14.&&fract(p.x*.61)>.51;
    let stripe=curb_line(center,.35,fp);
    color*=.8+.2*smoothstep(.4,5.,center);
    color=mix(color,vec3f(.89,.754,.51),curb_line(dx-15.,.19,fp)*smoothstep(29.,36.,dz)*smoothstep(18.,23.,fast));
    color=mix(color,vec3f(.98,.566,.026),max(stripe,select(0.,1.,stop)));
 }
 return color;
}
// Solid ground and structures never use discard. Only the reflection
// pass clips underwater surfaces. Only tree cards need alpha testing.
@fragment fn mirror_land_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. || (g.optics.x>.5 && s.part>=91.) {discard;}
    return landscape(s);
}
@fragment fn land_fs(s:Surface)->@location(0) vec4f{return landscape(s);}
// Use the mesh material ids so roofs and opaque masonry stay dark.
// Occupancy is stable under camera motion. Each suite shares a lamp colour.
// A separate integer hash thins occupied rooms without changing their
// lamp colour or intensity. No frame counter or screen coordinates.
fn occupied_room(cell:vec2f,group:vec2f)->bool {
 let id=bitcast<vec2u>(vec2i(cell));
 let block=bitcast<vec2u>(vec2i(group));
 var seed=(id.x*0x9e3779b9u)^(id.y*0x85ebca6bu)^(block.x*0xc2b2ae35u)^(block.y*0x27d4eb2fu);
 seed=(seed^(seed>>16u))*0x7feb352du;
 seed=(seed^(seed>>15u))*0x846ca68bu;
 return (seed^(seed>>16u))<0x66666666u;
}
fn room_light(p:vec3f,n:vec3f,fp:f32,glass:bool,terminal:bool,ordinary:bool)->vec3f {
 let u=dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.0001)));
 let uv=vec2f(u,p.y)/vec2f(3.04,3.48);
 let group=floor(uv*vec2f(.333,1.))+floor(p.xz*.012);
 if ordinary && !occupied_room(floor(uv),group) {return vec3f(0.);}
 let suite=noise(group+1.71);
 let lamp=noise(floor(uv)+vec2f(81.,41.));
 let lit=smoothstep(.51,.76,.61*lamp+.39*suite);
 let shade=mix(vec3f(1.,.438,.129),vec3f(.55,.745,1.),smoothstep(.62,.86,suite));
 let frames=abs(fract(uv)-.5);
 let aperture=select(select(vec2f(.244,.25),vec2f(.431,.362),glass),vec2f(.32,.246),terminal);
 let aa=clamp(.16*fp,.01,.45);
 let edge=1.-smoothstep(aperture-aa,aperture+aa,frames);
 let mask=mix(edge.x*edge.y,4.*aperture.x*aperture.y,smoothstep(.82,3.9,fp));
 let power=select(lit*mix(1.88,.63,smoothstep(.71,3.4,fp)),.116+.40*lamp,terminal);
 return shade*power*mask*(1.-.56*sat(fp*.19));
}
fn field_light(q:vec2f,fp:f32)->vec3f {
 let z=abs(q.y);
 let x=min(abs(q.x),abs(q.x+g.parallel_field.x));
 let pitch=abs(fract(q.y/30.+.5)-.5)*30.;
 let r=clamp(fp*.52,.60,4.1);
 let d=vec3f(x,x-g.pavement[0].z+2.,x-g.pavement[1].x+g.pavement[1].y-.5);
 let dots=exp2(-(d*d+pitch*pitch)/(r*r))*min(1.24,.84/r);
 let end=exp2(-sq((z-1601.)/r))*select(0.,.64,x<46.);
 let runway=dots.x*.56+dots.y;
 var c=mix(vec3f(.87,.91,1.),vec3f(1.,.44,.085),smoothstep(1100.,1510.,z))*runway;
 c+=vec3f(.022,.235,1.)*dots.z+vec3f(.047,1.,.55)*end;
 let apron=smoothstep(162.,238.,x)*(1.-smoothstep(380.,540.,x));
 return (c+vec3f(.007,.004,.0018)*apron)*(1.-smoothstep(1620.,1650.,z));
}
// Airport ground only. The solar shadow can fall metres away at dusk.
// Sky occlusion stays at the actual wheels and fades with strut clearance.
// Coordinates are aircraft-relative in both the main view and its mirror.
fn gear_contact(local:vec3f)->f32{
 if g.canopy_origin.z>.5 || g.flap.w>.5 || g.controls.w<.9 || g.power.w>=9.
    || local.y>=0. || dot(local,local)>196. {return 1.;}
 let body=transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz))*local;
 let d=body.xz/vec2f(2.65,7.5);
 let belly=.24*sq(1.-sat(dot(d,d)))*(1.-smoothstep(1.8,5.8,-body.y));
 var tire=0.;
 for(var i=0u;i<3u;i++){
    // Same pivots, stroke, wheel radii and nose extension as articulate().
    let nose=i==0u;
    let hub=vec3f(select(select(2.17,-2.17,i==1u),0.,nose),
        select(-1.60,-1.80,nose)+g.gear[i],select(1.02,-5.13,nose));
    let dz=local-(g.body*vec4f(hub,0.)).xyz;
    let gap=-dz.y-select(.40,.30,nose);
    let offset=body.xz-hub.xz;
    let falloff=(1.-smoothstep(.015,.46,gap))*(1.-smoothstep(-.12,0.,dz.y));
    let q=offset/vec2f(.56,.76);
    tire=max(tire,.68*sq(1.-sat(dot(q,q)))*falloff);
 }
 return 1.-smoothstep(.90,.995,g.controls.w)*(belly+(1.-belly)*tire);
}
fn night_scene(s:Surface,p:vec3f,n:vec3f,fp:f32)->vec3f{
 let k=round(s.paint.w);
 let up=sat(n.y);
 let q=p.xz-g.pavement[0].xy;
 let airport=abs(q.x+150.)<584. && abs(q.y)<1792.;
 let ambient=vec3f(.022,.046,.104)*(.54+.46*up);
 let city=city_halo(p.xz);
 let warm=vec3f(.137,.057,.014)*city;
 var c=s.paint.rgb;
 if s.part<.5{
   if p.y>SNOW_START {return night_rock(p,n,normalize(g.eye.xyz-s.p));}
   let ground=ridge_color(p,n);
   if airport && p.y>20. {return runway(ground,q,.5,0.,fp)*ambient*.60*gear_contact(s.p)+field_light(q,fp);}
   return city_floor(ground,p,fp)*(ambient+warm*.25);
 }
 if s.part==3.5 && k==51. {return vec3f(.004,.103,.139)*(.88+.44*noise(p.xz*.53+g.eye.w*.28));}
 if s.part==3.5 && k==52. {return vec3f(.132,.44,.53)*(.75+.58*noise(p.xz+p.y-g.eye.w*3.));}
 if s.part==4. && k==2. {
    let end=abs(q.y)-g.pavement[0].w;
    let chase=fract(g.eye.w*1.7+end/420.);
    let flash=select(0.,1.-smoothstep(.045,.16,abs(chase-.5)),end>450.);
    let incoming=smoothstep(0.,.4,normalize(g.eye.xyz-s.p).z*sign(q.y));
    return c*(.038+incoming*(.96+3.5*flash));
 }
 if s.part==4. || (s.part==3.5 && k==47.) || (s.part>=90. && k==4.) {return select(4.6,1.12,airport)*c;}
 if s.part==7. || (s.part==3.5 && k==31.) {
   let eye=normalize(g.eye.xyz-s.p);
   let ripple=gradient((p.xz+marine_drift()*.06)/470.)*.048;
   let normal=normalize(select(-n,n,n.y>=0.)+vec3f(ripple.x,0.,ripple.y));
   let ray=reflect(-eye,normal);
   let nv=sat(dot(eye,normal));
   let moon=moon_water(ray,nv);
   let range=length(s.p-g.eye.xyz);
   // Keep the far water and the mirror pass cheap. Near banks reuse the
   // actual building volumes, window occupancy and street-lamp grid.
   if g.optics.x<.5 || g.origin.w>.5 || range>=2200. || ray.y<=0. {return moon;}
   let strength=(.14+.68*pow(1.-nv,3.))*(1.-smoothstep(1200.,2200.,range));
   let hit=city_ray(p+vec3f(0.,.05,0.),ray,850.);
   if hit.d>=850. {return moon+street_lux(p,normal)*strength*.23;}
   let q=p+ray*hit.d;
   let lit=room_light(q,hit.face,max(fp,hit.d*.002),false,false,true);
   let glow=street_lux(q,hit.face)+lit*select(0.,.68,hit.color.w>=0. && abs(hit.face.y)<.5);
   return mix(moon,moon*.28+glow,strength*(1.-smoothstep(550.,850.,hit.d)));
 }
 if s.part==3.5 {
   if k>=24. && k<=28. {
     let avenue=k==24. || (k==27. && c.z>=4.5) || (k==28. && c.z>14.5);
     let riverwalk=k==27. && abs(c.z-8.5)<.01;
     let pitch=select(select(93.,31.,avenue),62.,riverwalk);
     let dx=abs(fract(s.paint.x/pitch+select(.5,0.,riverwalk))-.5)*pitch;
     let dy=select(abs(s.paint.y)-s.paint.z*.43,s.paint.y+3.39,riverwalk);
     let pool=exp2(-.023*(dx*dx+dy*dy));
     let pavement=district_road(k,c,p,fp);
     return pavement*ambient*.3+street_lux(p,n)*.63+vec3f(.94,.387,.104)*(.003+.046*pool)*(.68+min(c.z,18.)*.021);
   }
   if airport && (k==48. || k==46.) {
     let bay=noise(p.xz*.058);
     return c*ambient*.54+vec3f(.019,.009,.003)*bay*bay;
   }
 }
 // Night-only receivers. The court lattice is the same one used to
 // place the four 8 m luminaires per cell in sports150.tennis.
 if s.part==3.5 && k>=61. && k<=65. {
    if k==63. {return vec3f(.36,.208,.102)+.08*c;}
    if k==64. {
       let edge=abs(p.x-1917.);
       let aisle=exp2(-.004*sq(edge-24.))*(1.-smoothstep(-2040.,-2010.,p.z));
       return c*(vec3f(.021,.037,.071)*(.5+.7*up)+vec3f(.14,.078,.032)*aisle);
    }
    if k==62. || k==65. {
       let q0=p.xz-vec2f(1625.,-3720.);
       let row=clamp(round((q0.y*29.-4.4*q0.x)/1364.8),0.,3.);
       let col=clamp(round((q0.x+7.*row)/29.),0.,1.);
       let local=q0-vec2f(29.*col-7.*row,46.*row+4.4*col);
       let d=abs(vec2f(dot(local,vec2f(.988,.1544)),dot(local,vec2f(-.1544,.988))));
       let spill=exp2(-.008*sq(d.x-6.)-.007*sq(d.y-9.));
       let edge=1.-smoothstep(16.,28.,max(d.x,d.y));
       let lux=vec3f(.36,.391,.416)*(.10+.9*spill)*edge;
       return c*(lux+ambient*.12)+lamp_irradiance(p,n,false)*c;
    }
    // The grazing beams are strongest on the cornice, then fall off on
    // the upper rings of the drum. Keep the copper ribs in shadow.
    let theta=atan2(p.x-1484.,p.z+2975.);
    let graze=(.12+.16*(1.-up)+.19*sq(sin(theta*12.)))
              *(1.-.83*smoothstep(52.,83.,p.y));
    return c*graze*vec3f(1.,.812,.60);
 }
 let glass=s.part==3.5 && (k==32. || k==37. || k==49. || k==59.);
 let block=s.part==3.5 && ((k>=1. && k<=5.) || (k>=54. && k<=58.));
 let terminal=s.part==8. && airport;
 var lit=ambient+warm*(.5+.42*(1.-up))*(1.-smoothstep(45.,209.,p.y));
 if airport {
    // Separate cool skylight from low, warm downlights at the gate stands.
    // The roof and tank tops are above the luminaires.
    // Stand floodlights follow the finite GATES and BAYS rows in fleet.rs.
    let east=q.x>0.;
    let row=select(5517.,select(4910.,7040.,p.z>6200.),east);
    let last=select(4.,5.,east && p.z>6200.);
    let dz=p.z-(row+64.*clamp(round((p.z-row)/64.),0.,last));
    let dx=p.x-select(602.,1357.,east);
    let pool=exp2(-.0016*dx*dx-.0031*dz*dz)*(1.-smoothstep(2.,10.,p.y-24.));
    var sky=ambient*.64;
    if s.part==1. && n.y>.9 { sky*=gear_contact(s.p); }
    lit=sky+vec3f(.017,.012,.007)+vec3f(.127,.076,.033)*pool;
 }
 if !airport && (s.part==3.5 || s.part==1.) {
   let wall=abs(n.y)<.7 && !glass;
   let masonry=wall && (block || s.part==1. || (k>=38. && k<=41.));
   lit=vec3f(.0004,.00066,.0011)+lamp_irradiance(p,n,masonry)*select(1.,1.78,wall);
 }
 if abs(n.y)<.67 && (glass||block||terminal||s.part==1.) {
    if s.part==3.5 && k>=54. && k<=59. {
       return kovik_rooms(k,p,n,fp)+c*(.64*lit+.14*ambient);
    }
    let ordinary=s.part==1. || (s.part==3.5 && (k==49. || s.paint.w-k>.125));
    return room_light(p,n,fp,glass||terminal,terminal,ordinary)*select(1.,.39,airport)+c*lit*.64;
 }
 return c*lit*(1.-.32*s.occlusion.y);
}
fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);let dist=length(s.p-g.eye.xyz);
 // Two-sided survey faces have a stable tangent for the window grid.
 if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}
 let footprint=max(.01,length(fwidth(s.local)));
 let base=s.part<.5;
 if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}
 let runway_q=p.xz-g.pavement[0].xy;
 let airport=abs(runway_q.x+150.)<710.&&abs(runway_q.y)<2210.;
 if base&&dist>=5180.&&!airport{return steady_hills(s,footprint);}
 // Twilight: no solar shadow rays or shadow maps. Every receiver takes the
 // uniform umbra state (vis 0), so sky fill, contact darkening and
 // reflections remain while the direct and cast-shadow terms vanish.
 let nosun=no_direct_sun();
 var vis=0.;
 var jet=1.;
 let landing=airport && (base || (s.part==1. && n.y>.9)) && g.flap.w<.5 && g.controls.w>.90 && g.power.w<12.;
 if !nosun {
    let plane=flight_sun(s.p);
    if landing {jet=plane;}
    vis=select(plane,1.,landing)*crown_sun(p,dist);
    if base || s.part==1. || s.part==7. || s.part==86. || s.part==89. || s.part==90. || s.part==3. {vis*=detail_sun(p,dist);}
    if g.optics.x<.5 {
       vis*=district_shadow(s.p);
    }else if g.origin.w<.5 {
       vis*=town_sun(p,dist);
    }
    if s.part==7. || s.part==86. || s.part==89. {vis*=1.-.97*s.occlusion.x;}
    if architectural_surface(s.part) && vis>.04 && dot(n,g.sun.xyz)>.0 {
      vis*=1.-.97*ridge_eclipse(p);
    }
 }
 var c=s.paint.rgb;
 let shade=fbm(p.xz*.00073);
 let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);
 if s.part==7.{
    let a=packet(p.xz,g.eye.w,vec4f(.106,.069,.043,.026),vec4f(.198,.276,.236,.406),vec4f(-.144,-.118,-.279,.082),vec4f(3.24,1.36,4.91,.77));
    let flow=sat(s.paint.x);
    let rapid=flow*smoothstep(.06,.42,s.paint.y);
    // Integrate noise over two alternating bounded phases. A single
    // displacement proportional to absolute time stretches at river bends.
    let current=vec2f(cos(s.paint.z),sin(s.paint.z))*(2.4+5.8*rapid)*flow;
    let phase=fract(g.eye.w*.24);
    let advect=current*(phase-.5)*4.16667;
    let next=current*(fract(phase+.5)-.5)*4.16667;
    let weight=abs(phase*2.-1.);
    let stream=mix(noise((p.xz-advect)*.115),noise((p.xz-next)*.115),weight);
    let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+
              gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;
    let ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));
    let wind=select(1.,mix(1.62,1.,flow),period_has(PERIOD_STRONG_WAVES));
    let jitter=select(1.,(.52+.64*stream)*(1.-.80*smoothstep(300.,1800.,dist)),period_has(PERIOD_STRONG_WAVES));
    let slopes=vec3f(-a.y,0.,-a.z)*mix(.42,.85,flow)*jitter+vec3f(ripples.x,0.,ripples.y);
    let incoming=normalize(s.p-g.eye.xyz);
    // The high lake uses downward-facing vertices. Always orient the normal
    // before perturbing it, and prefilter subpixel wavelets in plan view.
    let water_n=normalize(select(-s.n,s.n,s.n.y>=0.)+slopes*wind*(1.-.64*smoothstep(.7,5.,footprint)));
    let mirror_ray=reflect(incoming,water_n);
    let depth=max(0.,p.y-bed(p.xz));
    let nv=sat(dot(-incoming,water_n));
    // Approximate the refracted return path and the downwelling light path.
    // Coefficients are artistic, in inverse metres. Sediment shortens the
    // clear path in rivers. Only the bottom term inherits the bed colour.
    let optical=depth*(1.+inverseSqrt(.44+.56*nv*nv));
    let sediment=smoothstep(.02,.45,flow);
    let transmission=exp(-optical*mix(vec3f(.33,.155,.147),vec3f(.64,.39,.44),sediment));
    let bottom=mix(vec3f(.172,.157,.118),vec3f(.113,.112,.085),sediment);
    let scatter=mix(vec3f(.009,.033,.046),vec3f(.015,.039,.038),sediment);
    let fill=mix(vec3f(1.),vec3f(.61,.48,.63),twilight());
    let floor=mix(scatter,bottom,transmission)*select(fill,vec3f(.70,.34,.62),period_has(PERIOD_LIT_WATER));
    let braid=mix(noise(p.xz*.087+.08*vec2f(a.y,a.z)),stream,flow);
    let riffles=rapid*mix(noise((p.xz-advect)*vec2f(.31,.135)),noise((p.xz-next)*vec2f(.31,.135)),weight)*smoothstep(.38,.74,braid);
    let whitewater=smoothstep(.55,.81,stream)*(.48+.52*noise(p.xz*.54+vec2f(a.x)));
    var foam=max((1.-smoothstep(.16,.91,depth))*smoothstep(.46,.81,braid)*(.34+.23*sin(a.x*4.+g.eye.w)),
                 riffles*whitewater*(.2+.56*(1.-smoothstep(1.,7.,depth))));
    let grazing=1.-nv;
    let fresnel=(.046+.83*pow(grazing,4.))*(1.-.58*rapid);
    var froth_color=vec3f(.62,.75,.76);
    if period_has(PERIOD_LIT_WATER) {froth_color=vec3f(.50,.36,.51);}
    if period_has(PERIOD_COAST_SPRAY) && flow<.95 && depth<4.2 && dist<1960. {
       foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
    }
    // Reflected sky and scene keep full strength without a solar umbra.
    let exposure=select(select(mix(.65,1.,sat(light*vis)),water_light(light*vis),period_has(PERIOD_LIT_WATER)),1.,nosun);
    let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);
    let shore=water_radiance(p,mirror_ray,dist)*exposure;
    let foot=abs(p.xz-vec2f(-7936.,4912.));
    let pier=min(max(foot.x-18.,foot.y-4.),max(foot.x-2.5,abs(p.z-4948.)-32.));
    let pitch=clamp(round((p.x+7936.)/4.8+2.5),0.,5.);
    let mooring=p.xz-vec2f(-7936.+4.8*(pitch-2.5),4905.2);
    let hull=length(mooring*vec2f(1.04,.41));
    let hull_ao=.44+.56*smoothstep(.32,1.39,hull+.42*a.x);
    let contact=(.64+.36*smoothstep(-1.,2.56,pier+.53*a.x))*hull_ao;
    let lake=mix(floor*(.95+.10*braid)*shade_lake,shore,fresnel)*contact;
    let rim=pow(sat(dot(mirror_ray,g.sun.xyz)),465.)*.93*select(1.,smoothstep(.04,.45,vis),period_has(PERIOD_LIT_WATER));
    var surface=mix(lake+rim*sunColor()*light*vis,froth_color*shade_lake,foam);
    if s.paint.w>.5 {
       // Vertical advection on falling water, outgoing breakers on the pool.
       let plunge=smoothstep(.52,2.5,s.paint.y)*smoothstep(.14,.7,flow);
       // Avoid multiplying interpolated directions by kilometre-scale positions.
       let east=p.x>7300.;
       let upper=p.z< -5700.;
       let pivot=select(select(select(vec2f(5637.,-4207.),vec2f(5071.,-7345.),upper),vec2f(9048.,-4722.),east),vec2f(3276.,-4989.),p.x<3500.);
       let lateral=select(select(select(vec2f(.985,.173),vec2f(.982,.189),upper),vec2f(.841,.541),east),vec2f(.90,.436),p.x<3500.);
       let crossflow=dot(p.xz-pivot,lateral)+1.6*noise3(p*.04+vec3f(0.,g.eye.w*.45,0.));
       let burst=sat(s.paint.w-1.);
       let seam=noise(vec2f(crossflow*.081,p.y*.009+g.eye.w*.23));
       let rope=noise(vec2f(crossflow*.32+seam,(p.y+31.*g.eye.w)*.042));
       let lace=noise(vec2f(crossflow*.77+.33*seam,(p.y+47.*g.eye.w)*.078));
       let strands=smoothstep(.22,.79,.42*seam+.38*rope+.20*lace);
       let aerated=mix(vec3f(.037,.144,.165),vec3f(.53,.67,.725),.07+.89*strands);
       let wash=smoothstep(.034,.29,s.paint.y)*flow;
       let breaking=smoothstep(.44,.82,stream+.18*(braid-.5)+.22*(lace-.5));
       surface=mix(surface,vec3f(.52,.68,.73)*shade_lake,wash*breaking*.57);
       let froth=smoothstep(.17,.81,burst*1.28+.49*(stream-.45))*smoothstep(.01,.16,burst);
       let spray=smoothstep(.22,.76,noise(p.xz*.16+g.eye.w*.83)+.44*(stream-.5));
       surface=mix(surface,vec3f(.57,.73,.77)*shade_lake,froth*(.51+.49*spray));
       surface=mix(surface,aerated*mix(.38,1.,light*vis),plunge);
    }
    if sunset() && s.paint.w>.5 {surface*=vec3f(1.03,.67,.84);}
    return tonemap(fog(surface,s.p));
 }else if s.part<.5 {
   // Within the solid runway the final colour is independent of the
   // underlying geology. Match the full shader's light and fine grit.
   if (all(abs(runway_q)<g.pavement[0].zw)) {
      c=runway(vec3f(0.),runway_q,noise(p.xz*.84),dist,footprint);
      if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}
      vis*=1.-.97*s.paint.w;
      return tonemap(fog(ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,gear_contact(s.p)),s.p));
   }
   // M03 terrain. Same equations and order as Build 210. Position-only
   // terms are sampled only where their blend weight is non-zero, since
   // mix(x,y,0) and x*mix(1,y,0) return x exactly. Derivatives (footprint,
   // district_normal) stay at the top of landscape in uniform control flow.
   var exposed=1.;
   var share=terra_none();
   let v=fbm((p.xz+vec2f(p.y*.21,p.y*.14))*.026);let rock=smoothstep(.196,.517,1.-n.y+.16*v);
   let coarse=fbm(p.xz*.0031);
   let fields=mix(vec3f(.067,.133,.047),vec3f(.36,.32,.137),coarse*coarse);
   c=mix(fields,vec3f(.013,.066,.042),smoothstep(.46,.66,v*.41+coarse*.59));
   c=mix(c,vec3f(.148,.136,.115)*(.53+v*.97),rock);

   c=mix(vec3f(.61,.467,.261)*(.79+.26*v),c,smoothstep(.55,5.8,p.y+2.*coarse));
   let rock_detail=fbm(vec2f(p.x*.031+p.z*.026,p.y*.064+sin(p.z*.004)*.66));
   let cliff=fbm(vec2f((p.z+p.x*.67)*.018,p.y*.009+coarse));
   c*=.4+v*.45+rock_detail*.27;
   // Strata only modulate exposed rock.
   if rock!=0. {
      let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));
      c*=mix(1.,.49+cliff*.52+strata*.44,rock);
   }
   let grove=(1.-smoothstep(.31,.58,1.-n.y))*smoothstep(15.,100.,p.y)*(1.-smoothstep(760.,1190.,p.y));
   let thicket=grove*smoothstep(.32,.65,coarse);
   if thicket!=0. {
      c=mix(c,vec3f(.013,.067,.034)*(.48+noise(p.xz*.25)*.91),thicket);
   }
   let gulley=fbm(vec2f((p.x*.75-p.z)*.0065+coarse*.82,(p.y+p.z*.26)*.019));
   var local=1.;
   if grove!=0. {
      let canopy=noise(p.xz*.134+coarse)+.39*noise(p.xz*.284);
      local=mix(1.,.32+.99*canopy,grove);
   }
   c*=local*(.75+.43*gulley)*(.88+.22*cliff);
   // Bedding planes and fractures only where the outcrop shows.
   let ledge=.84*rock*(1.-smoothstep(890.,1270.,p.y-400.*rock+(v-.5)*262.));
   if ledge!=0. {
      share.crag=crag_core(p);share.crag_ok=true;
      let outcrop=crag_finish(share.crag,footprint)*(.61+.57*gulley+.35*v);
      c=mix(c,outcrop,ledge);
   }
   c*=1.-.19*smoothstep(.42,.76,rock_detail)*rock;
   if p.y>SNOW_START {
      let cover=snow_coverage(p.xz,p.y);
      share.cover=cover;share.cover_ok=true;
      if cover!=0. {
         share.drifts=snow_drifts(p);share.flake=snow_flake(p);share.snow_ok=true;
         c=mix(c,snow_tint(p,n,v,share.drifts,share.flake),cover);
      }
      exposed=1.-cover;
   }
   if rock*exposed>.001 {
      n=normalize(mix(n,rock_face(p,n,footprint),rock*exposed));
   }
   vis*=1.-.97*s.paint.w;
   c*=1.-.2*s.paint.w;
   // Shore dunes, crushed rock, dark wet sand and cultivated meadows.
   // Noise is in [0,1] (RG8Unorm), so wetline>=p.y and the tide is exactly
   // zero from 2.48 m up. Salt only feeds the tide, beach and lake gravel.
   let ridgelet=noise(p.xz*.121);
   let lakeside=p.y>690.&&p.y<1292.;
   var salt=0.;
   if p.y<5.9 || lakeside {salt=noise(p.xz*.72);}
   if lakeside {
     let west=(p.x+6800.)*(p.x+6800.)+(p.z-4340.)*(p.z-4340.)<8317440.;
     let east=(p.x-8920.)*(p.x-8920.)+(p.z+7930.)*(p.z+7930.)<7182400.;
     if west||east{
       let h=p.y-select(1264.,738.,west);
       let rim=smoothstep(-1.,.3,h)*(1.-smoothstep(.75,6.8,h+ridgelet*2.))*.88;
       let gravel=mix(vec3f(.14,.127,.095),vec3f(.32,.285,.216),salt);
       c=mix(c,gravel*(.55+.45*smoothstep(.2,2.1,h)),rim);
     }
   }
   if p.y<5.9 {
     let wetline=p.y+.54*salt+.71*ridgelet;
     let tide=(1.-smoothstep(1.,2.48,wetline))*smoothstep(-2.5,.0,p.y);
     c*=1.-tide*.47;
     if dist<740. {
       let beach=1.-smoothstep(1.9,5.9,p.y);
       let dunes=rotate(p.xz,.61)*vec2f(.57,2.29);
       let dune=sin(dunes.y+4.07*ridgelet+noise(dunes*.077)*6.42);
       let flecks=noise(p.xz*7.25);
       let close=1.-smoothstep(.08,.41,footprint);
       let grain=(.28*(flecks-.5)-.33*smoothstep(.83,.97,flecks))*close;
       let line=.16*smoothstep(.66,.81,salt);
       c*=1.+beach*(.064*dune+grain+.14*(ridgelet-.5)-line)*(1.-smoothstep(430.,740.,dist));
       c+=vec3f(.004,.012,.02)*beach*tide;
     }
   }
   // World-locked turf, aggregate and exposed soil on the survey.
   let flats=smoothstep(.68,.95,n.y)*smoothstep(2.,8.,p.y)*(1.-smoothstep(670.,1010.,p.y));
   let sward=rotate(p.xz,.417);
   let yard=street_contact(p,dist);
   let lotMask=smoothstep(.87,.98,n.y)*smoothstep(1.3,3.5,p.y);
   let lawn=yard.z*lotMask*.93;
   var straw=0.;
   if flats!=0. || lawn!=0. {straw=noise(sward*.109+ridgelet*.24);}
   var mulch=0.;
   if flats!=0. || yard.y>0. {mulch=noise(sward*vec2f(.61,1.31));}
   if flats!=0. {
     let rake=noise(sward*vec2f(.064,.48)+gulley);
     let fieldWear=smoothstep(.43,.8,.41*coarse+.35*straw+.24*ridgelet);
     let turf=mix(vec3f(.041,.088,.034),vec3f(.252,.20,.091),fieldWear);
     c=mix(c,turf,.42*flats*(1.-.72*grove));
     c*=1.+flats*(.34*(straw-.5)+.23*(rake-.5)*(1.-smoothstep(.6,2.2,footprint))
                   +.24*(mulch-.5)*(1.-smoothstep(.18,.8,footprint)));
   }
   c=neighbourhood(c,p,footprint,n);
   if lawn!=0. {c=mix(c,vec3f(.029,.086,.024)*(.66+.72*straw),lawn);}
   // Concrete forecourts with expansion joints anchored in world space.
   if yard.y>0. {
     let slab=p.xz/3.6;
     let joint=abs(fract(slab)-.5)*3.6;
     let cut=(1.-smoothstep(.009,.024+footprint*.45,min(joint.x,joint.y)))*(1.-smoothstep(.05,.47,footprint));
     let cement=vec3f(.272,.264,.244)*(.73+.18*noise(floor(slab+.5))+.32*mulch-.29*cut);
     c=mix(c,cement,yard.y*lotMask);
   }
   c=city_floor(c,p,footprint)*yard.x;
   if sand_region(p) {c=sand_blend(c,p,n,noise(p.xz*.043),ridgelet);}
   // runway() returns c unchanged outside this rectangle; skip its grit.
   let field=vec2f(min(abs(runway_q.x),abs(runway_q.x+g.parallel_field.x)),abs(runway_q.y));
   if field.x<=550.&&field.y<=2180. {c=runway(c,runway_q,noise(p.xz*.84),dist,footprint);}
   if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}
   // Fade towards the same function as the 32 m ridge before a tile swap.
   // Do not erase the distant engineered runway during the approach.
   // The ridge has zero weight up to 3290 m; beyond, it reuses the
   // position-only crag core and snow terms sampled above.
   if dist>2170.&&!airport{
     let near=tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));
     let far=smoothstep(3290.,5180.,dist);
     if far==0. {return near;}
     return mix(near,steady_hills(s,footprint),far);
   }

 }else if s.part>=90.{
    let env=sky_from(p,reflect(normalize(s.p-g.eye.xyz),n));
    if s.paint.w==4.{return tonemap(fog(c*2.5,s.p));}
    if s.paint.w==3.{c=.42*c+.61*env;}
    if s.paint.w==2.{c=mix(c,env,.29);}
    // Glancing light on the paint and a thin anodized sheen for display craft.
    let glint=reflect(normalize(s.p-g.eye.xyz),n);
    let facing=1.-abs(dot(normalize(s.p-g.eye.xyz),n));
    let coat=pow(sat(dot(glint,g.sun.xyz)),93.)*.79*vis;
    c=mix(c,env,.037+.137*facing*facing*facing)+coat*sunColor();
    c*=.965+.062*noise(p.xz*3.7);
 }else if s.part==88.{
    let v=normalize(s.p-g.eye.xyz);
    let reflected_sky=sky_from(p,reflect(v,n));
    if c.b>c.r+.06 {
      let tint=.24+.53*pow(sat(1.-abs(dot(v,n))),4.);
      let band=1.-smoothstep(.06,.23,abs(fract((p.x+p.z)*.72)-.5));
      c=mix(c,reflected_sky,tint)*(.77+.24*band);
    }
    else {c+=.071*reflected_sky;}
 }else if s.part==87.{
    let rim=pow(1.-sat(abs(dot(normalize(s.p-g.eye.xyz),n))),3.);
    c+=.13*rim*horizon();
 }else if s.part==86.{
    let shelf=s.paint.w;
    let fault=noise3(p*.416+vec3f(shelf*5.));
    let fissure=noise3(p*vec3f(.95,3.,1.4)+fault);
    let grain=noise3(p*5.1);
    let moss=smoothstep(.63,.98,fissure+.25*sat(n.y))*smoothstep(.67,1.7,p.y);
    let waterline=surface_swell(p.xz).x*.36+.63+.32*noise(p.xz*.71);
    let damp=1.-smoothstep(waterline-.19,waterline+.55,p.y);
    let lichen=vec3f(.203,.227,.06)*(.56+.51*grain);
    let mica=.66+.38*fault+.35*(fissure-.5)+.17*grain;
    c=mix(c*mica,lichen,moss*.49);
    let spec=pow(sat(dot(reflect(normalize(s.p-g.eye.xyz),n),g.sun.xyz)),57.);
    c=mix(c,c*.54+vec3f(.01,.026,.026)+sunColor()*.37*spec*vis,damp);
 }else if s.part==85.{
    let line=vec2f(dot(p.xz,vec2f(.487,.81)),p.y);
    let wood=1.-smoothstep(.005,.028+footprint,abs(fract(line.y*6.)-.5));
    let grain=noise(vec2f(line.x*1.45,line.y*22.));
    let dry=noise(p.xz*.33);
    c*=.76+.26*dry+.22*grain-.23*wood*(1.-smoothstep(.021,.22,footprint));
    if n.y>.87&&p.x< -7800. {
        let boards=vec2f(p.x,p.z)*vec2f(.415,4.7);
        let gaps=abs(fract(boards)-.5);
        let slat=curb_line(gaps.y,.063,footprint*4.7);
        c*=.819+.30*noise(floor(boards))-.23*slat;
    }
 }else if s.part==3.5{
    if s.paint.w==51. {
       let d=length(p.xz-vec2f(2462.,-3302.));
       let ripple=sin(d*3.1-g.eye.w*3.8+noise(p.xz*.77)*5.);
       return tonemap(fog(c*(.86+.18*ripple)+vec3f(.11)*pow(max(0.,ripple),9.),s.p));
    }
    if s.paint.w==52. {
       let drops=noise3(p*.93-vec3f(0.,4.1*g.eye.w,0.));
       return tonemap(fog(c*(.55+1.1*drops),s.p));
    }
    if s.paint.w==47. || s.paint.w==53. {return tonemap(fog(c*mix(4.2,.79,smoothstep(.24,.79,g.sun.w)),s.p));}
    if s.paint.w==49. {
       let ray=reflect(normalize(s.p-g.eye.xyz),n);
       let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);
       return tonemap(fog(soft+c*(.34+.12*sat(n.y)),s.p));
    }
    let material=round(s.paint.w);
    if material>=54. && material<=60. {
       return tonemap(fog(kovik_surface(material,c,p,n,dist,footprint,light*vis),s.p));
    }
    if material==32. || material==37. || material==63.{
       return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));
    }
    if (s.paint.w>=38. && s.paint.w<=45.) || material==64. {
       let finish=wall_finish(select(s.paint.w,39.,material==64.),c,p,n,footprint);
       let stone=land_radiance(finish,p,n,dist,light*vis,s.part,c);
       return tonemap(fog(stone*(1.-.18*s.occlusion.y),s.p));
    }
    // Facade metals and shadow-box liners have no masonry joints.
    if s.paint.w==33. || s.paint.w==34. || s.paint.w==35. {
       let metal=s.paint.w==33.;
       let view=normalize(s.p-g.eye.xyz);
       let ray=reflect(view,n);
       let facing=sat(abs(dot(view,n)));
       let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
       let rim=.046+.34*pow(1.-facing,4.);
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {
          finish+=mix(vec3f(.076,.066,.054),vec3f(.38,.46,.52),sat(ray.y+.28))*rim*g.sun.w;
          finish+=sunColor()*glint*light*vis*.44;
       }else if s.paint.w==35. {
          finish*=.71+.48*noise(p.xz*2.4+vec2f(p.y*1.8));
       }else{
          finish*=.78;
       }
       return tonemap(fog(finish,s.p));
    }
    c=district_paving(s.paint,p,footprint,n,light*vis);
    if (s.paint.w>=24. && s.paint.w<=28.) || s.paint.w==46. || s.paint.w==48. { c*=street_contact(p,dist).x; }
    if ((material>=1. && material<=5. && abs(n.y)<.58) || s.paint.w==31.) {
       return tonemap(fog(c,s.p));
    }
 }else if s.part<1.5&&n.y<.7{
   // Filter the facade by pixel footprint. Subpixel panes converge to
   // a stable mean glass coverage instead of switching off in the distance.
   let k=s.paint.w;
   let uv=vec2f(dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.00001)))*(.254+.09*k),p.y*.292);
   let brick=abs(fract(uv)-.5);
   let radius=clamp(footprint*.127,.003,.35);
   let mask=1.-smoothstep(vec2f(.416,.32)-radius,vec2f(.416,.32)+radius,brick);
   let blur=smoothstep(.92,4.3,footprint);
   let glazing=select(.73,.39,k>.69);
   let window=mix(mask.x*mask.y,glazing,blur);
   let view=normalize(s.p-g.eye.xyz);
   let paneRay=reflect(view,n);
   let reflectedSky=city_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))));
   let paneColor=vec3f(.022,.052,.079)+reflectedSky*(.086+.11*k)+.082*mix(noise(floor(uv)),.5,blur);
   let stripe=1.-smoothstep(.19,.22,abs(fract(p.y*.028+k)-.5));
   c=mix(c,paneColor,window)*(.8+.2*smoothstep(8.,62.,p.y))*(1.-.153*stripe);
   if k<.21{ c*=vec3f(1.38,.88,.71); }
 }else if s.part==1.{
   c*=slab_finish(p.xz,footprint);
   if p.z<8300.&&p.z>4200.&&abs(p.x-1010.)<506.{
      let service=noise(p.xz*.49);
      let blocks=noise(floor(p.xz*.25));
      let stains=smoothstep(.57,.84,service*.61+blocks*.39);
      let tire=length((p.xz-vec2f(1316.,6436.))*vec2f(.92,1.));
      let turn=curb_line(abs(tire-26.)-.98,.171,footprint)*(1.-smoothstep(.19,1.06,footprint));
      let apron_ao=smoothstep(6.,27.,length((p.xz-vec2f(1314.5,6425.))*vec2f(.77,1.45)));
      c*=(.938+.118*blocks-.235*stains-.175*turn)*(.76+.24*apron_ao);
   }
 }else if s.part==8.{
   let plane=vec2f(p.x+p.z,p.y);
   let pane=fract(plane*vec2f(.374,.323));
   let edge=min(abs(pane.x-.5),abs(pane.y-.5));
   let trim=(1.-smoothstep(.012,.043,edge))*(1.-smoothstep(.43,1.7,footprint));
   let reflectedSky=facade_glass(p,n,c,light*vis,footprint,false);
   // Recessed floors, bronze mullions and rooms behind the terminal glazing.
   let ray=normalize(s.p-g.eye.xyz);
   let oblique=1.-sat(abs(dot(ray,n)));
   let parallax=plane-vec2f(ray.x+ray.z,ray.y)*1.46;
   let room=floor(parallax*vec2f(.078,.233));
   let blinds=smoothstep(.27,.76,noise(room+1.7));
   let shade=fract(parallax.y*.233);
   let glass=reflectedSky;
   let inside=mix(vec3f(.022,.044,.058),vec3f(.198,.161,.12),blinds)*(.51+.47*shade);
   let lamps=smoothstep(.82,.965,shade)*(.16+.84*(1.-g.sun.w));
   c=mix(inside+vec3f(.63,.415,.179)*lamps,glass,.64+.36*oblique);
   c=mix(c,vec3f(.174,.219,.241),trim);
   return tonemap(fog(c,s.p));
 }else if s.part==9.{
   let corrugation=cos((p.x+p.z)*15.6)*(1.-smoothstep(.125,.46,footprint));
   let reveal=abs(fract(p.y*.338)-.5);
   let tin=noise(vec2f((p.x+p.z)*.45,p.y*.04));
   let runoff=smoothstep(.62,.91,tin)*(.19+.18*noise(p.xz*.39));
   c*=(1.-runoff)*(.95+.076*corrugation)*(1.-.205*(1.-smoothstep(.012,.037,reveal))*(1.-smoothstep(.32,2.,footprint)));
 }else if s.part==4.{
   return tonemap(fog((1.71+.99*(1.-g.sun.w))*s.paint.rgb,s.p));
 }
 var contact=1.;
 if landing {contact=gear_contact(s.p);}
 let lit=ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,contact)*(1.-.18*select(s.occlusion.y,0.,base));
 return tonemap(fog(lit,s.p));
}

// One envelope for the displaced sea and every shading term derived
// from it. Horizontal range fade, then the damping over shallow beds.
fn swell_fade(dist:f32)->f32{return 1.-smoothstep(690.,1008.,dist);}
fn swell_depth(depth:f32)->f32{
 return mix(select(.15,.26,period_has(PERIOD_STRONG_WAVES)),1.,smoothstep(-.8,7.,depth));
}
fn ocean(p:vec2f,dist:f32)->vec3f{
 if dist>=1008.{return vec3f(0.);}
 return surface_swell(p)*swell_fade(dist);
}
fn grid_axis(v:f32)->f32{return v*(65.+v*v*(850.+v*v*v*v*35000.));}
@vertex fn sea_vs(@builtin(vertex_index) i:u32)->Surface{
 let uv=vec2f(f32(i%385u),f32(i/385u))/192.-1.;
 let xz=vec2f(grid_axis(uv.x),grid_axis(uv.y))+g.eye.xz;
 let xy=xz+g.origin.xz;
 let d=length(xz-g.eye.xz);
 let water=ocean(xy,d);
 let depth=-bed(xy);
 let p=vec3f(xz.x,water.x*swell_depth(depth)-g.origin.y,xz.y);
 let norm=vec3f(-water.y,1.,-water.z);
 // Twilight and night: no solar occlusion query (Apple maps it to ridge_eclipse).
 var eclipse=0.;
 if !no_direct_sun() {eclipse=water_shadow(vec3f(xy.x,0.,xy.y));}
 return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.,vec2f(eclipse,sun_visibility(vec3f(xy.x,0.,xy.y))));
}
fn gradient(u:vec2f)->vec2f{
 let v=u*256.;
 let x=noise(v+vec2f(.43,.0))-noise(v-vec2f(.43,.0));
 let y=noise(v+vec2f(.0,.43))-noise(v-vec2f(.0,.43));
 return vec2f(x,y);
}
@fragment fn sea_fs(s:Surface)->@location(0) vec4f{
 let xz=s.local.xy;let v=normalize(g.eye.xyz-s.p);
 let ray=g.eye.xyz-s.p;let dist=length(ray);
 // Build157: seen from above, the metre-high 35-90 m swell reads as broad
 // deep-blue and bright-cyan bands (crest scatter plus coherent sky tilt).
 // Keep its averaged tone there. Skimming views (low v.y) are unchanged,
 // and the short ripples, catspaws and shore foam are not attenuated.
 let aerial=smoothstep(.14,.42,v.y)*smoothstep(150.,430.,dist);
 // Far islands and ridges cover only a few rows in the mirror. Keep their
 // silhouettes coherent; the near water keeps the full distortion.
 let steady=1.-.55*smoothstep(1200.,5200.,dist);
 // Relative swell amplitude at this pixel, exactly as sea_vs displaced it
 // (range fade, shallow damping, strong-wave gain). 0 on the flat far sea
 // and on the beach, so the averaged tone never exceeds the real one.
 let swellAmp=swell_fade(length(s.p.xz-g.eye.xz))*swell_depth(s.paint.x)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));
 let swellSq=swellAmp*swellAmp;
 let drift=vec2f(-.737,.166)*g.eye.w;
 let broad=fbm(xz*.023);
 let w=(xz+drift+vec2f(.31,.51)*broad);
 let u=rotate(xz,.78)-drift*.85;
 var rough=vec2f(0.);var shortwave=vec2f(0.);
 if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}
 if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}
 let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));
 var distant=vec3f(0.);
 if dist>90.{distant=ocean(xz,dist);}
 let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+
    gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;
 let wind=rotate(xz,.63)*vec2f(1.,3.1)+drift;
 var catspaw=vec2f(0.);
 if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}
 let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));
 let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));
 let fetch=noise(rotate(xz,.42)*vec2f(.004,.022)+drift*.003);
 let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));
 let n=normalize(vec3f(chop.x,1.,chop.y));
 let nv=sat(dot(n,v));let r=reflect(-v,n);
 let sky=sky_from(g.origin.xyz+s.p,vec3f(r.x,max(.018,r.y),r.z));
 let light=g.sun.xyz;let foamNoise=fbm(w*.52);
 if at_night(){
    let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));
    let shimmer=glint*pow(fetch,4.)*(.3+broad);
    let sea=moon_water(r,nv)+vec3f(.004,.006,.009)*shimmer;
    let surface=tonemap(fog(sea,s.p)).rgb;
    // The pass and its consumers share a single validity weight. Never
    // sample the previous daylight reflection after climbing above range.
    if g.atmosphere.w<=0. {return vec4f(surface,1.);}
    let mirror=textureSampleLevel(reflected,repeat_samp,uv,0.).rgb;
    // Attenuate broad reflected cloud light more than small, bright windows.
    let highlights=smoothstep(.026,.31,max(mirror.r,max(mirror.g,mirror.b)));
    let f=g.atmosphere.w*(.088+.22*pow(1.-nv,3.)+.29*highlights)*water_reflection_visibility(s.p);
    return vec4f(surface+mirror*vec3f(.66,.75,.82)*f,1.);
 }
 var depth=s.paint.x;
 if period_has(PERIOD_COAST_SPRAY) && depth<26. && dist<1960. {
    depth=mix(-bed(xz),depth,smoothstep(950.,1960.,dist));
 }
 let shallows=1.-smoothstep(2.,17.,depth);
 var kelp=0.;var sand=0.;
 if depth<17. {
 kelp=noise(xz*.088+vec2f(.5*broad));
 sand=noise(rotate(xz,.48)*vec2f(.45,1.6)+vec2f(.1*drift.y));
 }
 var bottom=mix(vec3f(.014,.114,.105),vec3f(.105,.368,.34),smoothstep(.09,.86,kelp+.24*sand));
 if g.optics.x>.5 && depth<6. && dist<360. && depth>.05 {
    let floor=vec3f(xz.x,-depth,xz.y);
    var reef=0.;
    if !no_direct_sun() {reef=detail_sun(floor,dist);}
    bottom*=mix(.32,1.,reef);
    if all(abs(xz-vec2f(3690.,21584.))<vec2f(44.,65.)) {
       let rayIn=refract(-v,n,.751);
       let branch=flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false);
       let waterTint=exp(-vec3f(.48,.18,.13)*branch.d);
       bottom=mix(bottom,branch.rgb*waterTint,branch.weight*(1.-smoothstep(165.,360.,dist)));
    }
 }
 let shelf=smoothstep(.29,.83,noise(xz*.003)+.17*(broad-.5));
 let basin=mix(vec3f(.004,.035,.048),vec3f(.011,.062,.066),shelf);
 let absorb=mix(basin,bottom*vec3f(.87,.77,.63),shallows);
 let fres=.022+.955*pow(1.-nv,4.35);
 // Mean of smoothstep(-.22,.92,h) over the swell field at that amplitude
 // (offline fit of waves.wgsl, max error .001): .097 flat, .336 full swell.
 let crest=mix(smoothstep(-.22,.92,s.local.z),.097+.336*swellSq/(swellSq+.4),aerial);
 // Twilight: no forward sun scatter, shadow rays or solar umbra pattern.
 // Body and foam take the uniform umbra; reflections keep full exposure.
 let nosun=no_direct_sun();
 let scattering=vec3f(.005,.087,.066)*crest*(.38+select(sat(dot(v,-light)),0.,nosun));
 // The setting sun also shades the reflected environment and foam.
 var vis=0.;
 if !nosun {
    vis=flight_sun(s.p)*(1.-.97*s.occlusion.x);
    if g.optics.x>.5 {vis*=town_sun(g.origin.xyz+s.p,dist);}
    else {vis*=district_shadow(s.p);}
    let water_world=g.origin.xyz+s.p;
    if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}
 }
 let direct=vis*s.occlusion.y;
 let exposure=select(select(1.,water_light(direct),period_has(PERIOD_LIT_WATER)),1.,nosun);
 let swellTone=mix(broad,.5,.55*aerial);
 var body=(absorb*(.54+.48*swellTone)+scattering*.74)*mix(vec3f(.135,.176,.24),vec3f(1.),direct);
 var whitecap=vec3f(.784,.895,.859)*mix(.23,1.,direct);
 var specular=fres;
 var mirrorTint=vec3f(.71,.84,.91);
 if period_has(PERIOD_LIT_WATER){
    // Distinguish light leaving the water from reflected sky. Reuse the
    // same body on scene-ray hits, even when no planar mirror is present.
    let deep=mix(vec3f(.016,.011,.031),vec3f(.037,.021,.045),shelf);
    let sandGlow=mix(vec3f(.041,.023,.049),vec3f(.113,.064,.078),kelp*.72+sand*.28);
    // Mean of smoothstep(.26,1.95,h): 0 on flat water, .10 at full swell.
    let through=vec3f(.047,.016,.025)*mix(smoothstep(.26,1.95,s.local.z),.093*swellSq,aerial);
    body=(mix(deep,sandGlow,shallows)*(.76+.43*swellTone)+through)*mix(.34,1.,direct);
    whitecap=mix(vec3f(.050,.034,.076),vec3f(.63,.43,.50),direct);
    specular=.104+.855*pow(1.-nv,3.6);
    mirrorTint=vec3f(.92,.83,.89);
 }
 var c=mix(body,sky*(.36+.177*swellTone)*exposure,specular);
 // In RT mode the planar pass has no player aircraft. Keep its sky,
 // small boats and distant scenery only as fallback for missed rays.
 let uv=s.clip.xy/g.size.xy;
 let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));
 let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));
 var reflection=vec3f(0.);
 // No solar lobe in twilight, so the mirror is not dimmed towards the sun.
 let shine=select(sat(dot(r,light)),0.,nosun);
 // Fraction of the sun path hidden behind a mirrored island, ridge, hull or
 // building. The mirror pass writes alpha 1 for geometry and 0 for its sky
 // (clouds and haze included), so open sea in any weather keeps the glint.
 var blocked=0.;
 if g.atmosphere.w>0. {
 let mirror=textureSampleLevel(reflected,repeat_samp,lookup,0.);
 let smudge=vec2f(.0005,.0018+.0017*broad);
 let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+
      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));
 let mixed=mix(mirror,blur,.61*glint);
 reflection=mixed.rgb;
 blocked=g.atmosphere.w*sat(mixed.a);
 }
 let sunpath=glint*(.12+.88*fetch)*(.38+.62*broad);
 c+=sunColor()*direct*(1.-blocked)*select(1.,smoothstep(.04,.46,vis),period_has(PERIOD_LIT_WATER))*(pow(shine,41.)*.22*sunpath+pow(shine,210.)*.63+pow(shine,950.)*4.78+pow(shine,5500.)*14.);
 // Irregular breakers slide up the beach and leave separate islands of
 // fading foam in the trough. World-space coordinates keep the wash fixed.
 let phase=depth*.57+g.eye.w*.315+kelp*.44+.74*broad;
 let front=fract(phase);
 var lace=0.;
 if depth<4.33 {lace=noise((xz+drift*.46)*.62);}
 let foamline=1.-smoothstep(.045,.165,abs(front-.58+.134*(lace-.5)));
 let sheet=smoothstep(.12,.49,front)*(1.-smoothstep(.52,.76,front));
 let surf=(1.-smoothstep(.88,4.33,depth))*(.065+foamline*.89+sheet*.54*lace);
 let swash=shallows*smoothstep(.54,.92,sand)*smoothstep(.21,.62,foamNoise)*.22;
 let breaking=smoothstep(.88,1.55,s.local.z+.136*broad)*smoothstep(.54,.85,foamNoise)*.62;
 var foam=sat(swash+(surf+breaking*(1.-smoothstep(56.,206.,dist)))*smoothstep(.26,.66,foamNoise)*1.23);
 if period_has(PERIOD_COAST_SPRAY){
    foam=smoothstep(1.28,2.25,s.local.z+.17*broad)*smoothstep(.38,.79,foamNoise)*.55*(1.-smoothstep(150.,620.,dist));
    if depth<7.6 && dist<1960. {foam=max(foam,shore_wash(xz,depth,dist,0.,foamNoise));}
 }
 c=mix(c,whitecap,foam);
 var coverage=0.;
 if g.optics.x>.5 && dist<3900. {
    // Short waves broaden the lobe. Keep the long-wave surface slope
    // coherent across neighbouring pixels to prevent sparkling silhouettes.
    let slopeRT=mix(delta*.44+chop*.16,chop,smoothstep(62.,240.,dist));
    let rayRT=reflect(-v,normalize(vec3f(slopeRT.x,1.,slopeRT.y)));
    let hit=scene_ray(g.origin.xyz+s.p+vec3f(0.,.035,0.),rayRT,dist*.001,dist,true);
    coverage=hit.weight*(1.-smoothstep(2350.,3900.,dist));
    // Replace the sky contribution in linear radiance. Preserve the water
    // body, suppress the sun glint behind a hit and leave foam on top.
    let spec=.042+.91*pow(1.-sat(dot(v,normalize(vec3f(slopeRT.x,1.,slopeRT.y)))),3.8);
    let bounce=mix(body,hit.rgb*exposure*select(vec3f(.77,.88,.94),mirrorTint,period_has(PERIOD_LIT_WATER)),select(spec,specular,period_has(PERIOD_LIT_WATER)));
    c=mix(c,mix(bounce,whitecap,foam),coverage);
 }
 var value=tonemap(fog(c,s.p)).rgb;
 let off=length(ray.xz);
 if afterglow() && off>23500. {
    let rd=-v;
    if g.atmosphere.x<=0. && g.climate.x==0. {
       let eye=g.origin.xyz+g.eye.xyz;
       let veil=(1.-smoothstep(.0,.046,abs(rd.y)))*exp(-max(0.,eye.y)*.00144);
       let far=mix(twilight_distance(rd,eye),marine_scatter(rd),.24*veil);
       value=mix(value,tonemap(far).rgb,smoothstep(23500.,34500.,off));
    }
 }
 let baseReflect=select(.163,mix(.062,.19,smoothstep(.18,.84,1.-nv)),g.optics.x>.5);
 let factor=(1.-coverage)*water_reflection_visibility(s.p)*g.atmosphere.w*sat((baseReflect+.72*fres)*(1.-foam)*(1.-.75*smoothstep(.967,.999,shine)*(1.-blocked)));
 return vec4f(mix(value,reflection*mirrorTint*sqrt(exposure),factor),1.);
}
