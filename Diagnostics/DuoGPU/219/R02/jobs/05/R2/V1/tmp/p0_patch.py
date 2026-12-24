from pathlib import Path
p=Path('patch.py');s=p.read_text()
s=s.replace('    cuts219: Option<Box<([usize; 2], v219::Page)>>,','''    witness219: Option<Buffer>,
    cuts219: Option<Box<([usize; 3], v219::Page)>>,''')
s=s[:s.index('        let split219 = facade')] + '''        let arm219 = super::lab218::arm();
        let split219 = facade && (matches!(arm219, Arm::VS | Arm::VO)
            || (matches!(arm219, Arm::V) && v219::EDGE_ENABLED));
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // Witness-only alignment repair. Main, mirror and shadows use the
        // exact same index type, buffer contents and offsets as A.
        let wide_witness219 = facade && matches!(arm219, Arm::VO) && count <= 65536
            && m.scenery.iter().any(|t| t.far.start % 2 != 0);
        let witness219 = if wide_witness219 { store(d, &m.indices).ok() } else { None };
''' + s[s.index('        let above_water =',s.index('        let split219 = facade')):]
s=s.replace('        let cuts219 = if split219 {','        let cuts219 = if split219 && (!wide_witness219 || witness219.is_some()) {')
s=s.replace('&m.scenery, generation219, short219,','&m.scenery, generation219, count <= 65536,')
s=s.replace('            Box::new(([v.contents() as usize, i.contents() as usize], table))','''            let witness = witness219.as_ref().unwrap_or(&i);
            Box::new(([v.contents() as usize, i.contents() as usize, witness.contents() as usize], table))''')
s=s.replace('            && *buffers == [self.v.contents() as usize, self.i.contents() as usize]','''            && *buffers == [self.v.contents() as usize, self.i.contents() as usize,
                            self.witness_indices219().1.contents() as usize]
            && self.witness_indices219().1.length() == u64::from(self.len) * u64::from(self.index_bytes219())''')
s=s.replace('self.generation219, self.index_bytes219(),','self.generation219, self.main_index_bytes219(),')
s=s.replace('    pub(super) fn index_bytes219(&self) -> u32 {','''    pub(super) fn witness_indices219(&self) -> (MTLIndexType, &Buffer) {
        match &self.witness219 {
            Some(i) => (MTLIndexType::UInt32, i),
            None => (self.index_type, &self.i),
        }
    }

    #[allow(dead_code)]
    pub(super) fn witness_draw219(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        let (ty, buf) = self.witness_indices219();
        let offset = u64::from(ix.start) * u64::from(self.index_bytes219());
        assert!(!ix.is_empty() && ix.end <= self.len && offset % 4 == 0);
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64, ty, buf, offset);
    }

    pub(super) fn index_bytes219(&self) -> u32 {
        if self.witness219.is_some() { 4 } else { self.main_index_bytes219() }
    }

    pub(super) fn main_index_bytes219(&self) -> u32 {''')
s=s.replace('        self.cuts219 = None;', '        self.cuts219 = None;\n        self.witness219 = None;')
s=s.replace('            let view = CityView::new', '''            if mode == CityMode::Cull && !geometry::v219::EDGE_ENABLED { return None; }
            let view = CityView::new''')
s=s.replace('        if let Some((mode, view)) = plan219 {','''        if let Some((mode, view)) = plan219 {
            let mut audit = geometry::v219::Frame::default();''')
s=s.replace('mode, &view, selected, |ix|', 'mode, &view, selected, &mut audit, |ix|')
s=s.replace('''                    if mode != CityMode::Observe {
                        continue;
                    }
                }
                subset(m, e, &m.scenery, selected);
            }
''','''                    if mode == CityMode::Cull {
                        continue;
                    }
                } else {
                    audit.check(page, m.main_index_bytes219(), 0, &m.scenery, selected, None);
                }
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
            if !audit.finish(mode, stats.batches, stats.rejected, stats.selected, stats.triangles) {
                stats.batches = 0;
            }
''')
s=s.replace('''    geometry = _once(geometry, "let (i, index_type) = if count <= 65536 {",
                     "let (i, index_type) = if short219 {")
''','')
s=s.replace('             generation219,\\n            cuts219,', '             generation219,\\n            witness219,\\n            cuts219,')
s=s.replace('"            generation219,\\n            cuts219,','"            generation219,\\n            witness219,\\n            cuts219,')
s=s.replace('def apply(root: Path) -> list[str]:','''def apply(root: Path) -> list[str]:
    """Main R2 package. A bare V request never enables omission."""
    return _install(root, use_edges=False)


def apply_edge_candidate(root: Path, *, vs_passed=False, vo_passed=False) -> list[str]:
    """Separate later experiment only. Both judgments belong to the collector."""
    if vs_passed is not True or vo_passed is not True:
        raise ValueError("V1: require new VS and VO acceptance before assembling V")
    return _install(root, use_edges=True)


def _edges(core: str) -> str:
    return _once(core, "pub(crate) const EDGE_ENABLED: bool = false;",
                 "pub(crate) const EDGE_ENABLED: bool = true;")


def _install(root: Path, *, use_edges: bool) -> list[str]:''')
s=s.replace('    files = plan(root)\n    # Prepare', '''    files = plan(root)
    if use_edges:
        files[CORE] = _edges(files[CORE])
    # Prepare''')
p.write_text(s)
