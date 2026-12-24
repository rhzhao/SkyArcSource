from pathlib import Path
p=Path('hiz_math.rs')
s=p.read_text().replace('    triangles: u32,\n','''    triangles: u32,
    odd_short_page: bool,
''').replace('len: usize, mut eligible:', 'len: usize, odd_short_page: bool, mut eligible:')
s=s.replace('            triangles,\n            blocked,','            triangles,\n            odd_short_page,\n            blocked,')
s=s.replace('    pub fn query(','''    // A wider VO copy repairs diagnostic offsets, never main eligibility.
    // Mark the entire short page as retained even for aligned subranges.
    pub fn widths_valid(&self, widths: [u32; 2]) -> bool {
        matches!((self.odd_short_page, widths), (true, [2,4]) | (false, [2,2] | [4,4]))
    }
    pub fn query(''').replace('        short: bool,','        widths: [u32;2],').replace('|| (short && first % 2 != 0)','|| !self.widths_valid(widths)\n            || (widths[1] == 2 && first % 2 != 0)')
s=s.replace('        q.generation = generation;','''        q.generation = generation;
        if self.odd_short_page {
            return q;
        }''')
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace("No public hook until apply_adapter.","No edits to any public file. V1 owns wiring.")
s=s.replace("('facade_fs', 'ridge_fs', 'terrain_fs')","('facade_fs', 'ridge_fs', 'terrain_fs', 'sky_fs')").replace("('ridge_vs', 'land_vs', 'facade_vs')","('ridge_vs', 'land_vs', 'facade_vs', 'sky_vs')")
s=s.replace("""            super::hiz219::Targets219::build(generation219, m.indices.len(), |tri| {""","""            let odd_short = m.vertices.len() <= 65536 && m.scenery.iter().any(|t| t.far.start % 2 != 0);
            super::hiz219::Targets219::build(generation219, m.indices.len(), odd_short, |tri| {""")
s=s.replace('            && matches!(self.index_bytes219(), 2 | 4)', '            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])')
s=s.replace('            self.len, self.index_bytes219() == 2, first, count, bounds)', '            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)')
s=s.replace('if self.city.first().is_none_or(|m| m.facade) {','if self.city.len() != 23 || self.city.first().is_none_or(|m| m.facade) {')
s=s.replace('''        for m in self.city.iter().skip(1) {
            if !m.hiz_ready219() || !pages.insert(m.generation219()) {''','''        for (page,m) in self.city.iter().enumerate().skip(1) {
            if !m.hiz_ready219() || !pages.insert(m.generation219())
                || (page == 3 && (m.main_index_bytes219(),m.index_bytes219()) != (2,4)) {''')
s=s.replace('''        if pages.is_empty() || queries.iter().any(|q| !pages.contains(&q.generation)) {''','''        let no_proposals = self.city[3].generation219();
        if pages.len() != 22 || queries.iter().any(|q| !pages.contains(&q.generation)
            || (q.generation == no_proposals && q.opaque_static)) {''')
s=s.replace("def apply_adapter(root: Path):\n    \"\"\"Opt-in hooks, after V1, C03 and apply; V3 owns the only actual call.\"\"\"", """def plan_adapter(root: Path):
    \"\"\"Read-only proposal for V1, after staging in an independent V-B clone.\"\"\"""")
s=s[:s.index("    edits = _adapter(*texts)")] + '''    return _adapter(*texts)
'''
p.write_text(s)
p=Path('fixture.rs')
s=p.read_text().replace('    pub struct Tile {','    #[derive(Clone)]\n    pub struct Tile {').replace('        pub vertices: Vec<Vertex>,','        pub vertices: Vec<Vertex>,\n        pub scenery: Vec<Tile>,').replace('        vertices: Vec::new(),','        vertices: Vec::new(),\n        scenery:Vec::new(),').replace('        fn index_bytes219(&self)', '        fn main_index_bytes219(&self)->u32{4}\n        fn index_bytes219(&self)').replace('    let water =', '    m.scenery=tiles.clone();\n    let water =')
p.write_text(s)
p=Path('cpu_test.rs')
s=p.read_text().replace('Targets219::build(8, 3 * 150, |i|','Targets219::build(8, 3 * 150, false, |i|').replace('mask.query(8, 450, false,','mask.query(8, 450, [4,4],').replace('mask.query(8, 450, true,','mask.query(8, 450, [2,2],').replace('mask.query(gen, len, short,','mask.query(gen, len, if short{[2,2]}else{[4,4]},')
s=s[:s.index('fn odd_atlas02_offsets_')] + '''fn odd_atlas02_page_has_full_rows_but_never_a_proposal() {
    let mask = Targets219::build(17, 59772, true, |_| true);
    let layout=Layout::new([1536,1081]).unwrap();
    for first in [0,6,44313,48639,59769] {
        let q=mask.query(17,59772,[2,4],first,3,center().bounds);
        assert_eq!(q.generation,17);
        assert!(!q.opaque_static);
        let input=layout.project(&VP,&[0.;4],q);
        assert_eq!(input,[0,0,0,0,0,0,0,2]);
        let mut r=Row{stamp:STAMP,meta:[1,0,2,0],z:[0.;4]};
        assert!(validate(&r,&input,STAMP,1));
        r.meta[1]=1;
        assert!(!validate(&r,&input,STAMP,1));
        for widths in [[2,2],[4,4],[4,2],[0,4]] {
            assert_eq!(mask.query(17,59772,widths,first,3,center().bounds).generation,0);
        }
    }
    assert_eq!(mask.query(18,59772,[2,4],0,3,center().bounds).generation,0);
    let regular=Targets219::build(17,59772,false, |_|true);
    assert!(!regular.widths_valid([2,4]));
    assert!(regular.query(17,59772,[4,4],44313,3,center().bounds).opaque_static);
}
'''
p.write_text(s)
p=Path('hiz219.rs');s=p.read_text().replace('Optional R2','Optional R3')
s=s.replace('''        let pass = RenderPassDescriptor::new();''','''        // A bad-control result must be a *written* zero, not the default
        // from a skipped dispatch. Make every level prove both lanes.
        // SAFETY: fresh shared tree with exactly two tail words per level.
        unsafe {
            let ptr = tree.contents().cast::<f32>().add(layout.words as usize);
            for lane in 0..(2 * nlevels) as usize {
                ptr.add(lane).write_unaligned(-1.);
            }
        }
        let pass = RenderPassDescriptor::new();''')
p.write_text(s)
p=Path('hiz219.metal');s=p.read_text().replace('''        if (to.z != 0u) { good = levels[from.w]; bad = levels[from.w+1]; }
        levels[to.w]   = vh_min(1.0f, 0.875f, good, 1.0f);
        levels[to.w+1] = vh_min(1.0f, 0.875f, bad, 1.0f);''','''        if (to.z != 0u) { good = levels[from.w]; bad = levels[from.w+1]; }
        // Do not let vh_valid(-1) turn an unwritten bad lane into a pass.
        bool previous = good == 0.75f && bad == 0.0f;
        levels[to.w]   = previous ? vh_min(1.0f, 0.875f, good, 1.0f) : -1.0f;
        levels[to.w+1] = previous ? vh_min(1.0f, 0.875f, bad, 1.0f) : -1.0f;''')
p.write_text(s)
