from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('"""R1 V-A','"""R2 V-A').replace('import hashlib','import hashlib\nimport os\nimport tempfile')
s=s.replace('CORE = APPLE / "v219.rs"', '''CORE = APPLE / "v219.rs"
CUTTER = APPLE / "c04b219.rs"
MODULES = (CORE, CUTTER)''')
s=s.replace('INPUTS = {','''INPUTS = {
    Path("crates/sky-world/src/kovik.rs"): "8778230393315f65e50272591ca262e506ac0178da76e3dab6deaa5cda2ad68d",
    Path("graphics/assets/atlas148/grade.f32"): "3c40e5345bd044e420cc09d62d087cc3f6be26abb7c9012a5cbfad0f8833720d",''')
s=s.replace('    cuts219: Option<Box<', '''    generation219: u64,
    cuts219: Option<Box<''')
s=s.replace('_BUILD = """        let occ', '_BUILD = """        let above_water = MirrorFlags::new(&m, facade);\n        let occ')
s=s[:s.index('        let cuts219 = if facade')] + '''        let split219 = facade && matches!(super::lab218::arm(), Arm::VS | Arm::VO | Arm::V);
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // On a short page with odd parent starts the original u32 stream
        // is already suitable for every parent and every child draw.
        let short219 = count <= 65536
            && !(split219 && m.scenery.iter().any(|t| t.far.start % 2 != 0));
        let above_water = MirrorFlags::new(&m, facade);
        let cuts219 = if split219 {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery, generation219, short219, |x,z| {
                sky_world::kovik::stage(f64::from(x), f64::from(z)).unwrap_or(0.).max(0.) as f32 + 1.
            })
''' +s[s.index('        } else {\n            None'): ]
s=s.replace('            && table.matches(&self.scenery, self.len))', '''            && table.matches(&self.scenery, self.len, self.generation219, self.index_bytes219(),
                             [self.v.length(), self.i.length()]))''')
s=s.replace('    /// Optional VO replay.', '''    pub(super) fn index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    pub(super) fn generation219(&self) -> u64 {
        self.generation219
    }

    /// Invalidate before any future in-place editor writes any vertex,
    /// index or material. Only a fresh upload can enable culling again.
    #[allow(dead_code)]
    pub(super) fn invalidate219(&mut self) {
        self.generation219 = 0;
        self.cuts219 = None;
    }

    /// Optional VO replay.''')
s=s.replace('    ) {\n        if let (Some(table)', '    ) -> bool {\n        if let (Some(table)')
s=s.replace('Some(&view), selected, emit);\n        }', '''Some(&view), selected, emit);
            true
        } else {
            false
        }''')
s=s.replace('''        let plan219 = mode219
            .filter(|_| measured && !v.preview && !v.map && !map)
            .and_then(|mode| CityView::new(&u.vp, &u.origin).map(|view| (mode, view)));''', '''        let requested219 = mode219.filter(|_| measured && !v.preview && !v.map && !map);
        // All-or-nothing before the first draw. An invalid late page
        // must not leave an earlier page culled or submitted twice.
        let plan219 = requested219.and_then(|mode| {
            let view = CityView::new(&u.vp, &u.origin)?;
            let mut any = false;
            for m in &self.city {
                if m.facade {
                    m.cuts219()?;
                    any = true;
                } else if m.generation219() != 0 {
                    return None;
                }
            }
            any.then_some((mode, view))
        });''')
s=s.replace('        // V219 city end','''        if requested219.is_some() && self.experiment218.batches == 0 {
            // Impossible count pair. Empty coverage is not a VO proof.
            self.experiment218.rejected = u32::MAX;
        }
        // V219 city end''')
s=s.replace('    geometry = _once(geometry, _BUILD, _BUILD219)', '''    geometry = _once(geometry, _BUILD, _BUILD219)
    geometry = _once(geometry, "let (i, index_type) = if count <= 65536 {",
                     "let (i, index_type) = if short219 {")''')
s=s.replace('"            cuts219,\\n")','"            generation219,\\n            cuts219,\\n")')
s=s.replace('    if (root / CORE).exists() or (root / CORE).is_symlink():', '''    if any((root / mod).exists() or (root / mod).is_symlink() for mod in MODULES):''')
s=s[:s.index('    core = Path(__file__)')]+'''    result = {}
    for mod in MODULES:
        src = Path(__file__).resolve().with_name(mod.name)
        if src.is_symlink() or not src.is_file():
            raise ValueError(f"V1: bad module {mod}")
        result[mod] = src.read_text()
    return {**result, GEOM: geom, SCENE: scene}


def apply(root: Path) -> list[str]:
    """Only the collector calls this on its own frozen clone under D/work."""
    root = Path(root).absolute()
    work = D / "work"
    if work not in root.parents or root.resolve(strict=True) != root or ".." in root.parts:
        raise ValueError("V1: destination must be a clone below D/work/")
    files = plan(root)
    # Prepare every file before publication, then swap on the same volume.
    # Hard-link new modules exclusively. Roll back synchronous failures.
    for rel in files:
        if rel not in MODULES and (root / rel).stat().st_nlink != 1:
            raise ValueError(f"V1: refuse shared inode {rel}")
    with tempfile.TemporaryDirectory(dir=root / APPLE, prefix=".v1-") as tmp:
        staging = Path(tmp)
        for rel, content in files.items():
            (staging / rel.name).write_text(content, encoding="utf-8")
            if rel not in MODULES:
                original = root / rel
                (staging / ("old-" + rel.name)).write_bytes(original.read_bytes())
                (staging / rel.name).chmod(original.stat().st_mode & 0o777)
        installed = []
        try:
            for rel in files:
                target = root / rel
                if rel in MODULES:
                    os.link(staging / rel.name, target)
                else:
                    if (target.is_symlink() or target.stat().st_nlink != 1 or
                            hashlib.sha256(target.read_bytes()).hexdigest() != INPUTS[rel]):
                        raise ValueError(f"V1: target changed {rel}")
                    os.replace(staging / rel.name, target)
                installed.append(rel)
        except BaseException:
            for rel in reversed(installed):
                if rel in MODULES:
                    (root / rel).unlink()
                else:
                    os.replace(staging / ("old-" + rel.name), root / rel)
            raise
    return [str(p) for p in files]


def fingerprint() -> str:
    source = Path(__file__).resolve()
    return hashlib.sha256(source.read_bytes() + b"".join(
        source.with_name(mod.name).read_bytes() for mod in MODULES)).hexdigest()
'''
p.write_text(s)
