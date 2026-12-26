
// C6 r2: district pages with constant attributes read from the first corner.
struct KeyOut {
 @builtin(position) clip:vec4f, @location(0) p:vec3f, @location(1) @interpolate(flat) n:vec3f,
 @location(2) @interpolate(flat) paint:vec4f, @location(3) local:vec3f,
 @location(4) @interpolate(flat) part:f32, @location(5) road:vec2f,
}
@vertex fn facade_key_vs(a:Facade)->KeyOut{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 let s=place(unpack_survey(packed));
 return KeyOut(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
// Roads and ribbons carry two values along the face, every other material none.
fn key_surface(s:KeyOut)->Surface{
 let along=s.paint.w>=24. && s.paint.w<=27.;
 // Occlusion is zero on these pages. Written with the part, so that the
 // compiler cannot regroup the code behind it, see pages.rs.
 return Surface(s.clip,s.p,s.n,vec4f(select(s.paint.xy,s.road,along),s.paint.zw),s.local,s.part,vec2f(s.part-3.5));
}
