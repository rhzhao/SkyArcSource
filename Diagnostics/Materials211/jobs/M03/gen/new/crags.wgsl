// M03: crags split into its world-locked core and the footprint fade.
// The core depends on position only, so the 32 m ridge reuses the exact
// value already sampled by the near terrain in the LOD blend band.
struct Crag{body:vec3f,bands:f32,grain:f32,tail:f32}
fn crag_core(p:vec3f)->Crag{
 let t=vec2f(.77*p.x-.64*p.z,.81*p.y+.17*p.x+.072*p.z);
 let warp=noise(p.xz*.011+vec2f(p.y*.004))-.5;
 let q=t+vec2f(warp*14.,5.*warp);
 let fault=noise3(p*vec3f(.017,.016,.013));
 let joint=.54*noise(q*vec2f(.053,.014))+.46*fault;
 let gully=abs(joint-.44);
 let fold=abs(noise(vec2f(q.x*.021+joint*.58,q.y*.087+warp))-.49);
 let scree=noise3(p*.098+vec3f(warp));
 let grain=noise3(p*vec3f(.67,.88,.59));
 let cut=smoothstep(.014,.108,gully);
 let stone=.72+.34*cut+.63*(scree-.5)+.5*(fold-.21);
 let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));
 // A long, tilted gneiss bed cut by two sets of steep joints.
 let bedrock=p.y+.26*p.x-.11*p.z+75.*noise3(p*.0037)+13.*fault;
 let layers=noise(vec2f(.049*bedrock,.007*q.x+fault*.25));
 let splits=abs(noise(vec2f(q.x*.043+warp,.005*p.y))-.49);
 let patina=mix(vec3f(.087,.105,.126),vec3f(.231,.204,.18),smoothstep(.14,.86,.37*layers+.41*joint+.22*fault));
 let ledge=1.-smoothstep(.03,.12,abs(layers-.48));
 return Crag(patina*stone,bands,grain,.72+.33*smoothstep(.012,.095,splits)+.10*ledge);
}
fn crag_finish(k:Crag,foot:f32)->vec3f{
 let fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(k.bands-.5)+.34*(k.grain-.5));
 return k.body*fine*k.tail;
}
