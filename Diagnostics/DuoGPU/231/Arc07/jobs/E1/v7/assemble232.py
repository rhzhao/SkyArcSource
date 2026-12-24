"""Pure source transformations. Input MUST be the frozen f230 file, not an old package to edit."""
from pathlib import Path
from hashlib import sha256
import re

HERE = Path(__file__).resolve().parent
TRIAL = "graphics/src/apple/trial.rs"
SCENE = "graphics/src/apple/scene.rs"
RENDER = "graphics/src/apple/render.rs"
NORA = "platform/Apple/duo-nora.py"
PIN = {
    TRIAL: "8c9f0d63fea2822a51228f200e9d951f66a8c31dbb18ab1995b04d4d2be7f2ec",
    SCENE: "0d13676bfdc426e316f1fa325ab66c656117f34dc3f99ff0025b0b92b578c2a5",
    RENDER: "4f44b02bc398f720b3a1c6c6680bb35c5a0f198fb4ab518aad5196d46793208f",
    NORA: "d340dc2e04aa2ce9511e86f436e24192aa1855a5992338f2cf5daf615bc2dbdf",
}


def one(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("non-unique anchor " + anchor[:70])
    return source.replace(anchor, replacement, 1)


def template(name, candidate):
    return (HERE / name).read_text().replace("@CANDIDATE@", candidate)


def patch(source, relative_path, candidate="FN"):
    path = str(relative_path)
    if not isinstance(candidate, str) or not re.fullmatch(r"F[A-Z][A-Z0-9]?", candidate) or candidate in ("FS", "FW", "FC"):
        raise ValueError("one new frozen candidate label required")
    if path not in PIN or sha256(source.encode()).hexdigest() != PIN[path]:
        raise ValueError("wrong f230 input " + path)
    if path == TRIAL:
        return trial(source, candidate)
    if path == SCENE:
        return scene(source)
    if path == RENDER:
        return render(source)
    return validator(source, candidate)


def trial(s, candidate):
    at = "// I2 motion219: inclusive, zero-based, excluding the fixed lead."
    s = one(s, at, template("guard232.rs", candidate) + "\n" + at)
    s = one(s, "pub(super) struct Trial {", """pub(super) struct Trial {
    capture232: Option<Box<Run232>>,""")
    s = one(s, '        let mode = arg("--duo")?;', '''        let mode = arg("--duo")?;
        let Ok(capture232) = Capture232::parse(args) else {
            eprintln!("Duo save error capture232 arguments");
            return None;
        };''')
    at = '        let path = PathBuf::from(std::env::var_os("HOME")?)'
    s = one(s, at, '''        let mut probe219 = nora.map(|_| Probe219::new(args, label, mode));
        let probe = probe219.as_mut()?;
        if !cfg!(target_os = "ios") || probe.meta["build"] != "232" || probe.meta["recovery"] != false {
            eprintln!("Duo save error capture232 requires iOS 232");
            return None;
        }
        if let Some(profile) = capture232 {
            probe.meta["capture232"] = profile.name().into();
        }
''' + at)
    s = one(s, "        if motion219.is_some() {", "        if motion219.is_some() || capture232 == Some(Capture232::Two60) {")
    s = one(s, '            probe219: nora.map(|_| Probe219::new(args,label,mode)),', '''            probe219,
            capture232: capture232.map(|m| Box::new(Run232::new(m))),''')
    s = one(s, "fn record_tiles225(&self,", "fn record_tiles225(&mut self,")
    s = one(s, '            let (n,b)=scene.uploaded();', '''            // Match nora.csv accumulated uploads, including canceled attempts.
            let (n,b) = if self.capture232.is_some() {
                (self.nora_stats.0, self.nora_stats.1)
            } else { scene.uploaded() };''')
    at = '            eprintln!("S07Tiles shot='
    s = one(s, at, '''            if let Some(p) = self.capture232.as_mut().and_then(|r| r.pending.as_mut()) {
                p.active = scene.photo_tiles225();
            }
''' + at)
    s = one(s, '        let (lo, hi) = self.motion219?;', '''        if let Some(run) = &self.capture232 {
            let index = frame.checked_sub(60)?;
            return run.mode.motion(index).then_some(index);
        }
        let (lo, hi) = self.motion219?;''')
    at = "        // Only the readback gate expands. capture() still defines shot and GP identity."
    s = one(s, at, """        if self.capture232.is_some() {
            let lib = self.sample218.library;
            let requested = super::lab218::requested();
            if self.interrupted || v.camera != 0 || v.map || v.preview || !v.rays || !fx
                || !matches!(requested, "F" | "@CANDIDATE@")
                || super::lab218::actual_for(lib) != requested
                || super::lab218::actual() != requested || !super::lab218::partial().is_empty()
                || super::lab218::content() != "9000037dfb342b05"
                || super::lab218::resources() != "b7223c8befd5f07a"
                || base.pixel_format() != COLOR
            {
                self.interrupted = true;
                eprintln!("Duo save error capture232 wrong source or view");
                return;
            }
        }
""".replace("@CANDIDATE@", candidate) + at)
    s = one(s, '        let mut buffer219 = io::BufWriter::new(fs::File::create(&dest)?);', '''        let file = if self.capture232.is_some() {
            fs::File::create_new(&dest)?
        } else { fs::File::create(&dest)? };
        let mut buffer219 = io::BufWriter::new(file);''')
    s = one(s, '        buffer219.flush()?;', '''        buffer219.flush()?;
        drop(buffer219);''')
    s = one(s, '            fs::copy(&dest, motion_path(i))?;', '''            if self.capture232.is_some() {
                let mut from = fs::File::open(&dest)?;
                let mut to = fs::File::create_new(motion_path(i))?;
                if io::copy(&mut from, &mut to)? != from.metadata()?.len() {
                    return Err(io::Error::other("capture232 overlap copy"));
                }
                to.flush()?;
                to.sync_data()?;
            } else { fs::copy(&dest, motion_path(i))?; }''')
    at = '        if let Some(targets) = gp219 {'
    s = one(s, at, '''        if self.capture232.is_some() { self.record232(&dest, &bytes, cmd)?; }
''' + at)
    s = one(s, '        self.write_rows(self.path.join("flight.csv"), &self.frames, &stamps)?;', '''        self.write_rows(self.path.join("flight.csv"), &self.frames, &stamps)?;
        if let Some(run) = &self.capture232 {
            run.finish(&self.path, self.interrupted)?;
        }''')
    at = '        let mut sums = serde_json::Map::new();'
    s = one(s, at, '''        let recording = meta.get("capture232").is_some();
        if recording {
            files.push("capture232.jsonl".into());
            if meta["capture232"] == "two60" {
                for i in (228..=287).chain(459..=518) {
                    files.push(format!("Motion/frame-{i:04}.png"));
                }
            }
        }
        let mut hashes = serde_json::Map::new();
''' + at)
    at = '            match fs::read(path.join(&name)) {'
    s = one(s, at, '''            if recording {
                let file = match fs::File::open(path.join(&name)) {
                    Ok(file) => file,
                    Err(e) if interrupted && e.kind() == io::ErrorKind::NotFound => continue,
                    Err(e) => return Err(e),
                };
                let digest = sha232::digest_reader(file, |part| crc.update(part))?;
                hashes.insert(name.clone(), digest.into());
                sums.insert(name, format!("{:08x}", crc.sum()).into());
                continue;
            }
''' + at)
    s = one(s, '        meta["files_crc32"] = sums.into();', '''        meta["files_crc32"] = sums.into();
        if recording { meta["files_sha256"] = hashes.into(); }''')
    s = one(s, '        fs::rename(tmp, path.join("nora219.json"))', '''        fs::rename(tmp, path.join("nora219.json"))?;
        if recording {
            eprintln!("Duo232 manifest run={} sha256={}", meta["run"].as_str().unwrap_or(""), sha232::sha256_hex(&bytes));
        }
        Ok(())''')
    return (s + "\n" + template("observe232.rs", candidate)
            + "\n// Streamed file digests, f230 SHA compression. Photo receipts only.\n"
            + "mod sha232 {\n" + template("sha232.rs", candidate) + "}\n")


def render(s):
    # Only an active photo trial asks for a snapshot. All failed drawables are
    # cleared when encoding is abandoned, before a retry at the same index.
    at = '            scene.encode(\n                &self.d,'
    s = one(s, at, '''            scene.capture232 = None;
            if let Some(t) = trial.as_ref().filter(|t| t.photos) {
                scene.capture232 = if !v.map && !v.preview && v.rays && v.camera == 0
                    && v.quality == 1 && !v.pose.arc49
                    && session.is_some_and(|s| !s.is_quad() && !s.is_arc49()) {
                    t.snapshot232()
                } else { None };
            }
''' + at)
    at = '        let Some(drawable) = drawable else {'
    s = one(s, at, at + '''
            if let Some(t) = trial.as_mut().filter(|t| t.photos) { t.abandon232(); }''')
    at = '                t.sample218=scene.experiment218;'
    s = one(s, at, at + '''
                if t.photos {
                    if let Some(frame) = scene.capture232.take() { t.encoded232(frame); }
                }''')
    return s


def scene(s):
    s = one(s, 'pub(super) struct Scene {', '''pub(super) struct Scene {
    pub(super) capture232: Option<Box<super::trial::Bindings232>>,
    epoch232: u64,''')
    s = one(s, '            mist_test: MistTest::Normal,', '''            capture232: None,
            epoch232: 0,
            mist_test: MistTest::Normal,''')
    # Return just what bind_rays already sent to slot 20.
    s = one(s, 'fn bind(&self, e: &Encoder, u: &Uniforms, targets: &Targets) {',
            'fn bind(&self, e: &Encoder, u: &Uniforms, targets: &Targets) -> [u32; 3] {')
    s = one(s, '            gp.bind(u,samples,&textures,rays);\n        }',
            '            gp.bind(u,samples,&textures,rays);\n        }\n        sizes')
    # Share the original coalescer so capture cannot re-evaluate visibility.
    s = one(s, '''    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;''', '''    visible: impl FnMut(&'a Tile) -> bool,
) {
    subset_ranges232(tiles, visible, |ix| m.draw(e, ix));
}
fn subset_ranges232<'a>(
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
    mut emit: impl FnMut(Range<u32>),
) {
    let mut ix: Range<u32> = 0..0;''')
    s = one(s, '''            m.draw(e, ix);
            ix = t.far.clone()''', '''            emit(ix);
            ix = t.far.clone()''')
    s = one(s, '''    m.draw(e, ix);
}
// Same uniforms''', '''    emit(ix);
}
// Same uniforms''')
    s = one(s, '''    visible: impl FnMut(&Tile) -> bool,
) {
    let mut mode = None;''', '''    visible: impl FnMut(&Tile) -> bool,
    mut watch: Option<(usize, &mut super::trial::Bindings232)>,
) {
    let mut mode = None;''')
    s = one(s, '''        m.draw(e, ix);
    });
}''', '''        let (a, b) = (ix.start, ix.end);
        m.draw(e, ix);
        if let Some((page, proof)) = watch.as_mut() {
            proof.draw(true, *page, if dry {opaque} else {clipped}, m, a, b);
        }
    });
}''')
    at = '        if self.planar_encoded {\n            let rev = u.mirror();'
    s = one(s, at, '''        if measured && self.capture232.is_some() && self.epoch232 == 0 {
            self.epoch232 = super::gp219::generation();
        }
''' + at)
    s = one(s, '            self.bind(e, &rev, t);', '''            let bound232 = self.bind(e, &rev, t);
            if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                proof.bind(true, self.epoch232, &rev, v, mirror_size(t.size),
                    self.experiment218.library, bound232, hardware.is_some() && !map && !quad && !arc49, &self.city);
            }''')
    s = one(s, '''            for m in &self.city {
                let (opaque, clipped)''', '''            for (page232, m) in self.city.iter().enumerate() {
                let (opaque, clipped)''')
    s = one(s, '''                    |t| visible(&sides, t) && range(t, 0.18),
                );''', '''                    |t| visible(&sides, t) && range(t, 0.18),
                    self.capture232.as_deref_mut().filter(|_| measured).map(|p| (page232, p)),
                );''')
    s = one(s, '''                    |t| visible(&sides, t),
                );''', '''                    |t| visible(&sides, t),
                    None,
                );''')
    s = one(s, '''        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));
        self.bind(e, &u, t);''', '''        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));
        let bound232 = self.bind(e, &u, t);
        if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
            proof.bind(false, self.epoch232, &u, v, t.size,
                self.experiment218.library, bound232, hardware.is_some() && !map && !quad && !arc49, &self.city);
        }''')
    at = '''        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if v3_tap {'''
    s = one(s, at, '''        } else {
            for (page, m) in self.city.iter().enumerate() {
                let pipe = if m.facade { &pipes.facade } else { town };
                e.set_render_pipeline_state(pipe);
                subset_ranges232(&m.scenery, |t| visible(&clip, t) && range(t, detail), |ix| {
                    let (a, b) = (ix.start, ix.end);
                    m.draw(e, ix);
                    if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
                        proof.draw(false, page, pipe, m, a, b);
                    }
                });
            }
        }
        if v3_tap {''')
    at = '''
        if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
            gp.fine('''
    s = one(s, at, '''
        if let Some(proof) = self.capture232.as_deref_mut().filter(|_| measured) {
            proof.fine = fine.iter().map(|(tile, _)| tile.id).collect();
            if traffic.as_ref().map_or(0, |(_, n)| *n) == self.poses.len() as u64 {
                proof.vehicles = Some(self.poses.iter().map(|p| p.map(f32::to_bits)).collect());
            }
        }
''' + at)
    return s


def validator(s, candidate):
    # Keep old parsing and legacy motion limits unchanged for archived packages.
    s = one(s, ",'FW','FC')", ",'FW','FC'," + repr(candidate) + ")")
    at = '''def validate(run_dir, **expected):
    run_dir = Path(run_dir)
    manifest=run_dir/'run.json'
    require(manifest.is_file() and not manifest.is_symlink(),'Missing or linked run.json')
    meta = json.loads(manifest.read_text())'''
    extension = template("parent232.inc", candidate) + "\n" + template("references232.inc", candidate) + "\n" + template("base232.inc", candidate) + "\n" + template("validate232.py", candidate)
    s = one(s, at, extension + '''

def validate(run_dir, **expected):
    run_dir = Path(run_dir)
    manifest=run_dir/'run.json'
    is232=(run_dir/'spec.json').exists() and not manifest.exists()
    if is232:
        require(not run_dir.is_symlink() and not manifest.is_symlink(), 'Linked run')
        meta=spec232(run_dir)
        app232,tiles232=layout232(run_dir,meta)
    else:
        require(manifest.is_file() and not manifest.is_symlink(),'Missing or linked run.json')
        meta = json.loads(manifest.read_text())
        require(meta.get('build')!=232 and meta.get('arm')!=CANDIDATE232
                and 'capture232' not in meta, 'Use the 232 frozen collector spec')
    profile232=meta.get('capture232')''')
    s = one(s, '''    if motion_window is not None:
        motion_indices(motion_window)''', '''    if is232:
        require(motion_window is None, 'No legacy motion on 232')
    elif motion_window is not None:
        motion_indices(motion_window)''')
    s = one(s, '''    app = json.loads((path/'nora219.json').read_text())''',
            '''    app = app232 if is232 else json.loads((path/'nora219.json').read_text())''')
    at = "    names = ['flight.csv','route218.csv','nora.csv']+photos"
    s = one(s, at, at + '''
    if profile232:
        names.append('capture232.jsonl')
        names.extend(name for _,_,_,files in expected232(p) for name in files if '/' in name)''')
    at = '''            result['photos'] = {name:verify_photo(path/name,SIZES[q][2:]) for name in photos}'''
    s = one(s, at, '''            if profile232:
                result['capture232']=capture_check232(path,meta,app,flight,tiles232)
                result['photos']={name:app['files_sha256'][name] for name in photos}
            else:
    ''' + at)
    # The 232 validator only has an offline entry point. Collection remains in
    # the single authorized controller, never in this parser.
    s = s[:s.index("def device_helpers():")] + s[s.index("def main():"):]
    s = s[:s.index("    opts.mode=opts.mode")] + s[s.index("if __name__=="): ]
    s = s[:s.index('"""')] + '"""Offline Nora validation only. Does not launch or copy anything."""\n' + s[s.index("import argparse"):]
    s = s[:s.index("    parser.add_argument('--recover-run'")] + (
        "    parser.add_argument('--offline',type=Path,required=True)\n" + s[s.index("    opts=parser.parse_args()"):])
    s = s[:s.index('        if opts.recover_run:')] + s[s.index('        result=validate(opts.offline'):]
    for line in ("from datetime import datetime", "import runpy", "import subprocess", "import secrets", "import time"):
        s = one(s, line+"\n", "")
    s = one(s, "zlib.error, subprocess.SubprocessError)", "zlib.error)")
    compile(s,NORA,'exec')
    return s
