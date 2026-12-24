from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('from hashlib import sha256','from hashlib import sha256\nimport re')
s=s.replace('    root = Path(root).resolve(strict=True)',"""    root = Path(root).absolute()
    _require('..' not in root.parts and root.resolve(strict=True) == root, 'linked root')""").replace("f.is_file() and not f.is_symlink()", "f.is_file() and not f.is_symlink() and f.stat().st_nlink == 1")
s=s.replace('    data = {name:', '    audit_shaders()\n    data = {name:')
s=s[:s.index('MASK =')] + r'''LIBS = ('hardware', 'daylight', 'clear_dusk')


def _coverage(msl):
    """Static check of the known, hash-pinned Naga output format only."""
    heads = re.finditer(r'(?m)^(?:(?:fragment|vertex|inline|static)\s+)*[\w:<>]+\s+(\w+)\s*\([^;{}]*\)\s*\{', msl)
    funcs = {}
    for h in heads:
        name = h[1]
        _require(name not in funcs, 'duplicate shader definition ' + name)
        funcs[name] = msl[h.start():msl.index('\n}', h.end())]
    counts = {}
    for entry in ('facade_fs', 'ridge_fs', 'terrain_fs'):
        out = re.search(r'struct ' + entry + r'Output\s*\{([^{}]*)\};', msl)
        _require(out and out[1].count('[[') == 1 and '[[color(0)]]' in out[1], 'fragment output ' + entry)
        seen, todo = set(), [entry]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            _require(name in funcs, 'missing function ' + name)
            body = funcs[name]
            _require(not re.search(r'discard_fragment|\[\[\s*(?:depth|sample_mask)', body),
                     'coverage-changing function ' + name)
            todo.extend(n for n in re.findall(r'\b(\w+)\s*\(', body) if n in funcs)
        _require(len(seen) > 1, 'empty shader graph ' + entry)
        counts[entry] = len(seen)
    for name in ('ridge_vs', 'land_vs', 'facade_vs'):
        _require(name in funcs and '[[position]]' in msl, 'missing vertex ' + name)
    return counts


def audit_shaders():
    manifest = BASE / 'baseline/A1.sha256'
    _require(sha256(manifest.read_bytes()).hexdigest() ==
             '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513', 'A1 manifest drift')
    hashes = {n: h for h, n in (line.split() for line in manifest.read_text().splitlines())}
    checked = {}
    for i, name in enumerate(LIBS, 1):
        file = name + '.metal'
        data = (manifest.parent / 'A1' / file).read_bytes()
        _require(sha256(data).hexdigest() == hashes[file], 'A1 library drift ' + file)
        checked[i] = hashes[file], _coverage(data.decode())
    return checked


MASK = """
        let hiz_solid219 = if facade && super::hiz219::enabled() {
            super::hiz219::Targets219::build(generation219, m.indices.len(), |tri| {
                m.indices[tri*3..tri*3+3].iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    super::hiz219::target(v.part, v.paint[3]) && v.p.iter().all(|x| x.is_finite())
                        && (v.p[1] as f64) > 1. + sky_world::kovik::stage(
                            v.p[0] as f64, v.p[2] as f64).unwrap_or(0.).max(0.)
                }))
            })
        } else {
            Default::default()
        };
"""

QUERY = """
    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && matches!(self.index_bytes219(), 2 | 4)
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, self.index_bytes219() == 2, first, count, bounds)
    }
"""

DEPTH_PSOS = """            hiz_depth219: (rt && super::hiz219::enabled()).then(||
                pipe("ridge_vs", "").and_then(|ridge|
                    pipe("land_vs", "").map(|land| (ridge, land)))),
"""

''' +s[s.index('REPLAY ='):]
s=s.replace('        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {\n            self.bind(e, u, t);\n            e.set_fragment_texture(8, Some(&t.mirror));','''        let lib = self.experiment218.library;
        let sha = match lib {
__HASHES__
            _ => return Err("V2 unknown library".into()),
        };
        if super::lab218::lib_origin(lib) != "A" || super::lab218::lib_sha(lib) != sha
            || !super::lab218::lib_note(lib).is_empty() || !super::lab218::partial().is_empty() {
            return Err("V2 unverified coverage".into());
        }
        let mut pages = std::collections::BTreeSet::new();
        for m in self.city.iter().filter(|m| m.facade) {
            if !m.hiz_ready219() || !pages.insert(m.generation219()) {
                return Err("V2 stale or unbound compact page".into());
            }
        }
        if pages.is_empty() || queries.iter().any(|q| !pages.contains(&q.generation)) {
            return Err("V2 missing compact coverage".into());
        }
        let (ridge_depth, land_depth) = pipes.hiz_depth219.as_ref()
            .ok_or("V2 depth disabled")?.as_ref().map_err(|e| e.clone())?;
        observer.encode(d, cmd, t.size, u, stamp, queries, |e| {
            send(e, u);
            self.inputs.bind(e);''')
s=s.replace("    for src in (mod, geom, scene):","""    hashes = '\\n'.join(f'            {i} => "{h}",' for i, (h, _) in audit_shaders().items())
    for src in (mod, geom, scene, pipeline):""")
s=s.replace("    block = _terrain(scene)",'''    original = (BASE / 'baseline/src218' / APPLE / 'pipeline.rs').read_text()
    _require(original[original.index('fn descriptors('):original.index('pub(super) struct Programs')] in pipeline
             and 'let pipe = |vs, fs| make(d, &shader, vs, fs, false);' in pipeline, 'PSO drift')
    field = '    pub ridge: Pipe,\\n'
    pipeline = _one(pipeline, field, '    pub(super) hiz_depth219: Option<Result<(Pipe, Pipe), String>>,\\n' + field)
    anchor = '            ridge: pipe("ridge_vs", "ridge_fs")?,\\n'
    pipeline = _one(pipeline, anchor, DEPTH_PSOS + anchor)
    block = _terrain(scene)''')
s=s.replace("    body = '\\n'.join", """    block = block.replace('&pipes.ridge', 'ridge_depth').replace('&pipes.land', 'land_depth')
    _require('pipes.' not in block and 'land_depth' in block and 'ridge_depth' in block, 'terrain PSOs')
    body = '\\n'.join""")
s=s.replace("REPLAY.replace('__TERRAIN__', body)", "REPLAY.replace('__TERRAIN__', body).replace('__HASHES__', hashes)").replace("hiz_solid219: Vec<bool>,", "hiz_solid219: super::hiz219::Targets219,").replace("'scene.rs': scene}", "'scene.rs': scene, 'pipeline.rs': pipeline}")
s=s.replace("not file.is_symlink() and file.read_bytes()", "not file.is_symlink() and file.stat().st_nlink == 1 and file.read_bytes()")
s=s.replace("_require('fn visit219' in texts[1], 'V1.visit219 missing')", """_require(all(hook in texts[1] for hook in ('fn visit219','fn index_bytes219','fn generation219','fn cuts219')), 'V1 R2 missing')""")
p.write_text(s)
