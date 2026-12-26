// F1 R2. The pane emitter and the material seen in it have separate footprints.
// Arc07 fly-by only. The mirror pass can use the very same fragment entry.
fn f1_main()->bool {
 return g.optics.x==1. && g.origin.w==0. && g.canopy_origin.z==0. &&
        g.flap.w==0. && g.seat.z>= -5. && !at_night();
}
// pane = area in tangent x Y, local mean glazing, actual screen film weight,
// squared surface area per sample. The last is the *geometric* Jacobian already
// formed in district_normal. No frame reads, temporal reuse or camera heuristics.
fn f1_filter(n:vec3f,ray:vec3f,dist:f32,fade:f32,pane:vec4f)->f32{
 if !F1_FILTER || dist<=480. || ray.y>= -.025 || pane.y>=.56 {return 0.;}
 let facing=abs(dot(ray,n));
 let denom=pane.w*dot(n.xz,n.xz);
 if !(facing>.24 && denom>1e-12 && abs(n.y)<.58) {return 0.;}
 let area=pane.x*inverseSqrt(denom);
 // Protect tiny but visually coherent arrays and highly reflective coatings.
 // Treat the emitter as the *ideal* mirror used by city_reflection; no
 // roughness is inferred from the sun's anti-aliased specular exponent.
 let contribution=fade*pane.z*max(pane.y,min(1.,area));
 let size=1.-smoothstep(1.85,5.,area);
 let isolated=1.-smoothstep(.45,.56,pane.y);
 let viewGate=smoothstep(.24,.48,facing)*smoothstep(.025,.10,-ray.y);
 return size*isolated*viewGate*(1.-smoothstep(.215,.39,contribution))*smoothstep(480.,800.,dist);
}

// Screen visibility is independent of the number and direction of scene rays.
// fog() makes transmittance exactly zero at >=1.32 times weather visibility.
fn f1_hidden(dist:f32)->bool {
 return g.atmosphere.x>0. && dist>1.33*max(g.atmosphere.x,1.)+.25;
}
// Exact shortcut for descending twilight rays: the sea term saturates, both
// cloud sheets are above the origin, and direct sunlight is zero. Keep sky
// and glints for every other orientation and weather state.
fn f1_sky(p:vec3f,r:vec3f,exposure:f32)->vec3f{
 if afterglow() && p.y>0. && p.y<TW_MID_ALT && r.y< -.037 {
    /*F261_COUNT(11)*/
    return marine_scatter(r)*.82;
 }
 return window_sky(p,r,exposure);
}
fn f1_ground(h:f32,shade:vec3f)->Bounce{
 let haze=exp(-h*(.000092+.00024*g.climate.x));
 return Bounce(h,mix(horizon(),shade,haze),1.-smoothstep(8200.,12600.,h));
}
fn f1_paving(h:vec3f,sun:f32,coarse:f32)->vec3f{
 var detail=.5;
 if coarse<1. {detail=mix(noise(h.xz*.09),.5,coarse);}
 let block=noise(h.xz*.013)+.38*detail;
 let paving=mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block));
 return paving*(.31+.61*sun);
}
// A slope from the same 4 survey posts as the final elevation. Shade mode
// only. Hermite support goes to zero near tile edges and on steep patches.
fn f1_level(xz:vec2f)->vec4f{
 let edge=f32(textureDimensions(height_tex,0).x-1u);
 let uv=clamp(xz*(edge/49152.)+.5*edge,vec2f(0.),vec2f(edge-.001));
 let m=vec2i(uv);let d=fract(uv);
 let a=textureLoad(height_tex,m,0).r;let b=textureLoad(height_tex,m+vec2i(1,0),0).r;
 let c=textureLoad(height_tex,m+vec2i(0,1),0).r;let e=textureLoad(height_tex,m+vec2i(1),0).r;
 let height=select(a+(b-a)*d.x+(c-a)*d.y,e+(c-e)*(1.-d.x)+(b-e)*(1.-d.y),d.x+d.y>1.);
 let grad=vec2f(mix(b-a,e-c,d.y),mix(c-a,e-b,d.x))*(edge/49152.);
 let border=.5-max(abs(d.x-.5),abs(d.y-.5));
 let trust=smoothstep(.025,.12,border)*(1.-smoothstep(.0004,.0025,dot(grad,grad)));
 return vec4f(height,grad,trust);
}

fn f1_reflection(p:vec3f,n:vec3f,ray:vec3f,fp:f32,background:vec3f,pane:vec4f,kind:f32)->vec3f{
 let dist=length(p-g.origin.xyz-g.eye.xyz);
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3200. {return background;}
 if !f1_main() || !(pane.x>0. && pane.y>0. && pane.z>=0.) {
    return city_reflection(p,n,ray,fp,background);
 }
 /*F261_COUNT(0)*/
 if pane.z==0. || f1_hidden(dist) { /*F261_COUNT(7)*/ return background; }
 if pane.y>=.56 {
    return city_reflection(p,n,ray,fp,background);
 }
 let fade=1.-smoothstep(2350.,3200.,dist);
 let coarse=f1_filter(n,ray,dist,fade,pane);
 if coarse>0. { /*F261_COUNT(1)*/ }
 if coarse>=1. { /*F261_COUNT(2)*/ }
 if kind>30. {
    /*F261_COUNT(8)*/
    if coarse>=1. { /*F261_COUNT(9)*/ }
 }
 if kind==1. && coarse>=1. { /*F261_COUNT(13)*/ }
 let o=p+select(-n,n,dot(n,ray)>0.)*.11;
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 var hit=flying(o,ray,Bounce(12600.,vec3f(0.),0.));
 let limit=min(reach,hit.d);
 let b=city_ray(o,ray,limit);
 if b.d<limit {
    /*F261_COUNT(3)*/
    hit=Bounce(b.d,vec3f(0.),1.-smoothstep(.80*reach,reach,b.d));
    if !F1_DEFER {hit.rgb=building_light(o,ray,b,fp,dist);}
 }
 let nearest=hit.d;
 hit=f1_relief(o,ray,hit,false,coarse,fp,dist);
 if hit.d<nearest {
    /*F261_COUNT(4)*/
 }else if b.d<limit {
    /*F261_COUNT(5)*/
    if F1_DEFER {hit.rgb=building_light(o,ray,b,fp,dist);}
 }
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return mix(background,hit.rgb,hit.weight*fade);
}
