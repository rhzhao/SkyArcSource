from pathlib import Path
p=Path('patch.py');s=p.read_text()
s=s.replace("'pipeline.rs', 'render.rs'):", "'pipeline.rs', 'render.rs', 'v219.rs'):")
s=s.replace('MASK = """', '''def _v1_classes(src):
    """Diagnostic clone only. Carry inherited vetoes from C04's existing run."""
    _require('hiz_veto219' not in src and 'fn visit(' in src, 'V1 overlay drift')
    src = _one(src, '    retain: bool,\\n', '    retain: bool,\\n    hiz_veto219: bool,\\n')
    key = '                    retain: r.class.keep_r2(),\\n'
    src = _one(src, key, key + """                    hiz_veto219: r.class.wet || r.class.water
                        || r.class.ribbon || r.class.ground,
""")
    return src + """
impl Page {
    pub(super) fn hiz_veto219(&self) -> impl Iterator<Item=std::ops::Range<u32>> + '_ {
        self.segments.iter().filter(|s| s.hiz_veto219).map(|s| s.ix.clone())
    }
}
"""


MASK = """''')
s=s.replace('''        let hiz_solid219 = if facade && super::hiz219::enabled() {
            super::hiz219::Targets219::build(generation219, m.indices.len(), |tri| {''','''        let hiz_solid219 = if let Some(page) = cuts219.as_ref().filter(|_| facade && super::hiz219::enabled()) {
            // C04 can split a long structure into smaller pieces, all
            // carrying the original water/ribbon/ground veto. Never promote
            // a locally dry piece of a wet structure. Linear ordered scan.
            let mut vetoes = page.hiz_veto219().peekable();
            super::hiz219::Targets219::build(generation219, m.indices.len(), |tri| {
                let first = (tri*3) as u32;
                while vetoes.peek().is_some_and(|r| r.end <= first) { vetoes.next(); }
                if vetoes.peek().is_some_and(|r| r.contains(&first)) { return false; }''')
s=s.replace('def _adapter(mod, geom, scene, pipeline, render):','''def _adapter(mod, geom, scene, pipeline, render, v1=None):
    if v1 is None:  # Backwards-compatible in-memory V3 static harness only.
        v1 = (HERE.parent / 'V1/v219.rs').read_text()
    overlay = _v1_classes(v1)''')
s=s.replace("""    anchor = '        let above_water = MirrorFlags::new(&m, facade);\\n'
    geom = _one(geom, anchor, anchor + MASK)""","""    anchor = '        let v = if facade {\\n'
    _require('let cuts219 = if split219' in geom.split(anchor)[0], 'V1 build order')
    geom = _one(geom, anchor, MASK + anchor)""")
s=s.replace("'pipeline.rs': pipeline}","'pipeline.rs': pipeline, 'v219.rs': overlay}")
s=s.replace("'pipeline.rs', 'render.rs']","'pipeline.rs', 'render.rs', 'v219.rs']")
p.write_text(s)
p=Path('check.py');s=p.read_text()
s=s.replace("    src['trial.rs']=", "    src['v219.rs']=(J.parent/'V1/v219.rs').read_text()\n    src['trial.rs']=")
s=s.replace("return patch._adapter(*(s[n] for n in files))","return patch._adapter(*(s[n] for n in files),s['v219.rs'])")
s=s.replace("    v3geo, addons = v3.vb_sources(src['geometry.rs'],", """    merged['v219.rs'],merged['scene.rs']=v3.tap(src['v219.rs'],merged['scene.rs'])
    assert 'hiz_veto219' in merged['v219.rs']
    v3geo, addons = v3.vb_sources(v3.draw_tap(src['geometry.rs']),""")
s=s.replace("    for name, data in {**src,**merged,'pipeline.rs':merged_pipeline}.items():", """    for name, data in {**src,**merged,'pipeline.rs':merged_pipeline,'geometry.rs':v3geo}.items():""")
s=s.replace('''    pub struct Mesh {pub indices:Vec<u32>,pub vertices:Vec<Vertex>}''','''    pub struct Mesh {pub indices:Vec<u32>,pub vertices:Vec<Vertex>}
    struct Page;
    impl Page {fn hiz_veto219(&self)->impl Iterator<Item=Range<u32>>{std::iter::empty()}}''')
s=s.replace('fn mask(m: &Mesh, facade: bool,generation219:u64)', 'fn mask(m: &Mesh, facade: bool,generation219:u64,cuts219:Option<Page>)')
s=s.replace("    for name in ['v219.rs','c04b219.rs']:\n        (out/name).write_bytes((J.parent/'V1'/name).read_bytes())","""    (out/'v219.rs').write_text(src['v219.rs'])
    (out/'c04b219.rs').write_bytes((J.parent/'V1/c04b219.rs').read_bytes())""")
p.write_text(s)
p=Path('fixture.rs');s=p.read_text()
s=s.replace('pub fn mask(m: &Mesh, facade: bool, generation219: u64) -> Self {','''pub fn mask(m: &Mesh, facade: bool, generation219: u64,
                    cuts219: Option<&super::v219::Page>) -> Self {''')
s=s.replace('geometry::Page::mask(&m, true, 7)','geometry::Page::mask(&m, true, 7,Some(&v1))').replace('geometry::Page::mask(&m, true, 8)','geometry::Page::mask(&m, true, 8,Some(&v1))').replace('geometry::Page::mask(&m, true, 9)','geometry::Page::mask(&m, true, 9,Some(&v1))')
s=s.replace('    let mut sample = None;', '''    let mut sample = None;
    let mut inherited=0;''')
s=s.replace('            assert_eq!(q.opaque_static, expected);','''            let veto=v1.hiz_veto219().any(|ix|ix.contains(&r.first));
            if expected && veto { inherited+=1; }
            assert_eq!(q.opaque_static, expected && !veto);''')
s=s.replace('bitmap {} B','inherited_veto={inherited} bitmap {} B')
p.write_text(s)
