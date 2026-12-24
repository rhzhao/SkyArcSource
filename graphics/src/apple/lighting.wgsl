// Day and dusk are baked together. The third solar elevation has its own
// survey texture so switching the clock never invalidates resident tiles.
fn periodShade(p:vec3f,standard:f32)->f32{
 if !period_has(PERIOD_SUNSET_RIDGES) {return standard;}
 let dim=vec2f(textureDimensions(ridge_mask));
 let uv=(clamp(p.xz/49152.+.5,vec2f(0.),vec2f(1.))*(dim-1.)+.5)/dim;
 return textureSampleLevel(ridge_mask,repeat_samp,uv,0.).r;
}
fn ridge_eclipse(p:vec3f)->f32{
 if at_night(){return 0.;}
 if sunset(){return periodShade(p,0.);}
 if g.optics.x<0.{return 0.;}
 let cell=vec2i(floor((p.xz+vec2f(2048.,7168.))/64.));
 if all(cell>=vec2i(0)) && all(cell<vec2i(128)){
    let h=blocks[arrayLength(&blocks)-16384u+u32(cell.x+128*cell.y)];
    if p.y>=select(h.y,h.x,g.sun.w>.5){return 0.;}
 }
 return 0.;
}
fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{
 var hit=CityHit(limit,vec3f(0.),vec4f(0.));
 if g.optics.x<.5{return hit;}
 let h=nativeHit(p,ray,limit);
 if h.y<0.{return hit;}
 let tint=material(h.y);
 if tint.w<.5{return hit;}
 return CityHit(h.x,normalize(-ray),tint);
}
fn reefHit(o:vec3f,r:vec3f,limit:f32)->Bounce{
 if g.optics.x>.5 {
    let h=nativeHit(o,r,limit);
    if h.y>=0.{return Bounce(h.x,material(h.y).xyz,1.);}
 }
 return Bounce(limit,vec3f(0.),0.);
}
fn canopy_visibility(p:vec3f,dist:f32,owner:vec3f)->f32{return 1.;}
fn crown_sun(p:vec3f,dist:f32)->f32{return 1.;}
fn detail_sun(p:vec3f,dist:f32)->f32{
 if at_night() || g.optics.x<.5 || dist>1650. || g.origin.w>.5{return 1.;}
 if !all(abs(p.xz-g.pavement[0].xy)<vec2f(850.,2580.)){return 1.;}
 let t=city_query(p+g.sun.xyz*.08,g.sun.xyz,495.,true);
 return mix(.045,1.,max(step(495.,t.d),smoothstep(1180.,1650.,dist)));
}
fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
 if g.optics.x<.5{return Bounce(12600.,vec3f(0.),0.);}
 let h=nativeHit(p,r,12600.);
 if h.y<0.{return Bounce(12600.,vec3f(0.),0.);}
 let data=material(h.y);
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 let weight=exp(-h.x*extinction);
 if data.w>.5 {
    let b=CityHit(h.x,-r,data);
    return Bounce(h.x,building_light(p,r,b,fp,dist),weight*(1.-smoothstep(2200.,4200.,h.x)));
 }
 if water && p.y+h.x*r.y<=p.y+.26{return Bounce(h.x,vec3f(0.),0.);}
 let hit=terrainReturn(p,r,h.x,water);
 return Bounce(h.x,hit.rgb,weight*hit.weight);
}
fn terrainReturn(p:vec3f,r:vec3f,hi:f32,water:bool)->Bounce{
