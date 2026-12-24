from patchlib import change,Path
import re
f='src/apple/scene.rs'
change(f,'            e.set_render_pipeline_state(self.raster.vessel.as_ref().expect("raster vessel pipeline"));','''            // The generated vertex entry reads the runtime-sized blocks array.
            // A depth-only pass has no fragment table and no RT buffers.
            let sizes = [self.block_count as u32 * 16, 0, 0];
            e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
            e.set_render_pipeline_state(self.raster.vessel.as_ref().expect("raster vessel pipeline"));''')
change(f,'m.casters.contains(&t.far.start) && visible(&sides, t)','''// Offscreen and fog-hidden buildings still cast into view.
                    // Cache membership depends on the light cell and time only.
                    m.casters.contains(&t.far.start) && sides.iter().all(|side|
                        side.dot((t.center - s.p).extend(1.)) >= -t.radius)''')
change(f,'tile.radius + 1870.', 'tile.radius + 2060.')
f='src/apple/lighting.wgsl'
p=Path(f);s=p.read_text()
s=s[:s.index('// Confirm elevated')] + '''// The new survey encodes height, including on roofs and elevated
// receivers. A shorter, lower-detail BLAS ray must not clear its result.
''' +s[s.index('// Reverse the octahedral'):]
p.write_text(s)
p=Path('native_shaders.rs')
s=p.read_text().splitlines(keepends=True)
assert sum('building_eclipse(' in x or 'reliefAny' in x for x in s)==4
p.write_text(''.join(x for x in s if 'building_eclipse(' not in x and 'reliefAny' not in x))
f='src/apple/pipeline.rs'
p=Path(f);s=p.read_text()
s,n=re.subn(r'if super::lab218::arm\(\).terrain\(\) \{ include_str!\("bench218/[^"]+"\) \} else \{ (include_str!\(concat!\(env!\("OUT_DIR"\), "/[^"]+"\)\)) \}',r'\1',s)
assert n==5,n
p.write_text(s)
change(f,'matches("tracer.intersect(").count(), 5','matches("tracer.intersect(").count(), 4',2)
change(f,'matches("accept_any_intersection(true)").count(), 2','matches("accept_any_intersection(true)").count(), 1')
change(f,'        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));','''        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));
        assert!(!source.contains("reliefAny("));
        let signature = source.split_once("vertex vessel_vsOutput vessel_vs(").unwrap().1
            .split_once(") {").unwrap().0;
        assert!(signature.contains("slot [[instance_id]]"));
        assert!(signature.contains("blocks [[buffer(4)]]"));
        assert!(signature.contains("_buffer_sizes [[buffer(20)]]"));
        assert!(source.contains("vessel_depth [[texture(13)]]"));''')
f='src/apple/lab218.rs'
change(f,'    M03,\n    SEA,\n    B,\n    C,\n    BC,','    SEA,\n    C,')
change(f,'    pub(super) fn terrain(self) -> bool { matches!(self, Self::M03 | Self::B | Self::BC) }','''    // Build 218's baked terrain libraries read a different atlas format.
    // Keep the recorded trials in the archive, never select them in 236.
    pub(super) fn terrain(self) -> bool { false }''')
change(f,'Self::SEA | Self::B | Self::BC','Self::SEA')
change(f,'Self::C | Self::BC','Self::C')
change(f,'''            Some("M03") => Self::M03, Some("SEA") => Self::SEA,
            Some("B") => Self::B, Some("C") => Self::C, Some("BC") => Self::BC,''','''            Some("SEA") => Self::SEA,
            Some("C") => Self::C,''')
change(f,'("M03",true,false,false)','("M03",false,false,false)')
change(f,'("B",true,true,false)','("B",false,false,false)')
change(f,'("BC",true,true,true)','("BC",false,false,false)')
