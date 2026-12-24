//! Mac Dev probe. Run the same WGSL as the scene against the shipped night
//! city and its terrain. Read a few visibility values, without any screenshots.
#![cfg(all(target_os = "macos", not(feature = "survey143")))]

use super::{
    array, bytes_map, demolition::City, scene_source, world, Geometry, Gpu, Renderer, TimeOfDay,
};
use glam::Vec3;
use sky_battle::Snapshot;
use sky_world::battle::damage;
use wgpu as w;

const PROBE: &str = r#"
@group(0) @binding(15) var<storage,read_write> flame_probes:array<vec4f>;
@compute @workgroup_size(1)
fn probe_flame(@builtin(global_invocation_id) id:vec3u) {
    let i=2u*id.x;
    let p=flame_probes[i].xyz;
    let light=flame_probes[i+1u].xyz;
    flame_probes[i]=vec4f(p,flame_visibility(p,light));
}
"#;

// Pick a fold in the actual western mountains. A and D are opposite corners
// with a higher B-C diagonal between them. B-C itself is a coplanar control.
fn ridge() -> [Vec3; 4] {
    let post = |x: i32, z: i32| {
        let (x, z) = (x as f32, z as f32);
        Vec3::new(x, sky_world::relief::post(x, z), z)
    };
    for z in (-4416..-3328).step_by(16) {
        for x in (-7680..-6592).step_by(16) {
            let [a, b, c, d] = [
                post(x, z),
                post(x + 16, z),
                post(x, z + 16),
                post(x + 16, z + 16),
            ];
            if a.y.min(d.y) > 500. && b.y + c.y > a.y + d.y + 4. {
                return [a, b, c, d];
            }
        }
    }
    panic!("western ridge is missing from the relief grid");
}

#[test]
#[ignore = "Mac desktop GPU. Run with --ignored --nocapture"]
fn fire_shadow_night_factory_and_ridge() {
    let gpu = pollster::block_on(Gpu::open(None, [320, 180]));
    let d = &gpu.device;
    let mut source = scene_source().into_owned();
    source.push_str(PROBE);
    let shader = d.create_shader_module(w::ShaderModuleDescriptor {
        label: Some("Dev fire shadow test"),
        source: w::ShaderSource::Wgsl(source.into()),
    });
    let pipe = d.create_compute_pipeline(&w::ComputePipelineDescriptor {
        label: None,
        layout: None,
        module: &shader,
        entry_point: Some("probe_flame"),
        compilation_options: Default::default(),
        cache: None,
    });
    let mut city = world::map_settlements(true, TimeOfDay::Night.bake(), Some(127));
    // Build exactly the page/grid correspondence used by draw_scene. A
    // missing write or stale grid after a collapse must fail this probe.
    let mut demolition = City::default();
    let mut places = Vec::new();
    let owners = world::kovik::battle_districts(&mut city, |page, ids| {
        demolition.page(&page, &ids);
        places.push(Geometry::district(d, page));
    });
    demolition.seal(&city, owners);
    let (blocks, _, _, base) = Renderer::upload_city(d, city);
    places.insert(0, base);
    let height = bytes_map(
        &gpu,
        world::NODES as u32,
        w::TextureFormat::R32Float,
        bytemuck::cast_slice(world::lighting::heights()),
    );

    let probe = |stage: &str, cases: &[(&str, Vec3, Vec3, f32)]| {
        let input: Vec<_> = cases
            .iter()
            .map(|(_, p, light, _)| [p.extend(-1.).to_array(), light.extend(0.).to_array()])
            .collect();
        let samples = array(
            d,
            "Fire visibility probes",
            &input,
            w::BufferUsages::STORAGE | w::BufferUsages::COPY_SRC,
        );
        let readback = d.create_buffer(&w::BufferDescriptor {
            label: None,
            size: samples.size(),
            usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let group = d.create_bind_group(&w::BindGroupDescriptor {
            label: None,
            layout: &pipe.get_bind_group_layout(0),
            entries: &[
                w::BindGroupEntry {
                    binding: 3,
                    resource: w::BindingResource::TextureView(&height),
                },
                w::BindGroupEntry {
                    binding: 6,
                    resource: blocks.as_entire_binding(),
                },
                w::BindGroupEntry {
                    binding: 15,
                    resource: samples.as_entire_binding(),
                },
            ],
        });
        let mut enc = d.create_command_encoder(&Default::default());
        {
            let mut pass = enc.begin_compute_pass(&Default::default());
            pass.set_pipeline(&pipe);
            pass.set_bind_group(0, &group, &[]);
            pass.dispatch_workgroups(cases.len() as u32, 1, 1);
        }
        enc.copy_buffer_to_buffer(&samples, 0, &readback, 0, samples.size());
        gpu.queue.submit(Some(enc.finish()));
        let slice = readback.slice(..);
        slice.map_async(w::MapMode::Read, |ok| ok.unwrap());
        let _ = d.poll(w::Maintain::Wait);
        let bytes = slice.get_mapped_range();
        let results: &[[f32; 8]] = bytemuck::cast_slice(&bytes);
        assert_eq!(results.len(), cases.len());
        for ((label, p, light, expected), result) in cases.iter().zip(results) {
            eprintln!("{stage} {label}: {p:?} to {light:?} -> {}", result[3]);
            assert_eq!(result[3], *expected, "{stage} {label}");
        }
    };

    let factory = damage::destructible(29).unwrap();
    let along = Vec3::new(factory.axis.x, 0., factory.axis.y);
    let side = Vec3::new(-factory.axis.y, 0., factory.axis.x);
    let front = factory.center + along * 37.;
    let rear = factory.center - along * 37.;
    // Atlas 150 district 02, shell 21. The wall is just inside the
    // 28.595 m proxy. Offset receivers along the normal as in the scene.
    let skin = factory.center + along * 28.55;
    let wall = skin + along * 0.12;
    let far_wall = factory.center - along * 28.55;
    // Face 61576 is recessed by 1.704 m. The outward normal misses the
    // actual mesh for 25 m but intersects this building's own proxy.
    let recessed = Vec3::new(1007.49554, 27.89114, -4064.30591);
    let normal = Vec3::new(-0.9999984, 0., 0.0018061);
    let [a, b, c, e] = ridge();
    probe(
        "standing",
        &[
            ("29 lit face", wall, front, 1.),
            ("29 through receiver's shell", wall, rear, 0.),
            ("29 opposite faces", wall, far_wall, 0.),
            ("29 along wall", wall, wall + Vec3::Y * 2., 1.),
            ("29 flash on face", front, skin, 1.),
            ("29 blocker past light", front, skin + along * 2., 1.),
            (
                "29 recessed face",
                recessed + normal * 0.12,
                recessed + normal * 25.,
                1.,
            ),
            ("coincident", front, front, 1.),
            ("ridge", a + Vec3::Y, e + Vec3::Y, 0.),
            ("ridge surface", b, c, 1.),
        ],
    );

    // Across the slope the low ray clears terrain by over 1 m yet stays
    // below the original floating shell along the entire crossing.
    let street = |p: Vec3, h: f32| p.with_y(sky_world::relief::coarse(p.x.into(), p.z.into()) + h);
    let low = street(factory.center - side * 31., 1.) + Vec3::Y * 0.12;
    let low_light = street(factory.center + side * 31., 3.);
    let tower = damage::destructible(74).unwrap();
    let high = tower.center.with_y(60.);
    let offset = Vec3::new(tower.axis.x, 0., tower.axis.y) * (tower.half.x + 6.);
    let crossing = |stage: &str, expected: f32| {
        probe(
            stage,
            &[
                ("29 low", low, low_light, expected),
                ("29 backlight", rear, front, expected),
                ("74 high", high + offset, high - offset, expected),
            ],
        )
    };
    crossing("standing", 0.);
    let mut snap = Snapshot::default();
    for b in [factory, tower] {
        damage::strike(&mut snap.wards, b.id, b.center, 1.5);
    }
    assert_eq!(snap.wards.len(), 2);
    let sync = |snapshot: Option<&Snapshot>| {
        let (dirty, rubble) = demolition.sync(&gpu, &places, &blocks, snapshot);
        assert!(dirty);
        assert_eq!(rubble.is_some(), snapshot.is_some());
    };
    sync(Some(&snap));
    crossing("breached", 0.);
    for _ in 0..720 {
        damage::advance(&mut snap.wards, sky_battle::DT);
    }
    assert!(snap.wards.iter().all(|w| w.collapse == 1.));
    sync(Some(&snap));
    crossing("collapsed", 1.);
    sync(None);
    crossing("restored", 0.);
}
