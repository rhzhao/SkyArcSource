
// SKY259_C05. One lookup that settles full light or full mountain shadow for
// every fraction inside a 64 m cell. Rows 0..3072 of ridge_mask are unchanged.
// The rows below hold, per sun, min and 65535-max of the 5x5 posts q can touch
// (q in 4c..4c+3, plus one). A zero texel can therefore never settle a point.
// Units are 1/12 m: 0.25 m is 3 and 2.25 m is 27. Half a unit (42 mm) on each
// side covers all rounding in the original decode and interpolation.
fn c05_settled(q:vec2i,y:f32)->f32{
 if any(textureDimensions(ridge_mask,0)!=vec2u(3073u,3457u)) {return -1.;}
 let c=q>>vec2u(2u);
 let far=c.y>=384;
 let at=vec2i(c.x+select(768,0,g.sun.y>.5)+select(0,1536,far),
              3073+c.y-select(0,384,far));
 let e=round(textureLoad(ridge_mask,at,0)*255.);
 let low=dot(e.rg,vec2f(256.,1.));
 let high=65535.-dot(e.ba,vec2f(256.,1.));
 let u=(y+512.)*12.;
 // NaN fails both tests and keeps the original path.
 if high<65535. && high<=u+2.5 {return 0.;}
 if low>0. && low>=u+27.5 {return 1.;}
 return -1.;
}
