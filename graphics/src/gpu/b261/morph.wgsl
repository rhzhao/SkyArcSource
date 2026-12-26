
// City pages that change shape gradually, see morph.rs. With an amount of 0
// every value equals that of facade_vs.
struct FacadeMorph {
 @location(0) p:vec3f, @location(1) normal_material:vec4i,
 @location(2) u:f32, @location(3) vw:vec2i, @location(4) change:vec3u,
}
@group(2) @binding(1) var<storage,read> morph_amount:array<f32>;
@vertex fn facade_morph_vs(a:FacadeMorph)->Surface{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 var v=unpack_survey(packed);
 let slot=a.change.y>>16u;
 if slot!=0u {
    let t=morph_amount[slot];
    let step=vec3f(unpack2x16float(a.change.x),unpack2x16float(a.change.y&0xffffu).x);
    v.p=a.p+step*t;
    if t>0. && a.change.z!=0u {
       let goal=vec3f((vec3u(a.change.z)>>vec3u(0u,10u,20u))&vec3u(1023u))/512.;
       let mixed=mix(sqrt(max(v.c.xyz,vec3f(0.))),goal,t);
       v.c=vec4f(mixed*mixed,v.c.w);
    }
 }
 return place(v);
}
