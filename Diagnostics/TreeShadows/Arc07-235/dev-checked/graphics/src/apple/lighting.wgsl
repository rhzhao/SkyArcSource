// Day and dusk are baked together. The third solar elevation has its own
// survey texture so switching the clock never invalidates resident tiles.
fn periodShade(p:vec3f,standard:f32)->f32{
 if sunset(){return 0.;}
 if !period_has(PERIOD_SUNSET_RIDGES) {return standard;}
 let dim=vec2f(textureDimensions(ridge_mask));
 let uv=(clamp(p.xz/49152.+.5,vec2f(0.),vec2f(1.))*(dim-1.)+.5)/dim;
 return textureSampleLevel(ridge_mask,repeat_samp,uv,0.).r;
}
fn ridge_eclipse(p:vec3f)->f32{
 if no_direct_sun() || (g.optics.x<0. && !sunset()){return 0.;}
 if !sunset(){
    let cell=vec2i(floor((p.xz+vec2f(2048.,7168.))/64.));
    if all(cell>=vec2i(0)) && all(cell<vec2i(128)){
       let h=blocks[arrayLength(&blocks)-16384u+u32(cell.x+128*cell.y)];
       if p.y>=select(h.y,h.x,g.sun.w>.5){return 0.;}
    }
 }
 let dim=vec2f(textureDimensions(ridge_mask));
 let uv=(clamp(p.xz/49152.+.5,vec2f(0.),vec2f(1.))*(dim-1.)+.5)/dim;
 let occlusion=textureSampleLevel(ridge_mask,repeat_samp,uv,0.).rgb;
 return select(select(occlusion.b,occlusion.g,g.sun.w>.5),occlusion.r,sunset());
}
// Water and steep terrain vertices use the fixed, water-level mask.
// A roof can clear a ridge even if the street below it is in shadow.
// Query that receiver at its true altitude with the terrain-only BLAS.
// Fade from the ground mask to avoid hits against an adjacent coarse cell.
fn building_eclipse(p:vec3f)->f32{
 let ground=ridge_eclipse(p);
 if ground<=0. || g.optics.x<.5{return ground;}
 let rise=p.y-max(0.,bed(p.xz));
 if rise<=1.5{return ground;}
 let hit=reliefAny(p+vec3f(0.,1.55,0.),g.sun.xyz,12741.,16.);
 let shadow=select(0.,1.,hit.y>=0.);
 return mix(ground,shadow,smoothstep(1.5,7.5,rise));
}
// Reverse the octahedral encoding in trace::encode_face. Orient a two-sided
// surface toward the incoming ray without changing the plane of the facade.
fn surface_hit(d:f32,ray:vec3f,tint:vec4f)->CityHit{
 let packed=u32(tint.w);
 let q=vec2f(f32(packed&255u),f32((packed>>8u)&255u))*(2./255.)-1.;
 var n=vec3f(q,1.-abs(q.x)-abs(q.y));
 if n.z<0.{
    let xy=(1.-abs(q.yx))*select(vec2f(-1.),vec2f(1.),q>=vec2f(0.));
    n=vec3f(xy,n.z);
 }
 n=normalize(n);
 return CityHit(d,select(n,-n,dot(n,ray)>0.),vec4f(tint.rgb,f32(packed>>16u)-2.));
}
fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{
 let miss=CityHit(limit,vec3f(0.),vec4f(0.));
 if g.optics.x<.5{return miss;}
 if shadow {
    // town_sun only needs the closest distance in its outer fade band.
    // A miss or ANY opaque hit in the inner 84% resolves the query.
    let first=nativeAny(p,ray,limit,.58);
    if first.y<0.{return miss;}
    if first.x<=.84*limit{return CityHit(first.x,vec3f(0.),vec4f(0.));}
    let closest=nativeHit(p,ray,limit,.58);
    return CityHit(closest.x,vec3f(0.),vec4f(0.));
 }
 let h=reflectedHit(p,ray,limit,.11);
 if h.y<0.{return miss;}
 let tint=material(h.y);
 if tint.w<.5{return miss;}
 return surface_hit(h.x,ray,tint);
}
fn reefHit(o:vec3f,r:vec3f,limit:f32)->Bounce{
 if g.optics.x>.5 {
    let h=nativeHit(o,r,limit,.035);
    if h.y>=0. && material(h.y).w<0.{return Bounce(h.x,material(h.y).xyz,1.);}
 }
 return Bounce(limit,vec3f(0.),0.);
}
// Rasterize only nearby foliage into sun space, using both atlas angles.
// Sample the survey's baked distant crown shadows beyond this moving tile.
@group(2) @binding(1) var leafDepth:texture_depth_2d;
fn leaf_space(p:vec3f)->vec4f{
 let sun=g.sun.xyz;
 let right=normalize(cross(sun,vec3f(0.,1.,0.)));
 let up=cross(right,sun);
 let q=vec3f(dot(right,p),dot(up,p),dot(sun,p));
 let delta=q-g.leaf_center.xyz;
 return vec4f(delta.xy/1536.,.5-delta.z/4096.,1.);
}
struct LeafDepth { @builtin(position) position: vec4f, @location(0) uv:vec2f }
@vertex fn leaf_vs(v:MeshIn,@builtin(vertex_index) i:u32)->LeafDepth{
 // Plants below 4 m vanish 639..940 m from the camera. Thin them from the
 // snapped centre that keys this cached map, never from the moving eye: a
 // cached frame must equal a rebuilt one. No margin either way. The centre is
 // within 11 m of the camera, or 104 m in clear dusk, and a bias of that size
 // would double the early loss or the shadows without a plant. Taller tiers
 // stay visible beyond CROWN_END.
 let axis=normalize(cross(g.sun.xyz,vec3f(0.,1.,0.)));
 let hub=axis*g.leaf_center.x+cross(axis,g.sun.xyz)*g.leaf_center.y+g.sun.xyz*g.leaf_center.z;
 if v.n.x<4. && distance(v.p,hub)>grove_reach(v.n.x,v.c.z) {
    return LeafDepth(vec4f(0.,0.,-1.,1.),vec2f(0.));
 }
 let overhead=i>=6u;
 let corners=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),
                             vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
 let uv=corners[i%6u];
 let right=normalize(vec2f(g.sun.z,-g.sun.x));
 let side=right*uv.x*v.n.y;
 var offset=vec3f(side.x,v.n.x*uv.y,side.y);
 if overhead{
   let top=rotate(vec2f(uv.x,uv.y*2.-1.)*v.n.y,crown_angle(v.p));
   offset=vec3f(top.x,v.n.x*select(.625,.49,v.n.x<4.),top.y);
 }
 let tile=v.c.x+select(0.,36.,overhead);
 let st=vec2f(uv.x*.5+.5,uv.y);
 let texel=vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+st*vec2f(127.,111.)+.5;
 return LeafDepth(leaf_space(v.p+offset),texel/1024.);
}
@fragment fn leaf_fs(f:LeafDepth){
 if textureSampleLevel(grove_atlas,repeat_samp,f.uv,0.).a<.415 {discard;}
}
fn street_in_leaf_pass()->bool{return true;}
fn canopy_visibility(p:vec3f,dist:f32,owner:vec3f)->f32{
 if g.optics.x<0. || dist>=CROWN_END || p.y>1450. || g.origin.w>.5 || no_direct_sun(){return 1.;}
 let c=leaf_space(p);
 let uv=c.xy*vec2f(.5,-.5)+.5;
 let tree=owner.x<1e5;
 let bias=select(.35,clamp(abs(p.y-owner.y)*.64,1.25,9.),tree);
 let light=textureSampleCompareLevel(leafDepth,shadow_sampler,uv,c.z-bias/4096.);
 return 1.-select(.82,.53,tree)*(1.-light)*(1.-smoothstep(CROWN_FADE,CROWN_END,dist));
}
fn crown_sun(p:vec3f,dist:f32)->f32{return grove_visibility(p,dist,vec3f(1e6));}
fn detail_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 if g.optics.x<.5 || dist>DETAIL_END || g.origin.w>.5 {return 1.;}
 let field=all(abs(p.xz-g.pavement[0].xy)<vec2f(850.,2580.));
 let inland=p.x>3500. && p.x<10200. && p.z< -500. && p.z> -8600.;
 if !field && !inland {
    if p.y>12. || p.y< -9. {return 1.;}
    // Each rocky transect has a limited horizontal extent. Include the
    // full reach of the low sun and the lodges at the waterline.
    let q=p.xz;
    if !(all(abs(q-vec2f(3770.,21620.))<vec2f(320.,425.)) ||
         all(abs(q-vec2f(1685.,11210.))<vec2f(480.,250.)) ||
         all(abs(q-vec2f(3050.,9196.))<vec2f(480.,270.)) ||
         all(abs(q-vec2f(-2165.,-4003.))<vec2f(520.,300.)) ||
         all(abs(q-vec2f(2175.,-8190.))<vec2f(490.,490.))) {return 1.;}
 }
 let sun=g.sun.xyz;
 let t=nativeAny(p+sun*.017,sun,select(190.,495.,field),select(.07,.58,field));
 return 1.-.97*select(0.,1.,t.y>=0.)*(1.-smoothstep(DETAIL_FADE,DETAIL_END,dist));
}
// Bound each transformed aircraft ray to the local model before entering
// its submesh in the packed Metal structure. Roll and gear transforms
// come from the same code as Dev's solar pass.
fn air_intersection(id:u32,o:vec3f,r:vec3f,sun:vec3f,best:Bounce,depthOnly:bool)->Bounce{
 if g.flap.w>.5 && id>0u {return best;}
 let center=-dot(o,r)/max(dot(r,r),.00001);
 let start=max(0.,center-15.);
 let span=min(center+15.,best.d)-start;
 if span<=.035 {return best;}
 let group=select(id,id-5u,id>=8u);
 // Most texels of the 512² solar pass miss both moving tails.
 // Avoid hardware queries when the actual bounded ray misses a part.
 let box=vehicleBox(2u*group);
 if box.w<.5{return best;}
 let safe=select(r,vec3f(1e-7),abs(r)<vec3f(1e-7));
 let a=(box.xyz-o)/safe;
 let b=(vehicleBox(2u*group+1u).xyz-o)/safe;
 let lo=min(a,b);
 let hi=max(a,b);
 if max(start,max(max(lo.x,lo.y),lo.z))>min(start+span,min(min(hi.x,hi.y),hi.z)){return best;}
 let h=airHit(o+r*start+vec3f(f32(group)*64.,0.,0.),r,span,.035);
 if h.y<0. {return best;}
 let d=start+h.x;
 if depthOnly{return Bounce(d,vec3f(0.),1.);}
 let data=vehiclePaint(h.y);
 let n=surface_hit(d,r,data).face;
 let paint=data.rgb;
 let edge=pow(1.-sat(-dot(r,n)),4.);
 let gloss=pow(sat(dot(reflect(r,n),sun)),76.);
 var color=paint*(vec3f(.19,.245,.31)+sunColor()*sat(dot(n,sun)))+horizon()*(.046+.27*edge)+sunColor()*gloss;
 color+=paint*vec3f(.047,.098,.135)*sat(-n.y)+vec3f(.009,.023,.032);
 if id==0u{
    let p=o+r*d;
    let radial=max(abs(abs(p.x)-.925),abs(p.y)*2.78);
    if p.z>6.29 && p.z<6.81 && radial<.66 {color+=vec3f(1.,.237,.046)*(2.15*g.power.z);}
 }
 return Bounce(d,color,1.);
}
fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
 var hit=Bounce(12600.,vec3f(0.),0.);
 if g.optics.x<.5{return hit;}
 if g.canopy_origin.z<.5 {hit=flying(p,r,hit);}
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 if !water || abs(p.z)<7750. {
    let limit=min(reach,hit.d);
    let b=city_ray(p,r,limit);
    if b.d<limit {
       hit=Bounce(b.d,building_light(p,r,b,fp,dist),1.-smoothstep(.80*reach,reach,b.d));
    }
 }
 if r.y<=.78 && (!water || r.y>0.) && hit.d>6. {
    let t=reliefHit(p,r,hit.d,6.);
    if t.y>=0. && (!water || p.y+t.x*r.y>p.y+.26) {hit=terrainReturn(p,r,t.x,water);}
 }
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return hit;
}
fn terrainReturn(p:vec3f,r:vec3f,hi:f32,water:bool)->Bounce{
