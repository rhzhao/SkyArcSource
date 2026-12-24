// ---- Twilight (sun centre about -2.1 deg, no direct sun) ------------------
// M06 sky chain. Same bands, sheets and colours as Build 210. A ray now
// evaluates marine_scatter and the sheet phase once; callers that already
// hold the scattered horizon pass it in (fog, sky_fs, twilight_distance).
// Sky bands by azimuth from the sun: sunward orange band, side lavender,
// antisolar Earth shadow with the Venus belt above it, cool zenith.
fn twilight_sky(rd:vec3f)->vec3f{
 let y=max(rd.y,0.);
 let az=dot(rd.xz,normalize(g.sun.xz));
 let fwd=sat(az);
 let back=sat(-az);
 let dep=max(-g.sun.y,0.);
 let moist=sat(g.climate.x*.5);
 let haze=moist*(1.-smoothstep(2300.,4200.,g.origin.y+g.eye.y));
 let zenith=mix(vec3f(.065,.095,.183),vec3f(.036,.061,.156),smoothstep(.30,.96,y));
 var c=mix(vec3f(.180,.170,.222),zenith,1.-exp(-y*4.3));
 c+=vec3f(.95,.195,.008)*exp(-y*36.)*fwd*fwd*fwd;
 c+=vec3f(.44,.148,.010)*exp(-sq((y-.046)*18.))*fwd*fwd;
 c+=vec3f(.150,.058,.074)*exp(-sq((y-.145)*8.5))*fwd*(.4+.6*fwd);
 c+=vec3f(.039,.027,.050)*exp(-sq((y-.29)*5.))*(.35+.65*fwd);
 // The Earth shadow rises with the solar depression.
 let top=.016+.95*dep;
 let reach=smoothstep(.05,.85,back);
 let shadow=1.-smoothstep(top-.028,top+.025,y);
 c=mix(c,vec3f(.055,.134,.215),shadow*reach*.94);
 c+=vec3f(.125,.047,.062)*exp(-sq((y-top-.062)/.048))*reach;
 return mix(c,vec3f(.148,.122,.190),haze*.85);
}
// Cloud catalog v2 (world/lighting/cloud_map.rs). Two optical coverage
// fields in RG; the horizon, view, weather and scattering are evaluated live.
const TW_HIGH_ALT=8500.;
const TW_MID_ALT=3000.;
const EARTH_RADIUS=6371000.;
// Sun visibility at a world point from its own horizon (small-angle sphere,
// no refraction). About 4.28 km above the map origin at -2.1 deg.
fn tw_sun_reach(p:vec3f)->f32{
 let dep=-g.sun.y-dot(p.xz,normalize(g.sun.xz))/EARTH_RADIUS;
 return smoothstep(-.0046,.0046,sqrt(2.*max(p.y,0.)/EARTH_RADIUS)-dep);
}
// Approximate pixel footprint on a horizontal sheet, in metres.
fn tw_footprint(t:f32,rd:vec3f)->f32{return t*1.1/max(g.size.y,240.)/max(abs(rd.y),.06);}
// One sheet along a ray, before it is blended. alpha 0 means no cover.
struct TwSheet{light:vec3f,haze:f32,alpha:f32}
fn tw_layer(eye:vec3f,rd:vec3f,limit:f32,high:bool,phase:f32)->TwSheet{
 let none=TwSheet(vec3f(0.),0.,0.);
 let alt=select(TW_MID_ALT,TW_HIGH_ALT,high);
 let t=(alt-eye.y)/(select(-1.,1.,rd.y>=0.)*max(abs(rd.y),.00001));
 let far=select(vec2f(24000.,52000.),vec2f(42000.,88000.),high);
 if t<=0.||t>=limit||t>=far.y{return none;}
 let w=eye.xz+rd.xz*t;
 let blur=tw_footprint(t,rd);
 let uv=w/245760.+.5;
 if any(abs(uv-.5)>vec2f(.499)){return none;}
 let cover=textureSampleLevel(twilight_map,repeat_samp,uv,0.).rg;
 let amount=select(cover.y,cover.x,high);
 if amount<.002{return none;}
 let wisps=noise(rotate(w,-.47)*vec2f(.003,.009));
 let grit=noise(w*.0137);
 let dens=amount*mix(.52+.65*wisps+.30*grit,1.,smoothstep(48.,260.,blur));
 let alpha=dens*smoothstep(0.,60.,t)*(1.-smoothstep(far.x,far.y,t));
 if alpha<.002{return none;}
 // High cloud keeps a pink-gold rim where it still sees the sun; the
 // middle layer is mostly lit by the violet sky (cool belly).
 let lit=tw_sun_reach(vec3f(w.x,alt,w.y))*(1.-.62*sat(g.climate.x*.5));
 let thin=1.-smoothstep(.12,.68,dens);
 let shade=select(vec3f(.074,.060,.132),vec3f(.118,.090,.156),high);
 let warm=mix(vec3f(.64,.24,.27),vec3f(.90,.47,.23),sq(sq(phase)));
 let light=shade*(.86+.14*thin)+warm*lit*(.30+.42*thin)*(.55+.95*phase*phase*phase);
 return TwSheet(light,.75*(1.-exp(-t/46000.)),alpha);
}
fn tw_apply(c:vec3f,s:TwSheet,scatter:vec3f)->vec3f{
 if s.alpha<=0.{return c;}
 return mix(c,mix(s.light,scatter,s.haze),s.alpha);
}
// Both sheets along one ray, farther sheet first. limit clips at a surface.
struct TwPair{far:TwSheet,near:TwSheet}
fn tw_pair(eye:vec3f,rd:vec3f,limit:f32)->TwPair{
 let phase=sat(dot(rd,g.sun.xyz));
 let low=eye.y<(TW_MID_ALT+TW_HIGH_ALT)*.5;
 return TwPair(tw_layer(eye,rd,limit,low,phase),tw_layer(eye,rd,limit,!low,phase));
}
// scatter must equal marine_scatter(rd).
fn twilight_clouds_s(c:vec3f,eye:vec3f,rd:vec3f,limit:f32,scatter:vec3f)->vec3f{
 let s=tw_pair(eye,rd,limit);
 return tw_apply(tw_apply(c,s.far,scatter),s.near,scatter);
}
// Without a known horizon colour, evaluate it only when a sheet covers the ray.
fn twilight_clouds(c:vec3f,eye:vec3f,rd:vec3f,limit:f32)->vec3f{
 let s=tw_pair(eye,rd,limit);
 if max(s.far.alpha,s.near.alpha)<=0.{return c;}
 let scatter=marine_scatter(rd);
 return tw_apply(tw_apply(c,s.far,scatter),s.near,scatter);
}
// Geometry path: the same sheets in front of a surface (peaks, look-down).
fn twilight_veil(c:vec3f,ray:vec3f,d:f32)->vec3f{
 if !afterglow(){return c;}
 return twilight_clouds(c,g.origin.xyz+g.eye.xyz,ray/max(.001,d),d);
}
// fog() form: rd=ray/d with d>=.01 and scatter=marine_scatter(rd).
fn twilight_veil_s(c:vec3f,rd:vec3f,d:f32,scatter:vec3f)->vec3f{
 if !afterglow(){return c;}
 return twilight_clouds_s(c,g.origin.xyz+g.eye.xyz,rd,d,scatter);
}
// At altitude the horizon is beyond the finite square wave grid. Both
// the last ocean patches and the part below the horizon in sky_fs use
// this continuation. Do not extend terrain, RT, or the wave mesh.
fn twilight_far(rd:vec3f,eye:vec3f,scatter:vec3f)->vec3f{
 let dep=sqrt(2.*max(eye.y,0.)/EARTH_RADIUS);
 let sea=smoothstep(max(0.,dep-.005),dep+.005,-rd.y);
 let haze=mix(twilight_sky(rd),scatter*.82,sea);
 return twilight_clouds_s(haze,eye,rd,1e9,scatter);
}
fn twilight_distance(rd:vec3f,eye:vec3f)->vec3f{return twilight_far(rd,eye,marine_scatter(rd));}
// Twilight view from a world point, with the horizon colour already known.
fn twilight_view(world:vec3f,rd:vec3f,scatter:vec3f)->vec3f{
 if world.y>0. && rd.y<0. {return twilight_far(rd,world,scatter);}
 return twilight_clouds_s(twilight_sky(rd),world,rd,1e9,scatter);
}
fn skyBase(rd:vec3f)->vec3f{return sky_from(g.origin.xyz+g.eye.xyz,rd);}
fn sky_from(world:vec3f,rd:vec3f)->vec3f{
 if afterglow(){
    if world.y>0. && rd.y<0. {return twilight_distance(rd,world);}
    return twilight_clouds(twilight_sky(rd),world,rd,1e9);
 }
 return sky_open(rd);
}
// Night, sunset with a direct sun, and day. Twilight never reaches here.
fn sky_open(rd:vec3f)->vec3f{
 if at_night(){
    let y=max(0.,rd.y);
    let air=exp(-5.2*y);
    return mix(vec3f(.002,.0055,.019),horizon(),air);
 }
 let a=sat(dot(rd,g.sun.xyz));
 let y=max(rd.y,0.);
 let moist=sat(g.climate.x*.5);
 let above=smoothstep(2300.,4200.,g.origin.y+g.eye.y);
 if sunset(){
    // Warm horizon in the solar direction only. Keep the antisolar belt
    // distinct from the cooler atmosphere directly above the viewer.
    let haze=moist*(1.-above);
    let violet=mix(vec3f(.063,.052,.180),vec3f(.042,.032,.121),smoothstep(.31,.94,y));
    let belt=mix(horizon(),violet,1.-exp(-y*5.7));
    let rose=vec3f(.075,.019,.027)*exp(-sq((y-.115)*7.4));
    let glow=vec3f(.55,.187,.036)*pow(a,6.)*exp(-y*3.2);
    let disc=sunColor()*(.295*pow(a,23.)+.65*pow(a,162.)+1.22*pow(a,920.));
    return mix(belt+rose+glow+disc,vec3f(.155,.127,.196)+.24*disc,haze*.88);
 }
 let clear=mix(vec3f(.024,.096,.202),vec3f(.015,.094,.295),g.sun.w);
 let zenith=mix(clear,vec3f(.136,.206,.303),moist*(1.-above));
 var c=mix(horizon(),zenith,1.-exp(-y*mix(6.2,3.6,moist)));
 c+=sunColor()*(.166*pow(a,4.)+.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.));
 return c;
}
