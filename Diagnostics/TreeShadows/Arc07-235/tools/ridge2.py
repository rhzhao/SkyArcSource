from patchlib import change,Path
def block(f,start,end,s):
 t=Path(f).read_text()
 change(f,t[t.index(start):t.index(end,t.index(start))],s)
h="src/world/lighting/horizon.rs"
block(h,'//! Four 8-bit','//! All positions','''//! Two big-endian heights in four channels. Decode each neighbour before
//! filtering to avoid hardware rounding of the high byte at a carry.
//!
''')
change(h,'''            let incoming = rays[k] + f * (rays[k + 1] - rays[k]);''','''            // A missing ray has no geometric height. At the edge of the
            // domain keep the valid sample, and never propagate an
            // interpolated receiver value back into the sweep.
            let (a, b) = (rays[k], rays[k + 1]);
            let incoming = if a == EMPTY || b == EMPTY {
                a.max(b)
            } else {
                a + f * (b - a)
            };''')
change(h,'''            let a = here + (prev - here) * (0.5 * f);
            let b = here + (next - here) * (0.5 - 0.5 * f);''','''            let mut a = here + (prev - here) * (0.5 * f);
            let mut b = here + (next - here) * (0.5 - 0.5 * f);
            // Preserve an isolated summit in the closest ray. The second
            // ray still samples its flank. Do not widen ordinary slopes.
            if here > prev.max(next) {
                if f < 0.5 {
                    a = here;
                } else {
                    b = here;
                }
            }''')
change(h,'''    fn byte_carries_are_linear() {''','''    fn single_post_and_flat_water() {
        let n = 65;
        for sign in [-1., 1.] {
            let mut out = vec![[0; 4]; n * n];
            let mut h = vec![-8.; n * n];
            let sun = Vec3::new(sign * 0.25, 0.15, -1.).normalize();
            sweep(&h, n, sun, &mut out, 2);
            assert!(out.iter().all(|&p| decode(p, 2) < 0.));
            // Halfway between two rays, 80 m above sea, on an otherwise
            // submerged post grid. At least one of the two flanking
            // receivers must catch its shadow 400 m down-sun.
            h[32 + n] = 80.;
            sweep(&h, n, sun, &mut out, 2);
            let z = 26;
            let x = (32.0 - sign * 6.25) as usize;
            let top = (x..=x + 1)
                .map(|c| decode(out[c + z * n], 2))
                .fold(EMPTY, f32::max);
            assert!((top - 20.).abs() < 0.05, "top={top}");
        }
    }

    #[test]
    fn byte_carries_are_linear() {''')
f="shaders/common.wgsl"
block(f,'// Height of the incoming','fn district_shadow','''// Keep the two solar channels independent. Integer loads and rounding
// before reconstruction avoid high-byte filtering error at steep coasts.
fn horizon_height(q:vec2i)->f32{
 let bytes=textureLoad(ridge_mask,q,0);
 let packed=select(bytes.ba,bytes.rg,g.sun.y>.5);
 return dot(round(packed*255.),vec2f(256.,1.))/12.-512.;
}
fn horizon_coverage(p:vec3f,water:bool)->f32{
 if no_direct_sun() || any(abs(p.xz)>vec2f(24576.)){return 0.;}
 let edge=f32(textureDimensions(ridge_mask,0).x-1u);
 if edge<1.{return 0.;}
 let uv=clamp(p.xz*(edge/49152.)+.5*edge,vec2f(0.),vec2f(edge-.001));
 let q=vec2i(uv);
 let f=fract(uv);
 let h=vec4f(horizon_height(q),horizon_height(q+vec2i(1,0)),
             horizon_height(q+vec2i(0,1)),horizon_height(q+vec2i(1)));
 // Do not let the depth of an adjacent empty sea sample shorten a
 // peninsula's shadow. A solid hillside instead follows its own plane.
 if water {
    let o=smoothstep(vec4f(.25),vec4f(2.25),h-vec4f(p.y));
    return mix(mix(o.x,o.y,f.x),mix(o.z,o.w,f.x),f.y);
 }
 let y=mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);
 return smoothstep(.25,2.25,y-p.y);
}
fn horizon_shadow(p:vec3f)->f32{return horizon_coverage(p,false);}
''')
block('shaders/sun.wgsl','// Buildings can rise','@group(0) @binding(8)','''// Sample the actual receiver height. The old coarse city ceiling
// skipped narrow ridges between consecutive exponential probes.
fn ridge_eclipse(p:vec3f)->f32{return horizon_shadow(p);}

''')
f="src/world/reflection.rs"
block(f,'        // Append two conservative','        // Two 18-bit','''        // Keep the city's paving lookup at the same tail offset. The
        // sunward sweep supersedes the old coarsely estimated ceilings.
        data.resize(grid_start + 128 * 128, [0.; 4]);
''')
block(f,'// Each translated 64 m','#[test]\nfn sun_corridors','')
f='shaders/scene.wgsl'
change(f,'1.19+1.08*dusk','1.19+.64*dusk')
change(f,'fn water_shadow(p:vec3f,depth:f32)','fn water_shadow(p:vec3f)')
change(f,''' var shade=horizon_shadow(p);
 if depth<28. && shade<1. && all(abs(p.xz)<vec2f(24560.)){
    for(var i=0;i<4;i++){''',''' var shade=horizon_coverage(p,true);
 // Wave-grid depth is interpolated over long edges in the distance.
 // Use the actual survey at this receiver for the short shoreline test.
 if shade<1. && all(abs(p.xz)<vec2f(24544.)) && p.y-bed(p.xz)<60. {
    for(var i=0;i<5;i++){''')
change(f,'water_shadow(p,p.y-bed(p.xz))','water_shadow(p)')
change(f,'water_shadow(g.origin.xyz+s.p,depth)','water_shadow(g.origin.xyz+s.p)')
change(f,'fn vessel_sun(p:vec3f)','fn vessel_sun(p:vec3f,bias:f32)')
change(f,'if header.x==0.{return 1.;}','if header.x==0. || p.y>header.w || p.y< -4.{return 1.;}')
change(f,'-.018/blocks[FLEET+1u+slot].w);','-.018/blocks[FLEET+1u+slot].w-bias/256.);')
change(f,'    if s.part==7. {vis*=1.-.97*water_shadow(p);}', '''    if s.part==7. {vis*=1.-.97*water_shadow(p);}
    let afloat=s.part==5. || (s.part>=70. && s.part<84.) || s.part==6. || s.part==87.;
    if (afloat || s.part==90.) && vis>.0 {vis*=1.-.97*horizon_shadow(p);}
    if (base || afloat || architectural_surface(s.part)) && vis>.0 {
       // Slope bias for receivers on the hull itself, none on the coast.
       let bias=select(0.,1.7-1.1*sat(dot(n,g.sun.xyz)),afloat);
       vis*=vessel_sun(p,bias);
    }''')
change(f,'      vis*=1.-.97*s.paint.w;','      vis*=1.-.97*max(s.paint.w,horizon_shadow(p));')
change(f,'''    vis*=vessel_sun(water_world);
    if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}''','''    vis*=vessel_sun(water_world,0.);
    vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);''')
change(f,' let ridge_shadow=max(s.paint.w,horizon_shadow(p));',''' let ridge_shadow=max(s.paint.w,horizon_shadow(p));
 if !nosun && p.y>= -4. && p.y<60. {city*=vessel_sun(p,0.);}'''.replace('city*=','rock*='))
change(f,' if !nosun && p.y>= -4. && p.y<60. {rock*=vessel_sun(p,0.);}', ' let hull=select(1.,vessel_sun(p,0.),!nosun && p.y>= -4. && p.y<60.);'.replace('let hull=select(1.,vessel_sun(p,0.),!nosun && p.y>= -4. && p.y<60.);','var hull=1.;\n if !nosun && p.y>= -4. && p.y<60. {hull=vessel_sun(p,0.);}'))
change(f,'*city;\n    cloud=', '*city*hull;\n    cloud=')
change('shaders/grove.wgsl','var mask=(1.-.96*s.paint.w)*sun_visibility(pos)','var mask=(1.-.96*max(s.paint.w,horizon_shadow(pos)))*sun_visibility(pos)')
