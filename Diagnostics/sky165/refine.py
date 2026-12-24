from pathlib import Path as P
f=P("graphics/src/gpu/benchmark.rs")
s=f.read_text().replace("    let text = if id >= 45 {", """    // 50 is a low sunset waterline, looking along the skimming run.
    if id == 50 {
        return (Vec3::new(137., 4., 9380.), 0., 0.);
    }
    let text = if id >= 45 {""").replace('45..=49','45..=50').replace('46 | 48 => 2','46 | 48 | 50 => 2')
s=s.replace('''        assert!(if map {
            profile != "raster"
        } else {
            profile != "preview"
        });''','''        assert!(map || profile != "preview");''')
s=s.replace('''            renderer = Some(if map && msaa == 1 {
                Renderer::atlas(&gpu, size, period)
            } else {''','''            renderer = Some(if map {
                let mut atlas = Renderer::build(&gpu, size, msaa, period.bake(), false, Some(127));
                atlas.test_map_raster = profile == "raster";
                atlas
            } else {''')
f.write_text(s)
for d in [P('.'),P('/tmp/sky165/before')]:
 f=d/'graphics/src/gpu.rs'
 s=f.read_text().replace('    crown_cache: crowns::Cache,','    #[cfg(test)]\n    test_map_raster: bool,\n    crown_cache: crowns::Cache,').replace('            crown_cache: Default::default(),', '            #[cfg(test)]\n            test_map_raster: false,\n            crown_cache: Default::default(),')
 s=s.replace('        let quality = SceneQuality::resolve(settings.economy, preview, session.is_none_or(|v| v.rays));','''        let rays_requested = session.is_none_or(|v| v.rays);
        #[cfg(test)]
        let rays_requested = rays_requested && !(map && self.test_map_raster);
        let quality = SceneQuality::resolve(settings.economy, preview, rays_requested);''')
 if d==P('.'):
    a=s.index('        let reflect = Mat4::from_translation(Vec3::Y * (-2. * s.p.y))')
    b=s.index('        let mut sea = world::water::visible',a)
    c=s.index('            let mut r = encoder.begin_render_pass',b)
    s=s[:a]+s[b:c]+''.join('    '+line for line in s[a:b].splitlines(keepends=True))+s[c:]
 f.write_text(s)
f=P('graphics/src/gpu/crowns.rs')
s=f.read_text().replace('            bins.resize_with(HEADERS, Vec::new);','''            // Previous staging can have been interrupted before its write.
            // Rebuild from empty cells even after a caught device panic.
            reset(&mut bins);''')
s=s.replace('fn scatter(','''fn reset(bins: &mut Vec<Vec<Stem>>) {
    bins.resize_with(HEADERS, Vec::new);
    for bin in bins {
        if bin.capacity() > 16 {
            *bin = Vec::new();
        } else {
            bin.clear();
        }
    }
}

fn scatter(''')
s=s.replace('''        if bin.capacity() > 16 {
            *bin = Vec::new();
        } else {
            bin.clear();
        }
    }
    debug_assert_eq!(offset, body.len());''','''        if bin.capacity() > 16 {
            *bin = Vec::new();
        }
    }
    debug_assert_eq!(offset, body.len());''')
s=s.replace('        let mut bins = vec![Vec::new(); HEADERS];\n        for n in', '''        let mut bins = vec![Vec::new(); HEADERS];
        bins[1].push([5.; 4]);
        bins[3].resize(500,[9.;4]);
        for n in''')
s=s.replace('            for (i, index) in [0, 1, HEADERS - 1]', '''            reset(&mut bins);
            assert!(bins.iter().all(|b| b.is_empty() && b.capacity() <= 16));
            for (i, index) in [0, 1, HEADERS - 1]''')
s=s.replace('            assert!(bins.iter().all(|b| b.is_empty() && b.capacity() <= 16));\n        }','            assert!(bins.iter().all(|b| b.capacity() <= 16));\n        }')
s=s.replace('                    fill(&mut reuse);','                    reset(&mut reuse);\n                    fill(&mut reuse);')
f.write_text(s)
f=P('graphics/src/world/water.rs')
s=f.read_text().replace('''            // Bound all eight carriers (sum A = 0.97 m, peak factor 2.49),
            // the shore fade and rounding in shader-side position arithmetic.''','''            // waves.wgsl bounds eight carriers by 0.97 * 2.49 m. The
            // sunset gain raises this to 3.334 m. Include rounding margin.''').replace('Vec3::new(0.5, 3., 0.5)','Vec3::new(0.5, 3.5, 0.5)').replace('for h in [-2.5, 2.5]', 'for h in [-3.34, -2.5, 2.5, 3.34]')
s=s.replace('        let mut cells = vec!', '''        assert!(patches.iter().all(|p| p.extent.y > 0.97 * 2.49 * 1.38));
        let mut cells = vec!''')
f.write_text(s)
