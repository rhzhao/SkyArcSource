
// City pages that change shape gradually, see morph.rs. With an amount of 0
// every value equals that of facade_vs, or settlement_vs on page 00.
struct FacadeMorph {
 @location(0) p:vec3f, @location(1) normal_material:vec4i,
 @location(2) u:f32, @location(3) vw:vec2i, @location(5) change:vec3u,
}
struct SurveyMorph {
 @location(0) p:vec3f, @location(1) type_normal:vec4i, @location(2) u:f32,
 @location(3) vw:vec2i, @location(4) info:f32, @location(5) change:vec3u,
}
// Per group: amount, and amount times metres per unit of the step.
@group(2) @binding(1) var<storage,read> morph_amount:array<vec2f>;
fn morph_place(packed:Survey,change:vec3u)->Surface{
 var v=unpack_survey(packed);
 let slot=change.y>>16u;
 if slot!=0u {
    let now=morph_amount[slot];
    let step=vec3i(bitcast<i32>(change.x<<16u)>>16u,bitcast<i32>(change.x)>>16u,bitcast<i32>(change.y<<16u)>>16u);
    v.p=packed.p+vec3f(step)*now.y;
    if now.x>0. && change.z!=0u {
       let goal=vec3f((vec3u(change.z)>>vec3u(0u,10u,20u))&vec3u(1023u))/512.;
       let mixed=mix(sqrt(max(v.c.xyz,vec3f(0.))),goal,now.x);
       v.c=vec4f(mixed*mixed,v.c.w);
    }
 }
 return place(v);
}
@vertex fn facade_morph_vs(a:FacadeMorph)->Surface{
 return morph_place(Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w)),a.change);
}
@vertex fn settlement_morph_vs(a:SurveyMorph)->Surface{
 return morph_place(Survey(a.p,a.type_normal,a.u,a.vw,a.info),a.change);
}
