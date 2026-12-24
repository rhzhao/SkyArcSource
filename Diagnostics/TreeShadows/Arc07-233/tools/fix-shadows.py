from pathlib import Path
D=Path(__file__).resolve().parents[1]
def edit(f, *repls):
 p=D/'work'/'graphics'/f
 s=p.read_text()
 for a,b in repls:
  assert s.count(a)==1,(f,a)
  s=s.replace(a,b)
 p.write_text(s)
edit("shaders/grove.wgsl",
('4540.,5400.', '4540.,5180.'),
('// Filter the very same side','''// All passes, including the mirror, use the same thinning rule as the
// rendered instance. Do not leave a shadow after its caster disappears.
fn grove_reach(h:f32,variant:f32)->f32 {
    return select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant);
}

// Filter the very same side'''),
('fn avenue_alpha(tile:f32,uv:vec2f)->f32 {','''fn avenue_alpha(tile:f32,uv:vec2f,detail:f32)->f32 {
    if detail>0. {
        let full=vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+uv*vec2f(127.,111.)+.5;
        let alpha=textureSampleLevel(grove_atlas,repeat_samp,full/1024.,0.).a;
        if detail>=1. {return alpha;}
        let small=vec2f(1.+tile*14.,1009.)+uv*vec2f(12.,14.);
        return mix(textureSampleLevel(grove_atlas,repeat_samp,small/1024.,0.).a,alpha,detail);
    }'''),
('fn avenue_opacity(p:vec3f,owner:vec3f)->f32 {','fn avenue_opacity(p:vec3f,owner:vec3f,detail:f32)->f32 {'),
('let x=dot(d,right.xyz)/r;', '''// grove_vs and A1 leaf_vs use (sun.z, -sun.x). The binning
        // axis is its negative. Keep asymmetric crowns facing the light.
        let x= -dot(d,right.xyz)/r;'''),
('if abs(x)>1.415 {continue;}','''if abs(x)>1.415 {continue;}
        let eye=g.eye.xyz-(stem.xyz-g.origin.xyz);
        let reach=grove_reach(h,info.z);
        let d2=dot(eye,eye);
        if d2>reach*reach {continue;}'''),
('vec2f(.5+.5*x,y));','vec2f(.5+.5*x,y),detail);'),
('36.+info.y,.5+.5*local));','36.+info.y,.5+.5*local,detail));'),
('trans*=1.-.84*alpha;', '''// Soften the last 24 metres of the caster range. Frustum
        // visibility is deliberately not required for a shadow caster.
        let fade=1.-smoothstep((reach-24.)*(reach-24.),reach*reach,d2);
        trans*=1.-alpha*fade;'''),
('return 1.-trans;', '''// Match A1 leaf depth attenuation for ground and canopy receivers.
    return (1.-trans)*select(.82,.53,owner.x<1e5);'''),
('''    let weight=grove_far_weight(dist);
    if weight<=0. {return near;}
    // Near includes both wild and city trees. Add only the complementary
    // fraction, not a second full-strength projected shadow at the handover.
    return max(0.,near-weight*avenue_opacity(p,owner));''','''    let weight=grove_far_weight(dist);
    // Dev uses the full city index even up close, without the forest's
    // 29-stem limit. Only wild plants are in its local canopy pass.
    if !street_in_leaf_pass() {
        return near*(1.-avenue_opacity(p,owner,1.-weight));
    }
    // A1 depth already includes the city. Add only the missing fraction.
    if weight<=0. {return near;}
    return max(0.,near-weight*avenue_opacity(p,owner,0.));'''),
('let reach=select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*v.c.z);','let reach=grove_reach(h,v.c.z);'))
edit('shaders/scene.wgsl',('avenue_opacity(p,vec3f(1e6))','avenue_opacity(p,vec3f(1e6),0.)'))
for s,res in [('shaders/sun.wgsl','false'),('src/apple/lighting.wgsl','true')]:
 edit(s,('fn canopy_visibility(p:',f'fn street_in_leaf_pass()->bool{{return {res};}}\nfn canopy_visibility(p:'))
edit('src/gpu/crowns.rs',('        street: &[Stem],\n',''),('''            for &tree in street {
                insert(tree);
            }''','''            // Street trees live in the city buffer, which has no 29-stem
            // per-cell cap. Never include them a second time here.'''))
edit('src/gpu.rs', ('    street: Vec<[f32; 4]>,','    street: u32,'),('->(w::Buffer,Vec<[f32;4]>,Option<w::Buffer>,Geometry){','->(w::Buffer,u32,Option<w::Buffer>,Geometry){'),('let street = crowns::pack(&city.street_trees);','let street = u32::try_from(city.street_trees.len()).unwrap();'),('let avenues = (!street.is_empty()).then(|| {','let avenues = (street > 0).then(|| {'),('                &self.street,\n',''),('0..self.street.len() as u32','0..self.street'))
