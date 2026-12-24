// Fixed part=3.5 pages store the integer material in the class byte.

struct Facade {
 @location(0) p:vec3f, @location(1) normal_material:vec4i,
 @location(2) u:f32, @location(3) vw:vec2i,
}
@vertex fn facade_vs(a:Facade)->Surface{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return place(unpack_survey(packed));
}
@vertex fn facade_depth_vs(a:Facade)->@builtin(position) vec4f{
 return g.district*vec4f(a.p-g.origin.xyz,1.);
}
