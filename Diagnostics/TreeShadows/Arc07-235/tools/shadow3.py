from patchlib import change,Path
import re
def portion(file,a,b,replacement):
 p=Path(file);s=p.read_text();i=s.index(a);j=s.index(b,i+len(a));p.write_text(s[:i]+replacement+s[j:])
# Dev and shared shaders.
portion('shaders/common.wgsl',' // Do not let the depth','\n}\nfn horizon_shadow', ''' // Always compare the four samples independently on water, its banks
 // and at a discontinuity. Never blend an empty ray (-512 m) into a
 // valid caster. On continuous slopes interpolate the incoming plane
 // to avoid shading a receiver with a higher neighbour on the same face.
 let o=smoothstep(vec4f(.25),vec4f(2.25),h-vec4f(p.y));
 let coverage=mix(mix(o.x,o.y,f.x),mix(o.z,o.w,f.x),f.y);
 let low=min(min(h.x,h.y),min(h.z,h.w));
 if water || p.y<=1.5 || low<=-511.9 || low<=p.y-16. {return coverage;}
 let y=mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);
 let coherent=smoothstep(1.5,5.,p.y)*(1.-smoothstep(8.,16.,p.y-low));
 return mix(coverage,smoothstep(.25,2.25,y-p.y),coherent);''')
change('shaders/common.wgsl','low<=-511.9','low<= -511.9')
change('shaders/sun.wgsl','fn ridge_eclipse(p:vec3f)->f32{return horizon_shadow(p);}','fn ridge_eclipse(p:vec3f)->f32{\n return horizon_shadow(p);\n}')
change('shaders/grove.wgsl',"""    // Dev uses the full city index even up close, without the forest's
    // 29-stem limit. Only wild plants are in its local canopy pass.""","""    // Dev uses the full city index even up close. Its local canopy pass
    // contains only wild plants, with variable-length cell lists.""")
portion('src/world/lighting.rs','// Every second 16 m post', '#[test]\nfn single_period_has_no_other_horizon','')
f='src/world/lighting/horizon.rs'
change(f,'''            let incoming = if a == EMPTY || b == EMPTY {
                a.max(b)
            } else {
                a + f * (b - a)
            };''','''            let incoming = incoming_height(a, b, f);''')
change(f,'// Sweep the dominant axis', '''// An adjacent ray already 8 m below the sea cannot shade any
// exposed water or land. It must not pull a valid ray below the
// coastline. Keep the ray heights intact in the propagation array.
fn incoming_height(a: f32, b: f32, f: f32) -> f32 {
    if a.min(b) <= -8. {
        a.max(b)
    } else {
        a + f * (b - a)
    }
}

// Sweep the dominant axis''')
change(f,'    fn byte_carries_are_linear() {','''    fn empty_and_submerged_rays_do_not_erode_a_shore() {
        for h in [EMPTY, -218., -8.] {
            for f in [0.01, 0.37, 0.96] {
                assert_eq!(incoming_height(6., h, f), 6.);
                assert_eq!(incoming_height(h, 6., f), 6.);
                assert!(incoming_height(h, -5., f)<0.);
            }
        }
        assert_eq!(incoming_height(25., 5., 0.25), 20.);
    }

    #[test]
    fn byte_carries_are_linear() {''')
f='shaders/scene.wgsl'
# Anchor both canoe passes at the actual lake waterline.
change(f,''' var world=v.p;
 if v.part>=70.&&v.part<84.{''',''' var world=v.p;
 if v.part==87.{
   let q=-7936.+(v.c.w-2.5)*4.8;
   let roll=.046*sin(g.eye.w*1.86+v.c.w*1.73);
   let a=rotate(world.xy-vec2f(q,738.),roll);
   let bob=.076*sin(g.eye.w*1.25+1.51*v.c.w);
   world=vec3f(a+vec2f(q,738.+bob),world.z);
 }else if v.part>=70.&&v.part<84.{''')
portion(f,'    let q=vec2f(-7936.+(v.c.w-2.5)*4.8,4905.2);','    normal=vec3f(rotate(v.n.xy,roll),v.n.z);','''    let roll=.046*sin(g.eye.w*1.86+v.c.w*1.73);
    world=vessel_position(v);
''')
change(f,'if (base || afloat || architectural_surface(s.part)) && vis>.0 {','if (base || afloat || architectural_surface(s.part) || s.part==7.) && vis>.0 {')
change(f,'if (afloat || s.part==90.) && vis>.0','if (afloat || s.part==90. || (s.part>9.5 && s.part<58.)) && vis>.0')
change(f,'''       // Slope bias for receivers on the hull itself, none on the coast.
       let bias=select(0.,1.7-1.1*sat(dot(n,g.sun.xyz)),afloat);''','''       // Bound the farthest bilinear PCF tap on a nearly grazing deck.
       // Ignore face orientation for the two-sided hull. A receiver on
       // the water or bank never inherits the bias of the casting vessel.
       let nl=min(1.,abs(dot(n,g.sun.xyz)));
       let slope=sqrt(max(0.,1.-nl*nl))/max(nl,.14);
       let bias=select(0.,clamp(1.42*slope+.12,.6,10.25),afloat);''')
# Scale the constant part for shallow hulls instead of subtracting 3.6 cm.
change(f,'-.018/blocks[FLEET+1u+slot].w-bias/256.', '-min(.001,.018/blocks[FLEET+1u+slot].w)-bias/256.')
change(f,'if !nosun && p.y>= -4. && p.y<60.', 'if !nosun && p.y>= -4. && (p.y<60. || abs(p.y-738.)<5.)')
# Preserve the direct-sun mask of buildings behind the terrain even when
# the spacecraft or rotor is outside the low-sun distance of the CPU trace.
change('shaders/traffic.wgsl','direct=flight_sun(s.p)*crown_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));','direct=flight_sun(s.p)*crown_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));\n    direct*=1.-.97*horizon_shadow(g.origin.xyz+s.p);')
change('shaders/air.wgsl','vis=sunMask*(1.-.96*g.atmosphere.z)*sun_visibility(g.origin.xyz+s.p);','vis=sunMask*(1.-.96*max(g.atmosphere.z,horizon_shadow(g.origin.xyz+s.p)))*sun_visibility(g.origin.xyz+s.p);')
f='src/world/canoes.rs'
change(f,'            let mark = |c: [f32; 3]|', '            let first = self.indices.len();\n            let mark = |c: [f32; 3]|')
change(f,'        }\n    }\n}\n#[test]', '            super::vessels::register(self, first);\n        }\n    }\n}\n#[test]')
change(f,'    m.canoes();','''    m.canoes();
    assert_eq!(m.vessels.len(), COLORS.len());
    assert_eq!(m.vessels.first().unwrap().indices.start, 0);
    assert_eq!(m.vessels.last().unwrap().indices.end as usize, m.indices.len());
    for pair in m.vessels.windows(2) {
        assert_eq!(pair[0].indices.end, pair[1].indices.start);
    }''')
f='src/world/vessels.rs'
change(f,'fn displacement(v: &super::Vertex) -> f32 {','''fn displacement(v: &super::Vertex) -> f32 {
    if v.part == 87. {
        // Projected onto both axes when registering the lake hulls.
        let dx = v.p[0] - (-7936. + (v.paint[3] - 2.5) * 4.8);
        return 0.076 + 0.046 * dx.hypot(v.p[1] - 738.) + 0.005;
    }''')
change(f,'        let offset = Vec3::Y * displacement(v);','''        let axes = if v.part == 87. { Vec3::new(1., 1., 0.) } else { Vec3::Y };
        let offset = axes * displacement(v);''')
# A high-altitude vessel cannot cast a shadow several km down to sea level
# through the bed. Keep broad-phase conservative but local to this lake.
change(f,'    high: Vec3,','    high: Vec3,\n    waterline: f32,')
change(f,'    let mut low = Vec3::splat(f32::INFINITY);','''    let waterline = if m.vertices[indices[0] as usize].part == 87. { 738. } else { 0. };
    let mut low = Vec3::splat(f32::INFINITY);''')
change(f,'        sphere: center.extend(radius).to_array(),','        sphere: center.extend(radius).to_array(),\n        waterline,')
change(f,'(ship.high.y + SEA).max(0.)','(ship.high.y - ship.waterline + SEA).max(0.)')
change(f,'if bake == Bake::Survey {','if bake == Bake::Survey {')
# Standalone cached district maps must not inherit fog-culled casters.
change('src/gpu.rs','|t| page.casters.contains(&t.far.start) && in_view(&light_planes, t),','''|t| page.casters.contains(&t.far.start) && light_planes.iter().all(|plane|
                            plane.dot((t.center - s.p).extend(1.)) >= -t.radius),''')
