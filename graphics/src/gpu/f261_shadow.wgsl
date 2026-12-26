// F2 R3: re-evaluate eligibility on each draw, including after vehicle changes.
fn f261_primary()->bool{
 return g.optics.x==1. && g.origin.w==0. && g.canopy_origin.z==0. &&
        g.flap.w==0. && g.seat.z>= -5. && !no_direct_sun();
}
// exact
fn f261_independent(part:f32,tag:f32,nl:f32)->bool{
 if part==4. || (part>=90. && tag==4.) {return true;}
 // Keep a small margin at grazing incidence for dot contraction.
 if part==8. {return nl< -.0001;}
 if part!=3.5 {return false;}
 if tag==47. || tag==49. || tag==51. || tag==52. || tag==53. {return true;}
 let k=round(tag);
 return nl< -.0001 && (k==32. || k==37. || k==59. || k==63.);
}
// certificate
 // The current receiver uses the very same clamped 16 m cell as the reference.
 // RG are outward deviations from BA in groups of 8 steps of 1/12 m. Reject
 // missing (0) and overflowing (255) bounds separately. BA is never modified.
 let packed=round(textureLoad(ridge_mask,q,0)*255.);
 let code=dot(packed.ba,vec2f(256.,1.));
 /*F261_COUNT(18)*/
 if packed.g>0. && packed.g<255. && (code+8.*packed.g)/12.-512.<p.y+.25 {
    /*F261_COUNT(19)*/
    return 0.;
 }
 if packed.r>0. && packed.r<255. && (code-8.*packed.r)/12.-512.>p.y+2.25 {
    /*F261_COUNT(20)*/
    return 1.;
 }
 /*F261_COUNT(21)*/
 let h=vec4f(code/12.-512.,horizon_height(q+vec2i(1,0)),
             horizon_height(q+vec2i(0,1)),horizon_height(q+vec2i(1)));
