// F2. Only a pure pane reads its light exclusively through the two positive
// incidence factors in facade_glass. A back-facing plaster wall still reads
// sky visibility, as do the wall/frame portions of district_paving.
fn f261_independent(part:f32,tag:f32,nl:f32)->bool{
 if part==4. || (part>=90. && tag==4.) {return true;}
 if part==8. {return nl<=0.;}
 if part!=3.5 {return false;}
 if tag==47. || tag==49. || tag==51. || tag==52. || tag==53. {return true;}
 let k=round(tag);
 return nl<=0. && (k==32. || k==37. || k==59. || k==63.);
}

// Packed rays are still fully dynamic outside the interior of the umbra.
// 'span' is an estimated world-space distance subtended by one raster step,
// bounded by the size of a front-facing step at this depth (no boost from a
// grazing normal). This is a scale for detail, not the diameter of a polygon.
fn f261_scale(s:Surface,footprint:f32)->f32{
 let focal=.5*g.size.y*length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 return min(footprint,1./max(.0001,s.clip.w*focal));
}

// The residual sun remains live: weather, relief, aircraft, trees, ships and
// detail rays still modulate it. Only the building blocker is approximated.
// Keep the original ray at the terrain blend, for low local visibility, and
// on glints, panes, water, the runway or the boundary of a mountain shadow.
fn f261_weight(ridge:f32,span:f32,open:f32,dist:f32,ground:bool)->f32{
 let deep=smoothstep(.991,.9999,ridge);
 let coarse=smoothstep(.18,.39,span);
 let range=select(1.,1.-smoothstep(2940.,3290.,dist),ground);
 let guard=select(smoothstep(.68,.80,open),1.,ground);
 return deep*coarse*range*guard;
}
fn f261_matte(part:f32,tag:f32,n:vec3f)->bool{
 if part==1. {return n.y>=.7;}
 if part==3. || part==9. || part==85. {return true;}
 if part!=3.5 {return false;}
 let k=round(tag);
 if k>=1. && k<=5. {return abs(n.y)>=.58;}
 if k>=31. && k<=35. {return false;}
 return k!=37. && k!=59. && k!=63.;
}
