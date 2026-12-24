// Light of explosions and fires, and the burn map of the forest.
// gpu/illumination.rs fills both once per view from the frame's snapshot.
struct BattleFlame {
 p:vec4f,   // world position, range in metres
 rgb:vec4f, // linear colour times intensity, 1 when it casts shadows
}
struct Battlefield {
 head:vec4f,   // number of flames, log2 of the burn map's slots (0 when empty),
               // longest search in it
 bounds:vec4f, // burnt area in world x and z, low then high. Inverted when empty
 flames:array<BattleFlame,8>,
}
@group(1) @binding(6) var<uniform> battlefield:Battlefield;
// Hash table of the cells of 8 m that ever burnt: a key, then charred + flame
// at 16 bits each. A key of 0 is a free slot. The table holds every cell of a
// saved game, however far apart the fires were.
@group(1) @binding(7) var<storage,read> burn_map:array<u32>;
const BURN_HALF:i32=3072;

// Firelight that this pixel sends to the eye. Each surface shader sets it
// once and fog() adds it, so no early return for night or twilight, no
// material and no distance blend can lose it.
var<private> flame_add:vec3f;

fn burn_cell(cell:vec2i)->vec2f{
 let q=cell+vec2i(BURN_HALF);
 let bits=u32(battlefield.head.y);
 if bits==0u || any(q<vec2i(0)) || any(q>=vec2i(2*BURN_HALF)) {return vec2f(0.);}
 let key=u32(q.x)|(u32(q.y)<<13u)|0x80000000u;
 let mask=(1u<<bits)-1u;
 let first=(key*2654435769u)>>(32u-bits);
 let probes=u32(battlefield.head.z);
 for(var i=0u;i<probes;i++){
   let at=2u*((first+i)&mask);
   let found=burn_map[at];
   if found==key {return unpack2x16unorm(burn_map[at+1u]);}
   if found==0u {break;}
 }
 return vec2f(0.);
}
// Charred and burning share around a world position, both 0..1, blended
// between cell centres.
fn burn_state(p:vec3f)->vec2f{
 if any(p.xz<battlefield.bounds.xy) || any(p.xz>battlefield.bounds.zw) {return vec2f(0.);}
 let q=p.xz/8.-.5;
 let i=vec2i(floor(q));
 let f=fract(q);
 return mix(mix(burn_cell(i),burn_cell(i+vec2i(1,0)),f.x),
            mix(burn_cell(i+vec2i(0,1)),burn_cell(i+vec2i(1,1)),f.x),f.y);
}
// Charred share of the cell itself. scorch.wgsl draws the edges between cells.
fn battle_char(p:vec3<f32>)->f32{
 if any(p.xz<battlefield.bounds.xy) || any(p.xz>battlefield.bounds.zw) {return 0.;}
 return burn_cell(vec2i(floor(p.xz/8.))).x;
}
// Glowing litter and bark. Keeps a wide fire visible beyond the eight lights.
fn burn_ember(p:vec3f)->vec3f{
 let fire=burn_state(p).y;
 if fire<.01 {return vec3f(0.);}
 let n=noise3(p*vec3f(.9,.7,.9)-vec3f(0.,g.eye.w*.7,0.));
 return vec3f(1.7,.31,.032)*fire*smoothstep(.42,.80,n);
}

fn flame_window(d2:f32,reach:f32)->f32{return sq(sat(1.-sq(d2/(reach*reach))));}
// Half strength at 18% of the range. A flame is never a point.
fn flame_near(d2:f32,reach:f32)->f32{return 1./(1.+d2/sq(.18*reach));}

// 1 where the flame reaches p on a surface facing n. One rule for the main
// view and for whatever a reflection ray hits. Only the brightest two flames
// cast shadows.
fn flame_seen(p:vec3f,n:vec3f,lamp:BattleFlame)->f32{
 if lamp.rgb.w<.5 {return 1.;}
 // Distant ground is drawn on a coarser mesh than bed(). Lift a point
 // that lies a little below the survey, or it would shade itself.
 var o=p+n*.12;
 if all(abs(o.xz)<vec2f(24576.)) {o.y=max(o.y,min(bed(o.xz)+.1,o.y+6.));}
 return flame_visibility(o,lamp.p.xyz);
}
// Diffuse light alone, for walls and hills hit by a reflection ray.
fn flame_spread(p:vec3f,n:vec3f)->vec3f{
 var sum=vec3f(0.);
 let count=u32(battlefield.head.x);
 for(var i=0u;i<count;i++){
   let lamp=battlefield.flames[i];
   let to=lamp.p.xyz-p;
   let d2=dot(to,to);
   if d2>=lamp.p.w*lamp.p.w {continue;}
   let facing=dot(n,to)*inverseSqrt(max(d2,.01));
   let share=flame_window(d2,lamp.p.w)*flame_near(d2,lamp.p.w)*sat((facing+.12)/1.12);
   if share<.0003 {continue;}
   sum+=lamp.rgb.rgb*(share*flame_seen(p,n,lamp));
 }
 return sum;
}
// The same from all sides, for smoke.
fn flame_fill(p:vec3f)->vec3f{
 var sum=vec3f(0.);
 let count=u32(battlefield.head.x);
 for(var i=0u;i<count;i++){
   let lamp=battlefield.flames[i];
   let to=lamp.p.xyz-p;
   let d2=dot(to,to);
   if d2<lamp.p.w*lamp.p.w {sum+=lamp.rgb.rgb*(flame_window(d2,lamp.p.w)*flame_near(d2,lamp.p.w));}
 }
 return sum;
}

struct FlameLight{diffuse:vec3f,gloss:vec3f}
// p, n and v (towards the eye) are in world axes. rough is the slope spread
// of a mirror-like surface, or 1 for one without reflections.
fn flame_lighting(p:vec3f,n:vec3f,v:vec3f,rough:f32)->FlameLight{
 var light=FlameLight(vec3f(0.),vec3f(0.));
 let glossy=rough<.5;
 let count=u32(battlefield.head.x);
 for(var i=0u;i<count;i++){
   let lamp=battlefield.flames[i];
   let to=lamp.p.xyz-p;
   let d2=dot(to,to);
   let range=lamp.p.w;
   // Water and glass show a flame from farther away than it lights a wall.
   let reach=select(range,max(range,min(2.*range,400.)),glossy);
   if d2>=reach*reach {continue;}
   let l=to*inverseSqrt(max(d2,.01));
   let facing=dot(n,l);
   if facing<=-.12 {continue;}
   let near=flame_near(d2,range);
   var diffuse=0.;
   if d2<range*range {diffuse=flame_window(d2,range)*near*sat((facing+.12)/1.12);}
   var gloss=0.;
   if glossy && facing>0. {
      // Slope distribution around the mirror direction. A long streak on
      // rippled water at a grazing angle follows from the geometry.
      let h=normalize(l+v);
      let nh=max(dot(n,h),.05);
      let spread=2.*(rough*rough+.25*sq(.05*range)/max(d2,1.));
      let lobe=exp((nh*nh-1.)/(nh*nh*spread))/(PI*spread);
      let fresnel=.04+.96*pow(1.-sat(dot(v,h)),5.);
      gloss=min(.25*lobe,12.)*fresnel*near*flame_window(d2,reach);
   }
   if max(diffuse,gloss)<.0003 {continue;}
   let seen=flame_seen(p,n,lamp);
   light.diffuse+=lamp.rgb.rgb*(diffuse*seen);
   light.gloss+=lamp.rgb.rgb*(gloss*seen);
 }
 return light;
}

// Diffuse colour of a survey surface, by the same material ids as landscape().
fn flame_albedo(s:Surface,p:vec3f,n:vec3f,k:f32,fp:f32)->vec3f{
 let c=s.paint.rgb;
 let street=s.part==3.5;
 if s.part<.5 {
   let ground=battle_scorch(p,city_floor(ridge_color(p,n),p,fp));
   let q=p.xz-g.pavement[0].xy;
   if abs(q.x+150.)<710. && abs(q.y)<2210. && p.y>20. {return runway(ground,q,.5,length(s.p-g.eye.xyz),fp);}
   return ground;
 }
 // Lamps have a light of their own.
 if s.part==4. || (street && (k==47. || k==53.)) || (s.part>=90. && k==4.) {return vec3f(0.);}
 if s.part==7. || (street && (k==31. || k==51.)) {return vec3f(.016,.028,.032);}
 if street && k>=24. && k<=28. {return district_road(k,c,p,fp);}
 if street && k==50. {return battle_scorch(p,park_turf(p.xz));}
 if street && (k==9. || k==16. || k==30.) {return battle_tree_scorch(p,c);}
 return c;
}
// Sets flame_add for terrain, city, vessels, inland water and rubble.
fn flame_surface(s:Surface,p:vec3f,n:vec3f,fp:f32){
 flame_add=vec3f(0.);
 if s.part<.5 {flame_add=burn_ember(p);}
 if battlefield.head.x<.5 {return;}
 let v=normalize(g.eye.xyz-s.p);
 let k=round(s.paint.w);
 let street=s.part==3.5;
 let wall=abs(n.y)<.7;
 var m=n;
 var rough=1.;
 var share=1.;
 if s.part==7. || (street && (k==31. || k==51.)) {
   // Falling water has no mirror. Its spray only scatters.
   if abs(n.y)>.5 {
      let ripple=gradient((p.xz+marine_drift()*.06)/470.)*.048+gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.09;
      m=normalize(vec3f(ripple.x,1.,ripple.y));
      rough=.085;
   }
 }else if s.part==8. || (street && (k==32. || k==37. || k==49. || k==59. || k==63.)) {
   rough=.022;
 }else if wall && (s.part==1. || (street && ((k>=1. && k<=5.) || (k>=54. && k<=58.)))) {
   // Windows cover part of an ordinary front.
   rough=.03;share=.42;
 }
 let light=flame_lighting(p,m,v,rough);
 if max(light.diffuse.r,light.gloss.r)<=0. {return;}
 flame_add+=light.diffuse*flame_albedo(s,p,n,k,fp)+light.gloss*share;
}
