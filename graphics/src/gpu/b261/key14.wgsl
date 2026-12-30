
// Part 3.5 only. Keep actual place(), unpack_survey() and the original
// vertex payload. The road UV and world/local positions stay interpolated.
struct K14Out {
 @builtin(position) clip:vec4f,
 @location(0) p:vec3f,
 @location(1) @interpolate(flat) n:vec3f,
 @location(2) @interpolate(flat) paint:vec4f,
 @location(3) local:vec3f,
 @location(4) @interpolate(flat) part:f32,
 @location(5) road:vec2f,
}
fn k14_pack(s:Surface)->K14Out{
 return K14Out(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
@vertex fn k14_vs(a:Facade)->K14Out{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return k14_pack(place(unpack_survey(packed)));
}
fn k14_surface(s:K14Out)->Surface{
 let along=s.paint.w>=24. && s.paint.w<=27.;
 return Surface(s.clip,s.p,s.n,vec4f(select(s.paint.xy,s.road,along),s.paint.zw),s.local,s.part,vec2f(s.part-3.5));
}
