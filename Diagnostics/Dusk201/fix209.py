from pathlib import Path
def edit(p,a,b):
 p=Path(p)
 s=p.read_text()
 assert s.count(a)==1,(p,a)
 p.write_text(s.replace(a,b))
def cut(p,a,b,new):
 s=Path(p).read_text()
 edit(p,s[s.index(a):s.index(b,s.index(a))],new)
w='crates/sky-world/src/lib.rs'
edit(w,'pub const PARALLEL: [f32; 4] = [300., 1538., 780., 32.];','''pub const PARALLEL: [f32; 4] = [300., 1538., 780., 32.];

/// West hangar centres in draw order (x,z). Ground contact uses the
/// same placements as the buildings and their attached plant rooms.
pub const MAINTENANCE_HANGARS: [[f32; 2]; 6] = [
    [574., 5020.],
    [548., 5180.],
    [548., 6640.],
    [548., 6800.],
    [548., 6960.],
    [548., 7120.],
];''')
cut('graphics/src/world/airfield.rs','        for (i, z) in [5020., 5180.,','            let tint =','''        for (i, [x, z]) in sky_world::MAINTENANCE_HANGARS.into_iter().enumerate() {
            let start = self.indices.len();
            let p = Vec3::new(x, 24.07, z);
''')
f='crates/sky-sim/src/field.rs'
edit(f, '[[f32; 4]; 31]', '[[f32; 4]; 25]')
edit(f,'// Bulk storage, maintenance hangars with plant rooms, fuel court.', '// Bulk storage and fuel court.')
cut(f,'    [529., 621., 4956.,','    [539., 671., 7245.,','')
edit(f,'        || OBSTACLES.iter()', '''        // 86 × 124 m halls plus the attached plant rooms and door trim.
        || sky_world::MAINTENANCE_HANGARS.iter().any(|&[cx, cz]| {
            let (u, v) = (f64::from(cx), f64::from(cz));
            inside([u - 45., u + 47., v - 64., v + 73.])
        })
        || OBSTACLES.iter()''')
edit(f,'    fn paved_and_infield_are_rollable()', '''    fn maintenance_halls_and_door_aprons() {
        for [cx, cz] in sky_world::MAINTENANCE_HANGARS {
            let (x, z) = (f64::from(cx), f64::from(cz));
            for dx in [-42., 0., 42.] {
                assert!(!rollable(x + dx, z, LEVEL), "{x} {z} {dx}");
            }
            assert!(!rollable(x - 13., z + 66., LEVEL));
            assert!(rollable(x + 56., z, LEVEL), "{x} {z}");
        }
        assert!(!rollable(510., 5180., LEVEL));
        assert!(rollable(610., 5180., LEVEL));
    }

    #[test]
    pub(super) fn wheel_or_centre_blocked(x: f64, z: f64, q: Quat) -> bool {
        obstructed(x, z)
            || WHEELS.iter().any(|&w| {
                let [dx, _, dz] = rotate(q, w);
                obstructed(x + dx, z + dz)
            })
    }

    #[test]
    fn paved_and_infield_are_rollable()'''.replace('    #[test]\n    pub(super) fn wheel_or_centre_blocked','    pub(crate) fn wheel_or_centre_blocked'))
edit(f,'mod tests {','pub(crate) mod tests {')
lib='crates/sky-sim/src/lib.rs'
cut(lib,'            let ground = if was_ground {','            yaw + ground','''            let extension = smooth(0.80, 0.96, f64::from(self.state[13]));
            let ground = extension * (1. - smooth(0.5, 6., above - 2.));
''')
t='crates/sky-sim/src/landing_tests.rs'
edit(t,'    touched: bool,','    touched: bool,\n    obstacle: bool,')
edit(t,'        touched: false,','        touched: false,\n        obstacle: false,')
edit(t,'        if f.end != End::Flying {\n            break;', '''        if f.end != End::Flying {
            out.obstacle = f.end == End::Ground
                && state[27] != 0.
                && crate::field::tests::wheel_or_centre_blocked(
                    state[0].into(), state[2].into(), crate::orientation(&state),
                );
            break;''')
cut(t,'                            let blocked = o.end == End::Ground','                            assert!(o.touched','''                            let blocked = o.obstacle;
''')
edit(t,'fn pedal_held_before_contact_through_braking_and_bounces() {','fn pedal_held_before_contact_through_braking_and_bounces() {\n    let mut counts = [0usize; 2];')
edit(t,'                            let blocked = o.obstacle;', '                            let blocked = o.obstacle;\n                            counts[usize::from(blocked)] += 1;')
s=Path(t).read_text()
at=s.index('\n}',s.index('fn pedal_held_before_contact_through_braking_and_bounces()'))
Path(t).write_text(s[:at]+'''
    eprintln!("full pedal: clear={} obstacle={}", counts[0], counts[1]);
    assert_eq!(counts.iter().sum::<usize>(), 144);''' +s[at:])
edit('graphics/src/apple/scene.rs','                self.prime_first(before, t, v, &u);','''                self.prime_first(before, t, v, &u);
                // Exercise the real pipelines too, with the same first-frame
                // snapshot. The clipped raster draws alone miss RT first use.
                self.encode_snapshot(d, before, t, v, session, false);''')
edit('graphics/src/session.rs','''            if (stroke - gear[i]).abs() < 0.12 {
                gear[i] = stroke.max(free);
            }''','''            let weight = ((0.14 - (stroke - gear[i]).abs()) / 0.04).clamp(0., 1.);
            gear[i] += (stroke.max(free) - gear[i]) * weight * weight * (3. - 2. * weight);''')
for p in ['graphics/src/apple/frame.rs','graphics/src/gpu.rs']:
 edit(p,'system: [f.state[16], f.state[50], f.state[53], f.state[54]],','system: [s.wheel[1], f.state[50], s.wheel[2], f.state[54]],')
edit('graphics/shaders/deck.wgsl','''    // The nose annunciator reads actual compression before mesh alignment.
    let wheel=select(g.gear[u32(id-19.)],g.flap.z,id==19.);''','''    // All three annunciators use actual compression before mesh alignment.
    let wheel=vec3f(g.flap.z,g.system.xz)[u32(id-19.)];''')
edit('graphics/shaders/scene.wgsl','    lit=ambient*.64+vec3f(.017,.012,.007)+vec3f(.127,.076,.033)*pool;', '''    var sky=ambient*.64;
    if s.part==1. && n.y>.9 { sky*=gear_contact(s.p); }
    lit=sky+vec3f(.017,.012,.007)+vec3f(.127,.076,.033)*pool;''')
edit('platform/Apple/build-native.sh','CFBundleVersion="208"','CFBundleVersion="209"')
edit('bench/render024/landing.py','''        delta=np.abs(np.asarray(a,dtype=int)-np.asarray(read(2)))
        print(name,shot,(delta.max(2)>0).sum(),delta.max())
        assert not delta.any()''','''        for k in (0, 2):
            delta=np.abs(np.asarray(a,dtype=int)-np.asarray(read(k)))
            print(name,shot,k,(delta.max(2)>0).sum(),delta.max())
            assert not delta.any(), (name,shot,k)''')
