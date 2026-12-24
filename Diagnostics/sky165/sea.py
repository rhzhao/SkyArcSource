from pathlib import Path as P
f=P('graphics/src/world/water.rs')
s=f.read_text()
s=s[:s.index('pub fn visible(')]+'''/// Peek at the first run before encoding reflections. Only the sea pass
/// samples that texture. The same iterator then supplies the main draw
/// ranges, so the skip condition exactly matches what would be drawn.
pub fn visible<'a>(
    patches: &'a [Patch],
    center: Vec3,
    planes: &[Vec4; 4],
    cutoff: f32,
) -> impl Iterator<Item = Range<u32>> + 'a {
    let sides = planes.map(|s| (s, s.truncate().abs()));
    let mut patches = patches.iter().enumerate();
    std::iter::from_fn(move || {
        let mut run: Option<Range<u32>> = None;
        for (i, patch) in patches.by_ref() {
            let pos = (patch.center + center).extend(1.);
            let nearest = (patch.center.abs() - patch.extent).max(Vec3::ZERO);
            let inside = nearest.length_squared() <= cutoff * cutoff
                && sides.iter().all(|(side, n)| side.dot(pos) >= -n.dot(patch.extent));
            if inside {
                let here = i as u32 * COUNT;
                run.get_or_insert(here..here).end = here + COUNT;
            } else if run.is_some() {
                break;
            }
        }
        run
    })
}

'''+s[s.index('#[cfg(test)]'):]
s=s.replace('    fn same_grid_and_all_view_edges_are_conservative()', '''    fn peeking_skips_only_empty_views_and_preserves_separate_runs() {
        let points = [-2., 2., 2., -2., 2., -2., -2., 2.].map(|y| Patch {
            center: Vec3::new(0., y, 0.),
            extent: Vec3::ZERO,
        });
        let mut runs = visible(&points, Vec3::ZERO, &[Vec4::Y; 4], 1.).peekable();
        assert_eq!(runs.peek(), Some(&(COUNT..3*COUNT)));
        assert_eq!(runs.collect::<Vec<_>>(), [COUNT..3*COUNT, 4*COUNT..5*COUNT, 7*COUNT..8*COUNT]);
        let (_, patches) = grid();
        assert!(visible(&patches, -Vec3::Y*151., &[Vec4::Y;4], f32::INFINITY).peekable().peek().is_none());
    }
    #[test]
    fn same_grid_and_all_view_edges_are_conservative()''')
start=s.index('        let mut all =')
s=s[:start]+'''        let all = visible(&patches, Vec3::ZERO, &[Vec4::W; 4], f32::INFINITY).collect::<Vec<_>>();
        let limited = visible(&patches, Vec3::ZERO, &[Vec4::W;4],4725.).map(|r| r.len()).sum::<usize>();
'''+s[s.index('        assert!(limited'):];s=s.replace('visible(&patches, center, &planes, f32::INFINITY, |r| {','for r in visible(&patches, center, &planes, f32::INFINITY) {').replace('.fill(true)\n        });','.fill(true);\n        }')
f.write_text(s)
f=P('graphics/src/gpu.rs')
s=f.read_text().replace('''        let compact = FacadeVertex::supports(&m);
        let above_water = MirrorFlags::new(&m, compact);
        let facade = compact;''','''        Self::page(d, m, false)
    }
    #[cfg(not(feature = "survey143"))]
    fn district(d: &w::Device, m: Mesh) -> Self {
        let facade = FacadeVertex::supports(&m);
        Self::page(d, m, facade)
    }
    fn page(d: &w::Device, m: Mesh, facade: bool) -> Self {
        let above_water = MirrorFlags::new(&m, facade);''').replace('places.push(Geometry::upload(d, page))','places.push(Geometry::district(d, page))')
s=s.replace('        if mirror_mix > 0. {','''        let mut sea = world::water::visible(
            &self.water, Vec3::new(eye.x, -s.p.y, eye.z), &main_planes, cutoff,
        ).peekable();
        if mirror_mix > 0. && sea.peek().is_some() {''')
a=s.index('        world::water::visible(\n')
s=s[:a]+'''        for range in sea {
            submitted += range.len() as u64;
            p.draw_indexed(range, 0, 0..1);
        }
'''+s[s.index('        if night {',a):]
f.write_text(s)
f=P('graphics/src/apple/scene.rs')
s=f.read_text().replace('        if u.atmosphere[3] > 0. {','''        let mut sea = world::water::visible(
            &self.water, Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff,
        ).peekable();
        if u.atmosphere[3] > 0. && sea.peek().is_some() {''')
a=s.index('        world::water::visible(\n')
s=s[:a]+'''        for i in sea {
            e.draw_indexed_primitives(
                TRI,
                i.len() as u64,
                MTLIndexType::UInt32,
                &self.grid,
                i.start as u64 * 4,
            );
        }
'''+s[s.index('        if let Some((batch, n))',a):]
f.write_text(s)
