// Translate the frozen selector at build time. No Naga or WGSL ships to Metal.
pub(super) fn source() -> String {
    use naga::{
        back::msl,
        valid::{Capabilities, ValidationFlags, Validator},
    };
    let source = include_str!("src/gpu/b261/packed.wgsl");
    let module = naga::front::wgsl::parse_str(source)
        .unwrap_or_else(|e| panic!("{}", e.emit_to_string(source)));
    let info = Validator::new(ValidationFlags::all(), Capabilities::all())
        .validate(&module)
        .expect("invalid frozen cluster selector");
    let mut options = msl::Options {
        lang_version: (2, 4),
        fake_missing_bindings: false,
        ..Default::default()
    };
    for entry in &module.entry_points {
        assert_eq!(entry.workgroup_size, [128, 1, 1]);
        let mut binds = msl::EntryPointResources {
            sizes_buffer: Some(9),
            ..Default::default()
        };
        for slot in 0..=8 {
            binds.resources.insert(
                naga::ResourceBinding {
                    group: 0,
                    binding: slot,
                },
                msl::BindTarget {
                    buffer: Some(slot as u8),
                    mutable: matches!(slot, 2 | 3 | 5 | 6),
                    ..Default::default()
                },
            );
        }
        options
            .per_entry_point_map
            .insert(entry.name.clone(), binds);
    }
    let (code, map) = msl::write_string(&module, &info, &options, &msl::PipelineOptions::default())
        .expect("Metal selector translation");
    assert_eq!(map.entry_point_names.len(), 4);
    for (entry, name) in module.entry_points.iter().zip(map.entry_point_names) {
        assert_eq!(name.unwrap(), entry.name);
    }
    code
}
