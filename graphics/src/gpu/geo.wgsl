
// B01 diag4. Experiment only. What a fragment of the city belongs to:
// 0 other, 1 wall, 2 tiled roof, 3 level face of a building material,
// 4 street, paving, lawn or river, 5 pool, fountain or lamp, 6 level part 1
// (also airport slabs, so no arm replaces it).
// .58 is the limit that district_paving() uses for walls. Undersides are walls.
const GEO_WALL=vec3f(.80,.05,.60);
const GEO_ROOF=vec3f(.05,.70,.75);
const GEO_LEVEL=vec3f(.10,.25,.90);
const GEO_LOW=vec3f(.55,.05,.95);
const GEO_GROUND=vec3f(.30,.70,.05);
const GEO_SPECIAL=vec3f(.85,.75,.05);
const GEO_SLAB=vec3f(.90,.30,.05);
fn geo_class(part:f32,info:f32,up:f32)->u32{
 if part==3.5 {
    let k=round(info);
    if (k>=24.&&k<=28.)||k==31.||k==46.||k==48.||k==50.||(k>=65.&&k<=67.) {return 4u;}
    if k==47.||k==49.||(k>=51.&&k<=53.) {return 5u;}
    if k==60. {return 2u;}
    return select(1u,3u,up>=.58);
 }
 if part==1.||part==8.||part==9. {
    if up<.58 {return 1u;}
    return select(3u,6u,part==1.);
 }
 return 0u;
}
// Map of the classes. A level face within 3 m of the ground may be a plaza.
fn geo_code(k:u32,p:vec3f)->vec3f{
 if k==1u {return GEO_WALL;}
 if k==2u {return GEO_ROOF;}
 if k==3u {
    if p.y-bed(p.xz)<3. {return GEO_LOW;}
    return GEO_LEVEL;
 }
 if k==4u {return GEO_GROUND;}
 if k==5u {return GEO_SPECIAL;}
 return GEO_SLAB;
}
// Reads every varying, so the pipeline has to keep the outputs of the vertex
// stage. The compiler cannot know that the sum never has this value.
fn geo_keep(s:Surface)->vec3f{
 let v=dot(s.p+s.n+s.local,vec3f(1.))+dot(s.paint,vec4f(1.))+s.part+s.occlusion.x+s.occlusion.y;
 return select(GEO_WALL,vec3f(v),v==-12345.678);
}
