// One envelope for the displaced sea and every shading term derived
// from it. Horizontal range fade, then the damping over shallow beds.
// M02 sea. Same inputs, terms and order as Build 210. Visibility of the sea
// itself is owned by SEA. Texture reads are skipped only where their weight
// is exactly zero; the result of every skipped term is the value it replaced.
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
 let level=vec3f(xy.x,0.,xy.y);
 // Twilight and night: no solar occlusion query (Apple maps it to ridge_eclipse).
 var eclipse=0.;
 if !no_direct_sun() {eclipse=water_shadow(level);}
 return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.,vec2f(eclipse,sun_visibility(level)));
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
 let strong=period_has(PERIOD_STRONG_WAVES);
 // Build157: seen from above, the metre-high 35-90 m swell reads as broad
 // deep-blue and bright-cyan bands (crest scatter plus coherent sky tilt).
 // Keep its averaged tone there. Skimming views (low v.y) are unchanged,
 // and the short ripples, catspaws and shore foam are not attenuated.
 let aerial=smoothstep(.14,.42,v.y)*smoothstep(150.,430.,dist);
 // Far islands and ridges cover only a few rows in the mirror. Keep their
 // silhouettes coherent; the near water keeps the full distortion.
 let steady=1.-.55*smoothstep(1200.,5200.,dist);
 let drift=vec2f(-.737,.166)*g.eye.w;
 let broad=fbm(xz*.023);
 let w=(xz+drift+vec2f(.31,.51)*broad);
 let u=rotate(xz,.78)-drift*.85;
 // ---- Wave surface. Each band is read only inside its own fade range.
 var slope=vec2f(0.);
 if dist<760.{
    slope=(gradient(w/410.)*.19+gradient(u/173.)*.14)*(1.-smoothstep(145.,760.,dist));
    if dist<154.{slope+=(gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054)*(1.-smoothstep(16.,154.,dist));}
 }
 var distant=vec3f(0.);
 if dist>90.{distant=ocean(xz,dist);}
 var tilt=vec2f(0.);
 if dist>150.{tilt=gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;}
 let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+tilt;
 var catspaw=vec2f(0.);
 if dist>160.&&dist<8400.{
    let wind=rotate(xz,.63)*vec2f(1.,3.1)+drift;
    catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;
 }
 let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));
 let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));
 let fetch=noise(rotate(xz,.42)*vec2f(.004,.022)+drift*.003);
 let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,strong);
 let n=normalize(vec3f(chop.x,1.,chop.y));
 let nv=sat(dot(n,v));let r=reflect(-v,n);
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
 // ---- Body: absorption, bed, scattering. Day, dusk and twilight only.
 let sky=sky_from(g.origin.xyz+s.p,vec3f(r.x,max(.018,r.y),r.z));
 let light=g.sun.xyz;
 let lit_water=period_has(PERIOD_LIT_WATER);
 let coast=period_has(PERIOD_COAST_SPRAY);
 // Relative swell amplitude at this pixel, exactly as sea_vs displaced it
 // (range fade, shallow damping, strong-wave gain). 0 on the flat far sea
 // and on the beach, so the averaged tone never exceeds the real one.
 let swellAmp=swell_fade(length(s.p.xz-g.eye.xz))*swell_depth(s.paint.x)*select(1.,1.38,strong);
 let swellSq=swellAmp*swellAmp;
 var depth=s.paint.x;
 if coast && depth<26. && dist<1960. {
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
 // ---- Direct light. Twilight: no forward sun scatter, shadow rays or solar
 // umbra pattern. Body and foam take the uniform umbra; reflections keep
 // full exposure. The setting sun also shades the reflected environment and foam.
 let nosun=no_direct_sun();
 let scattering=vec3f(.005,.087,.066)*crest*(.38+select(sat(dot(v,-light)),0.,nosun));
 var vis=0.;
 if !nosun {
    vis=flight_sun(s.p)*(1.-.97*s.occlusion.x);
    if g.optics.x>.5 {vis*=town_sun(g.origin.xyz+s.p,dist);}
    else {vis*=district_shadow(s.p);}
    let water_world=g.origin.xyz+s.p;
    if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}
 }
 let direct=vis*s.occlusion.y;
 let exposure=select(select(1.,water_light(direct),lit_water),1.,nosun);
 let swellTone=mix(broad,.5,.55*aerial);
 var body=(absorb*(.54+.48*swellTone)+scattering*.74)*mix(vec3f(.135,.176,.24),vec3f(1.),direct);
 var whitecap=vec3f(.784,.895,.859)*mix(.23,1.,direct);
 var specular=fres;
 var mirrorTint=vec3f(.71,.84,.91);
 if lit_water{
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
 // ---- Planar mirror. In RT mode the planar pass has no player aircraft.
 // Keep its sky, small boats and distant scenery only as fallback for
 // missed rays. No solar lobe in twilight, so the mirror is not dimmed
 // towards the sun.
 let shine=select(sat(dot(r,light)),0.,nosun);
 // Fraction of the sun path hidden behind a mirrored island, ridge, hull or
 // building. The mirror pass writes alpha 1 for geometry and 0 for its sky
 // (clouds and haze included), so open sea in any weather keeps the glint.
 var reflection=vec3f(0.);
 var blocked=0.;
 if g.atmosphere.w>0. {
    let uv=s.clip.xy/g.size.xy;
    let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));
    let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));
    var mixed=textureSampleLevel(reflected,repeat_samp,lookup,0.);
    // The vertical smudge is weighted by glint, 0 inside 160 m and beyond 8.4 km.
    if glint>0. {
       let smudge=vec2f(.0005,.0018+.0017*broad);
       let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+
            textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));
       mixed=mix(mixed,blur,.61*glint);
    }
    reflection=mixed.rgb;
    blocked=g.atmosphere.w*sat(mixed.a);
 }
 let sunpath=glint*(.12+.88*fetch)*(.38+.62*broad);
 c+=sunColor()*direct*(1.-blocked)*select(1.,smoothstep(.04,.46,vis),lit_water)*(pow(shine,41.)*.22*sunpath+pow(shine,210.)*.63+pow(shine,950.)*4.78+pow(shine,5500.)*14.);
 // ---- Foam. Irregular breakers slide up the beach and leave separate
 // islands of fading foam in the trough. World-space coordinates keep the
 // wash fixed. Coast spray replaces the ordinary breakers entirely. Outside
 // each branch's depth and range windows every foam term is exactly zero.
 var foam=0.;
 if coast {
    if dist<620. || (depth<7.6 && dist<1960.) {
       let foamNoise=fbm(w*.52);
       foam=smoothstep(1.28,2.25,s.local.z+.17*broad)*smoothstep(.38,.79,foamNoise)*.55*(1.-smoothstep(150.,620.,dist));
       if depth<7.6 && dist<1960. {foam=max(foam,shore_wash(xz,depth,dist,0.,foamNoise));}
    }
 }else if depth<17. || dist<206. {
    let foamNoise=fbm(w*.52);
    let phase=depth*.57+g.eye.w*.315+kelp*.44+.74*broad;
    let front=fract(phase);
    var lace=0.;
    if depth<4.33 {lace=noise((xz+drift*.46)*.62);}
    let foamline=1.-smoothstep(.045,.165,abs(front-.58+.134*(lace-.5)));
    let sheet=smoothstep(.12,.49,front)*(1.-smoothstep(.52,.76,front));
    let surf=(1.-smoothstep(.88,4.33,depth))*(.065+foamline*.89+sheet*.54*lace);
    let swash=shallows*smoothstep(.54,.92,sand)*smoothstep(.21,.62,foamNoise)*.22;
    let breaking=smoothstep(.88,1.55,s.local.z+.136*broad)*smoothstep(.54,.85,foamNoise)*.62;
    foam=sat(swash+(surf+breaking*(1.-smoothstep(56.,206.,dist)))*smoothstep(.26,.66,foamNoise)*1.23);
 }
 c=mix(c,whitecap,foam);
 // ---- Traced reflection.
 var coverage=0.;
 if g.optics.x>.5 && dist<3900. {
    // Short waves broaden the lobe. Keep the long-wave surface slope
    // coherent across neighbouring pixels to prevent sparkling silhouettes.
    let slopeRT=mix(delta*.44+chop*.16,chop,smoothstep(62.,240.,dist));
    let normalRT=normalize(vec3f(slopeRT.x,1.,slopeRT.y));
    let rayRT=reflect(-v,normalRT);
    let hit=scene_ray(g.origin.xyz+s.p+vec3f(0.,.035,0.),rayRT,dist*.001,dist,true);
    coverage=hit.weight*(1.-smoothstep(2350.,3900.,dist));
    // Replace the sky contribution in linear radiance. Preserve the water
    // body, suppress the sun glint behind a hit and leave foam on top.
    var spec=specular;
    var tint=mirrorTint;
    if !lit_water {
       spec=.042+.91*pow(1.-sat(dot(v,normalRT)),3.8);
       tint=vec3f(.77,.88,.94);
    }
    let bounce=mix(body,hit.rgb*exposure*tint,spec);
    c=mix(c,mix(bounce,whitecap,foam),coverage);
 }
 // ---- Output: tone map, distant afterglow, planar mirror blend.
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
