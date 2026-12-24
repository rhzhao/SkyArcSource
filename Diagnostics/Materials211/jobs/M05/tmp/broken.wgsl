// M05 · Materials 211 vegetation. Complete FP32 rewrite of grove.wgsl.
// Same entry points, Surface layout, atlas sites, shadow queries and
// output as Build 210. One change in coverage: each card is cut to the
// trapezoid of its atlas tile that can return any alpha, so fragments
// that tree_fs would always discard are no longer rasterized.

// Terrain xy carries the horizon mask and zw the day and evening
// canopy masks. Suppress the latter before the tiles stream out.
fn grove_occlusion(c:vec4f,p:vec3f)->f32{
    // Both layers are baked solar shadows. Twilight has no direct sun, so
    // no horizon or canopy shadow. Night keeps its previous payload.
    if no_direct_sun() && !at_night() {return 0.;}
    let layers=select(c.yw,c.xz,g.sun.w>.5);
    let dist=length(p-g.origin.xyz-g.eye.xyz);
    let reach=smoothstep(360.,620.,dist)*(1.-smoothstep(2880.,4540.,dist));
    return layers.x+(1.-layers.x)*layers.y*reach;
}
// The card of a tree is the parallelogram uv in [-1,1]x[0,1]. Position,
// crown coordinate and atlas coordinate are all affine in uv, including
// the wind offset once it is written as the linear interpolant between
// the original corner values. Any convex sub-quad therefore rasterizes
// exactly the attributes of the full card at each covered pixel.
// Returns the atlas st of corner c ((-1|1),(0|1)) after the cut.
fn grove_trim(row:u32,c:vec2f,floor_y:f32)->vec2f{
    let edge=GROVE_TRIM_X[row];
    let span=GROVE_TRIM_Y[row];
    // Boughs only cover st.y>=.21. Clip the cut to the same band.
    let y0=max(span.x,floor_y);
    let y=select(y0,max(span.y,y0),c.y>.5);
    let t=(y-span.x)/max(span.y-span.x,.0001);
    return vec2f(select(mix(edge.x,edge.z,t),mix(edge.y,edge.w,t),c.x>0.),y);
}
// Foliage instances use one 44-byte record rather than eight 44-byte
// vertices and twelve indices. Atlas tiles 0..35 show elevation; 36..71
// show the very same trees from above, including the asymmetrical stems.
@vertex fn grove_vs(v:MeshIn,@builtin(vertex_index) i:u32)->Surface {
    let root=v.p-g.origin.xyz;
    let eye=g.eye.xyz-root;
    let d2=dot(eye,eye);
    let h=v.n.x;
    let radius=v.n.y;
    let overhead=i>=6u && i<12u;
    let close=i>=12u;
    let reach=select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*v.c.z);
    let rise=eye.y*eye.y;
    let branch_range=min(282.,h*17.)*(.68+.32*v.c.z);
    // Whole-instance stochastic thinning prevents vertex-by-vertex
    // stretching at altitude or when crossing tile boundaries.
    if d2>reach*reach || (close && d2>branch_range*branch_range) || (overhead && rise<d2*.008) ||
      (!overhead && rise>d2*.972) {
        return Surface(vec4f(0.,0.,-1.,1.),root,v.n,v.c,v.p,2.,vec2f(0.));
    }
    // Blend into a filtered 12 x 14 projection as the tree falls
    // below 38 pixels. No extra texture access outside the transition.
    let fov=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
    let pixels=h*g.size.y*.5*fov*inverseSqrt(max(1.,d2));
    let filtered=1.-smoothstep(13.,38.,pixels);
    let tile=v.c.x+select(0.,36.,overhead);
    // The full tile alone while it is the only one sampled, else the
    // union with the small tile. Both cuts contain every texel footprint.
    let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),
                               vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
    let st=grove_trim(u32(tile)+select(0u,72u,filtered>0.),corner[i%6u],select(0.,.21,close));
    let across=st.x*2.-1.;
    let angle=crown_angle(v.p);
    let right=vec2f(eye.z,-eye.x)*inverseSqrt(max(.0001,dot(eye.xz,eye.xz)));
    var offset=vec3f(right.x*across*radius,h*st.y,right.y*across*radius);
    // Elevation card: tip runs 0..1 and tip^2 equals tip at both corners.
    var bend=st.y;
    // Near trees gain two rooted, yawed and inclined lateral bough
    // layers. Trim their trunks so the tree has a single visible base.
    if close {
        let side=select(-1.,1.,i>=18u);
        let turn=right*vec2f(.50,.50)+side*.866*vec2f(-right.y,right.x);
        let bough=turn*across*radius*.89;
        let lean=right*side*st.y*radius*.14;
        offset=vec3f(bough.x+lean.x,st.y*h*.92,bough.y+lean.y);
        // Corners at tip .21 and 1 carry .0441 and 1.
        bend=.0441+(st.y-.21)*(.9559/.79);
    }
    if overhead {
        let crown=rotate(vec2f(across,st.y*2.-1.)*radius,angle);
        let tip=select(.625,.49,h<4.);
        offset=vec3f(crown.x,h*tip,crown.y);
        bend=tip*tip;
    }
    let phase=v.p.x*.049+v.p.z*.082+g.eye.w*(1.47+.54*g.climate.x);
    let wave=sin(g.eye.w*.89+.016*v.p.x-.019*v.p.z);
    let wind=(sin(phase)+.37*wave)*(1.+g.climate.x*.66);
    let flex=wind*min(.28,h*.023)*bend;
    offset+=vec3f(flex,0.,flex*(.23+.11*wave));
    let shade=select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5);
    let p=root+offset;
    // Interpolate a position in the unit crown, not corner normals that
    // rotate with the camera. All four cards share the same ellipsoid.
    let center=select(.61,.48,h<4.);
    let halfHeight=h*select(.445,.52,h<4.);
    let unit=vec3f(offset.x/radius,(offset.y-center*h)/halfHeight,offset.z/radius);
    return Surface(g.vp*vec4f(p,1.),p,unit,vec4f(st,v.n.z,shade),v.p,tile+filtered*.5,vec2f(radius,halfHeight));
}
@fragment fn tree_fs(s:Surface)->@location(0) vec4f {
    // Alpha cut first. One fetch, or two only inside the LOD transition.
    let tile=floor(s.part);
    let filtered=fract(s.part)*2.;
    let full=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+
        s.paint.xy*vec2f(127.,111.)+.5)/1024.;
    let small=(vec2f(1.+tile*14.,1009.)+s.paint.xy*vec2f(12.,14.))/1024.;
    var leaf=textureSampleLevel(grove_atlas,repeat_samp,select(full,small,filtered>=1.),0.);
    if filtered>0. && filtered<1.{
        leaf=mix(leaf,textureSampleLevel(grove_atlas,repeat_samp,small,0.),filtered);
    }
    if leaf.a<.415 {discard;}
    // Pigment of the premultiplied texel, shared by all periods.
    let rgb=leaf.rgb/leaf.a;
    let k=s.paint.z;
    let raw=rgb*rgb;
    let lightness=dot(raw,vec3f(.25,.59,.16));
    let moss=vec3f(.68,.96,.56)*lightness;
    let leafColor=mix(raw,moss,.41)*mix(vec3f(.33,.49,.54),vec3f(.56,.53,.39),k)
        / (1.+2.8*lightness);
    // Reconstruct the visible ellipsoid surface along the viewing ray.
    // Its gradient points outwards in world space at every camera angle.
    let scale=s.occlusion.xyx;
    let toward=g.eye.xyz-s.p;
    let view=normalize(toward/scale);
    let lateral=s.n-view*dot(s.n,view);
    let point=lateral+view*sqrt(max(.025,1.-dot(lateral,lateral)));
    // Elevation cards carry actual stem height. The overhead card lies
    // flat, so derive height from its reconstructed crown instead.
    let level=select(s.n.y,point.y,tile>=36.);
    let pigment=leafColor*mix(.44,1.,smoothstep(-.94,.09,level));
    if at_night(){return tonemap(fog(pigment*vec3f(.014,.036,.078)*(.71+.29*point.y),s.p));}
    let n=normalize(point/scale);
    let height=sat(.54+.46*point.y);
    let sky=vec3f(.174,.225,.272)*(.76+.24*sat(n.y))+.051;
    let larch=smoothstep(.69,.92,k)*smoothstep(.41,.76,height);
    let warm=mix(pigment,pigment*vec3f(1.42,1.06,.77),larch);
    // Afterglow: no direct sun, sky fill only.
    if afterglow(){
        let ambient=late_fill()*sky*(1.-twilight()*.12);
        return tonemap(fog(warm*ambient*(.73+.41*height),s.p));
    }
    let d=length(toward);
    let pos=s.p+g.origin.xyz+(point-s.n)*scale;
    // Sun mask. The baked crown term is at least .04, cloud shade is
    // never zero, so only the aircraft shadow can zero it. A zero mask
    // makes every later factor irrelevant: skip their texture and
    // hardware queries without changing the product.
    var mask=(1.-.96*s.paint.w)*sun_visibility(pos)*flight_sun(pos-g.origin.xyz);
    if mask!=0. {
        if g.optics.x>.5 {mask*=town_sun(pos,d);}
        else {mask*=district_shadow(pos-g.origin.xyz);}
        if d<620. {mask*=canopy_visibility(pos,d,s.local);}
    }
    // Key with wrap, backlit rim through the crown edge, sky fill.
    let incidence=dot(n,g.sun.xyz);
    let key=sq(sat((incidence+.28)/1.28))*.52+.69*sat(incidence);
    let back=sat(dot(-normalize(toward),g.sun.xyz));
    let dapple=.76+.46*noise(pos.xz*.69+vec2f(.24*pos.y));
    let rim=(.24+.76*sat(dot(lateral,lateral)))*back*back*height;
    let dusk=twilight();
    let light=key*(1.+.46*(1.-g.sun.w)+.42*dusk)*dapple+sat(-incidence)*.095*(1.-.82*dusk);
    let fill=late_fill()*sky*(1.-dusk*(.55-.34*sat(incidence*mask)));
    let lit=warm*(sunColor()*mask*(light+vec3f(.49,.32,.105)*rim)+fill)*(.73+.41*height);
    return tonemap(fog(lit,s.p));
}

// Generated by bench/render025/M05/trim.py from grove.rgba8 sha256
// 4f9bdfe926e65f4a2c7256f4d742b9f696afabede9115b4ca5fe565532c3c14f
// margin 0.75 texel beyond the bilinear footprint. Rows 0..71 full
// tile only, 72..143 full and 12x14 tile together. x: left/right edge at
// bottom (xy) and top (zw). y: bottom and top of the card in st space.
const GROVE_TRIM_X=array<vec4f,144>(
    vec4f(0.1222,0.9272,0.1122,0.9272),vec4f(0.057,0.9745,0.057,0.9745),vec4f(0.0261,0.8485,0.1482,0.8485),vec4f(0.0177,0.9508,0.0177,0.9508),vec4f(0.0413,0.9103,0.0413,0.8249),vec4f(0.0492,0.9823,0.0492,0.9823),
    vec4f(0.0255,0.8495,0.0255,0.9065),vec4f(0.0236,0.9587,0.109,0.9587),vec4f(0.0728,0.9823,0.0728,0.9823),vec4f(0.0177,0.9841,0.0177,0.7171),vec4f(0.0649,0.9823,0.0649,0.9823),vec4f(0.12,0.9823,0.12,0.9823),
    vec4f(0.0276,0.9844,0.1416,0.7566),vec4f(0.0807,0.9823,0.0807,0.9823),vec4f(0.2837,0.9272,0.0589,0.9272),vec4f(0.2284,0.9823,0.1782,0.9823),vec4f(0.0177,0.8642,0.0177,0.8642),vec4f(0.0177,0.9036,0.0177,0.9036),
    vec4f(0.2314,0.9745,0.1399,0.9745),vec4f(0.0878,0.9823,0.0102,0.9823),vec4f(0.057,0.943,0.057,0.943),vec4f(0.1122,0.986,0.1122,0.5729),vec4f(0.0177,0.9193,0.0177,0.9193),vec4f(0.0334,0.88,0.0334,0.88),
    vec4f(0.0177,0.9823,0.0177,0.9823),vec4f(0.0342,0.9351,0.1155,0.9351),vec4f(0.0113,0.9752,0.0364,0.8044),vec4f(0.0334,0.9823,0.0334,0.9823),vec4f(0.057,0.795,0.057,0.9524),vec4f(0.0599,0.9823,0.1475,0.9823),
    vec4f(0.0344,0.9823,0.248,0.9823),vec4f(0.0492,0.9115,0.0492,0.9115),vec4f(0.0649,0.9936,0.0649,0.9508),vec4f(0.0492,0.943,0.0492,0.943),vec4f(0.1996,0.9282,0.1141,0.7887),vec4f(0.1983,0.8878,0.1145,0.8878),
    vec4f(0.1122,0.8854,0.1122,0.9463),vec4f(0.057,0.9745,0.057,0.9745),vec4f(0.0584,0.8485,0.1172,0.8485),vec4f(0.0177,0.9941,0.0177,0.8658),vec4f(0.0015,0.8327,0.0822,0.9224),vec4f(0.0492,0.9823,0.0492,0.9823),
    vec4f(0.0255,0.8929,0.0255,0.8589),vec4f(0.0315,0.9918,0.0955,0.9068),vec4f(0.0728,0.9823,0.0728,0.9823),vec4f(0.0177,0.9115,0.0177,0.9115),vec4f(0.0153,0.9823,0.1673,0.9823),vec4f(0.12,0.9823,0.12,0.9823),
    vec4f(0.0453,0.9813,0.0892,0.781),vec4f(0.1528,0.9823,0.0249,0.9823),vec4f(0.0446,0.9687,0.2198,0.8814),vec4f(0.1916,0.9823,0.2086,0.9823),vec4f(0.0177,0.7868,0.0177,0.9),vec4f(0.0177,0.9417,0.0177,0.8241),
    vec4f(0.1254,0.9778,0.2204,0.9627),vec4f(0.0413,0.9823,0.0413,0.9823),vec4f(0.057,0.943,0.057,0.943),vec4f(0.1122,0.8485,0.1122,0.9878),vec4f(0.0177,0.9193,0.0177,0.9193),vec4f(0.0334,0.8671,0.0334,0.8831),
    vec4f(0.0177,0.9823,0.0177,0.9823),vec4f(0.0218,0.9351,0.1068,0.9351),vec4f(0.0177,0.9187,0.0177,0.8243),vec4f(0.0024,0.9823,0.0954,0.9823),vec4f(0.057,0.8817,0.057,0.9014),vec4f(0.0064,0.9823,0.224,0.9823),
    vec4f(0.0806,0.9823,0.1974,0.9823),vec4f(0.0492,0.9604,0.0492,0.8549),vec4f(0.0649,0.9603,0.0649,0.9959),vec4f(0.0492,0.9025,0.0492,0.9569),vec4f(0.1358,0.923,0.1358,0.8281),vec4f(0.1358,0.9632,0.1358,0.81),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0625,1.0,0.0625,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0625,1.0,0.0625,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0625,1.0,0.0625,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0625,1.0,0.0625,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),
    vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0),vec4f(0.0,1.0,0.0,1.0)
);
const GROVE_TRIM_Y=array<vec2f,144>(
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0112,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),vec2f(0.0022,0.9798),
    vec2f(0.0743,0.9798),vec2f(0.0202,0.9347),vec2f(0.0382,0.9798),vec2f(0.1193,0.8537),vec2f(0.0563,0.9798),vec2f(0.0923,0.9437),
    vec2f(0.0202,0.9347),vec2f(0.0202,0.9347),vec2f(0.0563,0.9528),vec2f(0.0653,0.9528),vec2f(0.0202,0.8897),vec2f(0.0472,0.9437),
    vec2f(0.0202,0.8987),vec2f(0.0833,0.9618),vec2f(0.0202,0.8446),vec2f(0.0653,0.8627),vec2f(0.0563,0.9257),vec2f(0.0292,0.9167),
    vec2f(0.0292,0.9798),vec2f(0.0653,0.9077),vec2f(0.0202,0.9437),vec2f(0.1824,0.9798),vec2f(0.0653,0.9257),vec2f(0.0202,0.8807),
    vec2f(0.0202,0.9528),vec2f(0.0563,0.9798),vec2f(0.1193,0.9528),vec2f(0.0202,0.8717),vec2f(0.0202,0.9437),vec2f(0.0833,0.9437),
    vec2f(0.0382,0.9167),vec2f(0.0202,0.9618),vec2f(0.0382,0.8537),vec2f(0.0202,0.9528),vec2f(0.0202,0.9437),vec2f(0.0202,0.8717),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,0.9465),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,0.9465),vec2f(0.0,0.9465),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0535,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,0.9465),vec2f(0.0,1.0),vec2f(0.0,1.0),
    vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,0.9465),vec2f(0.0,1.0),vec2f(0.0,1.0),vec2f(0.0,0.9465)
);
