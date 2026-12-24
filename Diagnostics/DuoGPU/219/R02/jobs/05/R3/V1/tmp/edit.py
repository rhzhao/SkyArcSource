from pathlib import Path
s=Path('tmp/patch-source.py').read_text().replace('R2 V-A','R3 V-A').replace('Main R2','Main R3')
s=s.replace('SCENE = APPLE / "scene.rs"', 'SCENE = APPLE / "scene.rs"\nRENDER = APPLE / "render.rs"')
s=s.replace('INPUTS = {', 'INPUTS = {\n    RENDER: "0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479",')
s=s.replace('''count <= 65536, |x,z| {
                sky_world::kovik::stage(f64::from(x), f64::from(z)).unwrap_or(0.).max(0.) as f32 + 1.
            })''','''count <= 65536, v219::shore)''')
s=s.replace('''        assert!(!ix.is_empty() && ix.end <= self.len && offset % 4 == 0);''','''        if ix.is_empty() || ix.start % 3 != 0 || ix.end % 3 != 0
            || ix.end > self.len || offset % 4 != 0 { return; }''')
s=s.replace('''table.visit(page, &self.scenery, Some(&view), selected, emit);
            true''','''table.visit(page, &self.scenery, Some(&view), selected, emit)''')
s=s[:s.index('_CITY = """')]+'_CITY = """'+Path('tmp/new-city').read_text()+'"""\n\n\n'+s[s.index('def _once'):]
s=s.replace('    scene = _once(scene, _OLD, _CITY)', '''    field = "    pub(super) experiment218: super::lab218::Stats,"
    scene = _once(scene, field, field + """
    pub(super) receipt219: Option<geometry::v219::Receipt>,
    edges219: geometry::v219::Edges,""")
    init = "            experiment218: Default::default(),"
    scene = _once(scene, init, init + """
            receipt219: None,
            edges219: geometry::v219::Edges::new(matches!(super::lab218::arm(), super::lab218::Arm::V)),""")
    scene = _once(scene, _OLD, _CITY)''')
s=s.replace('def plan(root:',Path('tmp/render-hook').read_text()+'def plan(root:')
s=s.replace('return {**result, GEOM: geom, SCENE: scene}', 'return {**result, GEOM: geom, SCENE: scene, RENDER: render_hook((root / RENDER).read_text())}')
Path('tmp/new-patch.py').write_text(s)
