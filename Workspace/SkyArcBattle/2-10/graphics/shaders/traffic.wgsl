fn car_rot(q:vec4f,v:vec3f)->vec3f{
 return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v);
}
@vertex fn traffic_vs(@location(0) xyz:vec3f,@location(1) normal:vec3f,@location(2) coat:vec4f,
 @location(3) center:vec3f,@location(4) q:vec4f,@location(5) tint:vec3f)->Surface{
 let anchor=center-g.origin.xyz;
 let scale=1.-smoothstep(1100.,1350.,distance(anchor,g.eye.xyz));
 let p=anchor+car_rot(q,xyz)*scale;
 let paint=select(coat.rgb*tint,coat.rgb,coat.a>.5);
 return Surface(g.vp*vec4f(p,1.),p,car_rot(q,normal),vec4f(paint,coat.a),xyz,0.,vec2f(0.));
}
@fragment fn traffic_fs(s:Surface)->@location(0) vec4f{
 let n=normalize(s.n);
 // Twilight: no solar shadow queries and no direct or glint term.
 var direct=0.;
 if !no_direct_sun() {
    direct=flight_sun(s.p)*crown_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));
    direct*=1.-.97*horizon_shadow(g.origin.xyz+s.p);
    if g.optics.x>.5 {direct*=town_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));}
    else {direct*=district_shadow(s.p);}
 }
 let sun=sat(dot(n,g.sun.xyz))*direct;
 let kind=s.paint.w;
 let view=normalize(s.p-g.eye.xyz);
 flame_add=s.paint.rgb*flame_lighting(s.p+g.origin.xyz,n,-view,1.).diffuse;
 let ray=reflect(view,n);
 var c=s.paint.rgb*(vec3f(.34,.39,.45)+.14*n.y+sunColor()*.86*sun);
 if kind<.5||abs(kind-2.)<.5 {
   let gloss=select(.052,.29,kind>1.);
   c+=mix(vec3f(.12,.16,.21),vec3f(.51,.69,.89),sat(.45+.72*ray.y))*gloss;
   c+=sunColor()*direct*.67*pow(sat(dot(ray,g.sun.xyz)),48.);
 }
 if at_night(){
    c=s.paint.rgb*(vec3f(.003,.005,.009)+street_lux(s.p+g.origin.xyz,n));
    if kind>2.5 {
       c=select(vec3f(3.8,.013,.003),vec3f(3.6,3.15,2.28),s.local.z>0.);
    }
 }else if kind>2.5{c+=s.paint.rgb*mix(2.4,.37,g.sun.w);}
 return tonemap(fog(c,s.p));
}

// One tapered pool on the road and two pairs of small luminous lenses.
// The same body quaternion carries all five quads around bends and grades.
@vertex fn headlights_vs(@builtin(vertex_index) vid:u32,
 @location(0) center:vec3f,@location(1) q:vec4f,@location(2) tint:vec3f,@location(3) nose:f32)->Surface{
 let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
 let i=vid/6u;
 let uv=corner[vid%6u];
 let anchor=center-g.origin.xyz;
 let dist=distance(anchor,g.eye.xyz);
 let front=i<3u;
 let side=select(-1.,1.,(i%2u)==0u);
 let sign_z=select(-1.,1.,front);
 let scale=1.-smoothstep(1100.,1350.,dist);
 let width=select(.73,.94,nose>2.64);
 let height=select(.65,.9,nose>2.64);
 let radius=clamp(.32+dist*.0016,.32,.66);
 var local=vec3f(side*width+uv.x*radius,height+(uv.y-.5)*radius*1.58,sign_z*(nose+.055));
 if i==0u {local=vec3f((1.25+uv.y*2.6)*uv.x,.11,nose+uv.y*16.);}
 let p=anchor+car_rot(q,local)*scale;
 let facing=dot(car_rot(q,vec3f(0.,0.,sign_z)),normalize(g.eye.xyz-anchor));
 let glow=select(vec3f(1.,.025,.008),vec3f(1.,.928,.767),front);
 return Surface(g.vp*vec4f(p,1.),p,vec3f(0.,1.,0.),vec4f(glow,scale),vec3f(uv,facing),f32(i),vec2f(dist,width));
}
@fragment fn headlights_fs(s:Surface)->@location(0) vec4f{
 let uv=s.local.xy;
 var a=0.;
 if s.part<.5 {
    let spread=.34+1.56*uv.y;
    let x=(1.25+uv.y*2.6)*abs(uv.x);
    let lobes=exp(-sq((x-s.occlusion.y)/spread));
    a=.52*lobes*(1.-smoothstep(.02,1.,uv.y))*smoothstep(0.,.08,uv.y);
    a*=1.-smoothstep(500.,950.,s.occlusion.x);
 }else{
    let d=length(vec2f(uv.x,uv.y*2.-1.));
    a=(1.-smoothstep(.41,1.,d))*smoothstep(-.02,.24,s.local.z);
 }
 return vec4f(s.paint.rgb,sat(a)*s.paint.a);
}
