// The near paths already fade their occlusion to zero. Complement the same
// weight on planar reflections and the low-power path that have no near pass.
fn grove_far_weight(dist:f32)->f32 {
    return select(smoothstep(360.,620.,dist),1.,g.origin.w>.5 || g.optics.x<0.);
}

// Filter the very same side and overhead silhouettes as grove_vs. All atlas
// taps are explicit LOD, including the neighbours of divergent shadow rays.
fn avenue_alpha(tile:f32,uv:vec2f)->f32 {
    let texel=vec2f(1.+tile*14.,1009.)+uv*vec2f(12.,14.);
    return textureSampleLevel(grove_atlas,repeat_samp,texel/1024.,0.).a;
}
fn avenue_opacity(p:vec3f,owner:vec3f)->f32 {
    // Two four-word directories precede the invariant 128² downtown suffix.
    let hdr=arrayLength(&blocks)-16392u+select(4u,0u,g.sun.y>.5);
    let up=blocks[hdr+2u];
    if p.y>=up.w {return 0.;}
    let basis=blocks[hdr+3u];
    if any(abs(basis.xyz-g.sun.xyz)>vec3f(.00001)) {return 0.;}
    let bounds=blocks[hdr];
    let right=blocks[hdr+1u];
    let uv=floor(vec2f(dot(p,right.xyz),dot(p,up.xyz))*basis.w)-bounds.xy;
    if any(uv<vec2f(0.)) || any(uv>=bounds.zw*16.) {return 0.;}
    let cell=vec2u(uv);
    let page=u32(blocks[u32(right.w)+(cell.x>>4u)+u32(bounds.z)*(cell.y>>4u)].x);
    if page==0u {return 0.;}
    let span=blocks[page+(cell.x&15u)+16u*(cell.y&15u)];
    if p.y>=span.z || span.x==span.y {return 0.;}
    let sun=basis.xyz;
    var trans=1.;
    for(var i=u32(span.x);i<u32(span.y);i+=2u){
        let stem=blocks[i];
        let h=stem.w;
        let d=p-stem.xyz;
        if d.y>=h || all(abs(stem.xyz-owner)<vec3f(.01)) {continue;}
        let info=blocks[i+1u];
        let r=info.x;
        let x=dot(d,right.xyz)/r;
        if abs(x)>1.415 {continue;}
        // The side card faces the sun. A positive intersection in front of
        // the receiver is required; walls above the tree receive no shade.
        let t=-dot(d.xz,sun.xz)/dot(sun.xz,sun.xz);
        let y=(d.y+t*sun.y)/h;
        var alpha=0.;
        if abs(x)<1. && t>.04 && y>0. && y<1. {
            alpha=avenue_alpha(info.y,vec2f(.5+.5*x,y));
        }
        let top=(h*select(.625,.49,h<4.)-d.y)/sun.y;
        if top>.04 {
            let local=rotate((d.xz+top*sun.xz)/r,-crown_angle(stem.xyz));
            if all(abs(local)<vec2f(1.)) {
                alpha=max(alpha,.91*avenue_alpha(36.+info.y,.5+.5*local));
            }
        }
        trans*=1.-.84*alpha;
        if trans<.04 {break;}
    }
    return 1.-trans;
}
fn grove_visibility(p:vec3f,dist:f32,owner:vec3f)->f32 {
    if no_direct_sun() {return 1.;}
    let near=canopy_visibility(p,dist,owner);
    let weight=grove_far_weight(dist);
    if weight<=0. {return near;}
    // Near includes both wild and city trees. Add only the complementary
    // fraction, not a second full-strength projected shadow at the handover.
    return max(0.,near-weight*avenue_opacity(p,owner));
}
