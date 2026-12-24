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
    let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),
                               vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
    var uv=corner[i%6u];
    let angle=crown_angle(v.p);
    let right=vec2f(eye.z,-eye.x)*inverseSqrt(max(.0001,dot(eye.xz,eye.xz)));
    var offset=vec3f(right.x*uv.x*radius,h*uv.y,right.y*uv.x*radius);
    var tip=uv.y;
    // Near trees gain two rooted, yawed and inclined lateral bough
    // layers. Trim their trunks so the tree has a single visible base.
    if close {
        let side=select(-1.,1.,i>=18u);
        let turn=right*vec2f(.50,.50)+side*.866*vec2f(-right.y,right.x);
        uv.y=.21+.79*uv.y;
        tip=uv.y;
        let bough=turn*uv.x*radius*.89;
        let lean=right*side*uv.y*radius*.14;
        offset=vec3f(bough.x+lean.x,uv.y*h*.92,bough.y+lean.y);
    }
    if overhead {
        let crown=rotate(vec2f(uv.x,uv.y*2.-1.)*radius,angle);
        tip=select(.625,.49,h<4.);
        offset=vec3f(crown.x,h*tip,crown.y);
    }
    let phase=v.p.x*.049+v.p.z*.082+g.eye.w*(1.47+.54*g.climate.x);
    let wave=sin(g.eye.w*.89+.016*v.p.x-.019*v.p.z);
    let wind=(sin(phase)+.37*wave)*(1.+g.climate.x*.66);
    let flex=wind*min(.28,h*.023)*tip*tip;
    offset+=vec3f(flex,0.,flex*(.23+.11*wave));
    let tile=v.c.x+select(0.,36.,overhead);
    let st=vec2f(uv.x*.5+.5,uv.y);
    // Blend into a filtered 12 x 14 projection as the tree falls
    // below 38 pixels. No extra texture access outside the transition.
    let fov=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
    let pixels=h*g.size.y*.5*fov*inverseSqrt(max(1.,d2));
    let filtered=1.-smoothstep(13.,38.,pixels);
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

