"""FX08 private host overlay. First run FX02.apply on a fresh stock/lab copy.

The only two slot inputs are full-sized immutable grids from the same builder.
M217_BOUND is the A/B mask (00 by default). Compare masks require identical
shader sources and SEA settings. No shader changes or process-env mutation.
"""
from hashlib import sha256
from pathlib import Path

ROOT = Path("/Volumes/SkyArcStorage")
SPRINT = ROOT / "Diagnostics/Sprint217"
TRACE = "graphics/src/apple/trace.rs"
INPUTS = "graphics/src/apple/inputs.rs"
SCENE = "graphics/src/apple/scene.rs"
REPLAY = "bench/render025/replay.rs"
EXPECTED = {
    TRACE: "7bd3018eb835d04bb0ac7d083cb4a286b97be5330b2f059ed384ebe34d37f1cd",
    INPUTS: "7cf6294ac852899f0c9b5c5f114f30a3e7b63be90e8a7ea6848bbeee097a70b6",
    SCENE: "1141bf99cfb76ee0a78ab98dd9acd8d6ec6745649a39b9cacf75f8e17e131d3b",
    REPLAY: "195820d27c7f34086fd7aeef61342891c92674636f7fe443c5e08860e245073b",
}
KEYS = ("00", "01", "11", "10")


def once(src, anchor, output):
    if src.count(anchor) != 1:
        raise ValueError(f"FX08 missing or duplicate anchor: {anchor[:80]!r}")
    return src.replace(anchor, output, 1)


def trace(src):
    # Leave FX02's normal scene entry and tests intact. The paired path
    # supplies explicit flags, so no ambient LBND option can taint arm A.
    flags = '''        let opt_in = |key: &str| {
            std::env::var_os(key).as_deref() == Some(std::ffi::OsStr::new("1"))
        };
        let enabled = opt_in("SKYARC_LBND");
        let audit = opt_in("SKYARC_LBND_AUDIT");
'''
    src = once(src, flags, "")
    start = "    pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {\n"
    return once(src, start, start + flags + r'''        self.sun_bounds217(blocks, enabled, audit);
    }

    // FX08. Project both copies before fit()/finish_fleet() on this builder.
    pub(super) fn bounds_pair217(&self, base: &mut [[f32; 4]]) -> Vec<[f32; 4]> {
        use std::time::Instant;
        let t = Instant::now();
        let mut next = base.to_vec();
        let copied = Instant::now();
        self.sun_bounds217(base, false, false);
        let first = Instant::now();
        self.sun_bounds217(&mut next, true, false);
        let second = Instant::now();
        eprintln!(
            "FX08 entries={} copy_ms={:.6} build0_ms={:.6} build1_ms={:.6}",
            base.len(), (copied-t).as_secs_f64()*1e3,
            (first-copied).as_secs_f64()*1e3, (second-first).as_secs_f64()*1e3
        );
        let check = Instant::now();
        const N: usize = 768;
        const HEAD: usize = N * N;
        assert_eq!(base.len(), next.len());
        assert!(base.len() >= HEAD + 128*128);
        let tail0: &[u8] = bytemuck::cast_slice(&base[HEAD..]);
        let tail1: &[u8] = bytemuck::cast_slice(&next[HEAD..]);
        assert!(tail0 == tail1, "FX08 non-header records changed");
        let mut lower = [0usize; 2];
        let mut zero = [0usize; 2];
        let mut drop_max = [0u32; 2];
        let mut present = [[0usize; 2]; 2];
        let mut at_height = [[[0usize; 4]; 2]; 2];
        let mut witness = [None; 2];
        for i in 0..HEAD {
            let a = base[i];
            let b = next[i];
            for k in [0, 1, 3] {
                assert_eq!(a[k].to_bits(), b[k].to_bits(), "FX08 cell={i} component={k}");
            }
            let (x, z) = (i%N, i/N);
            let guard = x.min(z).min(N-1-x).min(N-1-z) < 20;
            let pack = |v: f32| {
                assert!((0.0..=16_777_215.0).contains(&v) && v.fract()==0., "FX08 cell={i}");
                if guard { assert_eq!(v as u32, 0xff_ffff, "FX08 guard={i}"); }
                [v as u32 & 4095, (v as u32) >> 12]
            };
            let (old, new) = (pack(a[2]), pack(b[2]));
            if guard { continue; }
            for j in 0..2 {
                assert!(new[j] <= old[j], "FX08 widened cell={i} channel={j}");
                for (arm, h) in [old[j], new[j]].into_iter().enumerate() {
                    present[arm][j] += usize::from(h > 0);
                    for (k, y) in [0, 25, 100, 250].into_iter().enumerate() {
                        at_height[arm][j][k] += usize::from(h > y + 8);
                    }
                }
                if new[j] < old[j] {
                    lower[j] += 1;
                    zero[j] += usize::from(new[j] == 0);
                    if old[j]-new[j] > drop_max[j] {
                        drop_max[j] = old[j]-new[j];
                        witness[j] = Some((x,z,old[j],new[j]));
                    }
                }
            }
        }
        for (j, time) in [crate::period::TimeOfDay::Day, crate::period::TimeOfDay::Dusk]
            .into_iter().enumerate()
        {
            eprintln!(
                "FX08 period={time:?} sun={:?} interior={} nonzero0={} nonzero1={} y_0_25_100_250_0={:?} y_0_25_100_250_1={:?} lower={} zero={} max_drop={} witness_x_z_old_new={:?}",
                time.sun(), (N-40)*(N-40), present[0][j], present[1][j],
                at_height[0][j], at_height[1][j], lower[j], zero[j], drop_max[j], witness[j]
            );
            assert!(lower[j] > 0, "FX08 no active delta or FX02 fallback: {time:?}");
        }
        // Fingerprints compare runs of the same binary only. Bitwise audits
        // above are independent of these fingerprints.
        let fingerprint = |grid: &[[f32; 4]]| {
            use std::hash::Hasher;
            let mut h = std::collections::hash_map::DefaultHasher::new();
            h.write(bytemuck::cast_slice(grid));
            h.finish()
        };
        let (id0, id1) = (fingerprint(base), fingerprint(&next));
        eprintln!("FX08 unchanged_xyw_guard_tail=true grid0={id0:016x} grid1={id1:016x} audit_ms={:.6}",
            check.elapsed().as_secs_f64()*1e3);
        next
    }

    fn sun_bounds217(&self, blocks: &mut [[f32; 4]], enabled: bool, audit: bool) {
''')


def inputs(src):
    src = once(src, "    blocks: Buffer,\n", '''    blocks: Buffer,
    // FX08: spare buffer, and addresses identifying both live shared grids.
    // Compare addresses only. The buffers are retained until after all commands.
    spare217: Option<(Buffer, [usize; 2])>,
''')
    src = once(src, "        blocks: &[[f32; 4]],\n", '''        blocks: &[[f32; 4]],
        refined217: Option<&[[f32; 4]]>,
''')
    upload = '''        let blocks = buffer(d, bytemuck::cast_slice(cells))
            .ok_or_else(|| "blocks: allocation failed".to_string())?;
'''
    src = once(src, upload, '''        let start217 = std::time::Instant::now();
''' + upload + r'''        let spare217 = if let Some(alt) = refined217 {
            let first = std::time::Instant::now();
            assert_eq!(alt.len(), cells.len());
            let spare = buffer(d, bytemuck::cast_slice(alt))
                .ok_or_else(|| "FX08 refined blocks allocation failed".to_string())?;
            let second = std::time::Instant::now();
            assert_eq!(blocks.length(), std::mem::size_of_val(cells) as u64);
            assert_eq!(blocks.length(), spare.length());
            let identities = [blocks.contents() as usize, spare.contents() as usize];
            assert!(!identities.contains(&0) && identities[0] != identities[1]);
            spare.set_label("City reflection grid FX08 refined");
            eprintln!("FX08 bytes_each={} upload0_ms={:.6} upload1_ms={:.6}",
                blocks.length(), (first-start217).as_secs_f64()*1e3, (second-first).as_secs_f64()*1e3);
            Some((spare, identities))
        } else { None };
''')
    src = once(src, "            blocks,\n", "            blocks,\n            spare217,\n")
    bind = "    pub fn bind(&self, enc: &RenderCommandEncoderRef) {"
    return once(src, bind, r'''    pub(super) fn select_bound217(&mut self, requested: bool) -> bool {
        let (other, identity) = self.spare217.as_mut().expect("FX08 missing paired grid");
        if self.blocks.contents() as usize != identity[usize::from(requested)] {
            std::mem::swap(&mut self.blocks, other);
        }
        let live = self.blocks.contents() as usize;
        assert_eq!(live, identity[usize::from(requested)]);
        assert_eq!(other.contents() as usize, identity[usize::from(!requested)]);
        live == identity[1]
    }

''' + bind)


def scene(src):
    start = "    pub fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Result<Self, String> {\n"
    src = once(src, start, r'''    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn select_bound217(&mut self, requested: bool) -> bool {
        self.inputs.select_bound217(requested)
    }

''' + start + '''        Self::build217(d, q, gate, false)
    }

    pub(super) fn build217(d: &DeviceRef, q: &CommandQueueRef, gate: Gate, dual217: bool) -> Result<Self, String> {
''')
    src = once(src, '''        if let Some(b) = builder.as_mut() {
            b.add(&terrain, true);
            b.sun_bounds(&mut blocks);
        }
''', '''        let mut refined217 = None;
        if let Some(b) = builder.as_mut() {
            b.add(&terrain, true);
            if dual217 {
                refined217 = Some(b.bounds_pair217(&mut blocks));
            } else {
                b.sun_bounds(&mut blocks);
            }
        }
''')
    src = once(src, "        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;\n",
               '''        let inputs = Inputs::new(d, heights, &ridge, &blocks, refined217.as_deref())?;
        drop(refined217);
''')
    stock = '                assert!(!map && !quad && !arc49 && !s.arc49 && u.seat[2] >= -5.0, "expected Arc07");\n'
    return once(src, stock, stock + '''                assert_eq!(u.optics[0], 1., "FX08 hardware RT only");
                assert_eq!(Vec3::from_slice(&u.sun), time.sun(), "FX08 stale solar direction");
                assert_eq!(u.sun[3], time.look().intensity, "FX08 stale solar gain");
                if direct {
                    assert_eq!(time == TimeOfDay::Day, u.sun[3] > 0.5);
                    assert!(matches!(time, TimeOfDay::Day | TimeOfDay::Dusk));
                }
''')


def replay(src):
    stages = '    let stages_run=mode=="stages";\n'
    src = once(src, stages, r'''    let bounds217=match env::var("M217_BOUND") {
        Err(env::VarError::NotPresent) => "00".to_owned(),
        other => other.expect("M217_BOUND requires UTF-8"),
    };
    assert!(matches!(bounds217.as_str(),"00"|"01"|"10"|"11"), "bad M217_BOUND");
    let compare217=matches!(bounds217.as_str(),"01"|"10");
    if compare217 {
        assert!(matches!(switches.as_str(),"00"|"11"), "FX08 isolate SEA");
    }
    eprintln!("FX08 M217_BOUND={bounds217} M211_SEA={switches} aircraft=Arc07");
    let mut slots217=std::io::BufWriter::new(fs::File::create(dst.join("bound217.csv")).unwrap());
    writeln!(slots217,"id,ms,weather,vis,lib,quality,rep,slot,arm,mask,selected,first_serial,last_serial,sea,skip").unwrap();
''' + stages)
    src = once(src, "let mut scene=Scene::build(&d,&q,Default::default()).unwrap();",
               "let mut scene=Scene::build217(&d,&q,Default::default(),true).unwrap();")
    code = '                    let code=fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap();\n'
    src = once(src, code, "")
    branch = '                    if let Some(dir)=env::var_os("M211_BASE") {\n'
    src = once(src, branch, code + branch)
    base = '                        let base=fs::read_to_string(PathBuf::from(dir).join(format!("{lib}.metal"))).unwrap();\n'
    src = once(src, base, base + '''                        if compare217 {assert!(base==code, "FX08 unequal shader sources {lib}");}
''')
    src = once(src, '''                        eprintln!("211 reference override {lib}");
                    }
''', r'''                        eprintln!("211 reference override {lib}");
                    } else if compare217 {
                        let original=match lib {
                            "hardware"=>include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")),
                            "daylight"=>include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")),
                            "clear_dusk"=>include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")),
                            "nocturnal"=>include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")),
                            _=>unreachable!(),
                        };
                        assert!(original==code.as_str(), "FX08 source differs from embedded {lib}");
                    }
''')
    slot = "                        for (slot,arm) in order.chars().enumerate() {\n"
    src = once(src, slot, slot + r'''                            // The preceding slot waited for its final command. Select once
                            // here, before any priming, passes, or measured encodes.
                            let requested217=bounds217.as_bytes()[usize::from(arm=='B')]==b'1';
                            let selected217=scene.select_bound217(requested217);
                            assert_eq!(selected217,requested217);
                            let first217=serial+1;
''')
    end = '''                            if arm=='B' {scene.exchange211(lib,other);}
                        }
'''
    src = once(src, end, '''                            writeln!(slots217,"{id:02},{ms},{weather},{vis},{lib},{quality},{rep},{slot},{arm},{bounds217},{},{first217},{serial},{},{}",
                                selected217 as u8,scene.sea_proof as u8,scene.sea_hidden as u8).unwrap();
''' + end)
    save = '''                        for (i,label) in [(0,"A"),(1,"B")] {save211(&dst.join(label).join(&file),w,h,&images[i]);}
'''
    src = once(src, save, save + '''                        // Preserve all four samples through the original A/B/repeat
                        // outputs and the original diff rows before rejecting this run.
                        if compare217 && images.windows(2).any(|p| p[0]!=p[1]) {
                            slots217.flush().unwrap();
                            delta.flush().unwrap();
                            raw.flush().unwrap();
                            panic!("FX08 IMAGE ALARM {file} mask={bounds217}, inspect AA/BB/AB/AB2");
                        }
''')
    return once(src, "        if stages_run {stages::reset();}", '''        slots217.flush().unwrap();
        if stages_run {stages::reset();}''')


def private_root(root):
    folder = Path(root).resolve(strict=True)
    if not folder.is_dir() or ROOT not in folder.parents:
        raise ValueError("FX08 requires an external private lab copy")
    protected = (ROOT / "Workspace", SPRINT / "frozen", SPRINT / "proof", SPRINT / "lab",
                 SPRINT / "stock/lab", SPRINT / "stock/frozen", SPRINT / "stock/proof")
    ancestors = {str(p).casefold() for p in (folder, *folder.parents)}
    if any(str(p).casefold() in ancestors for p in protected):
        raise ValueError("FX08 refuses original or protected input")
    return folder


def apply(root: Path):
    """Apply to a private copy *after* FX02.apply(root). Return relative pre/post SHA256."""
    folder = private_root(root)
    planned = {}
    for name, edit in ((TRACE, trace), (INPUTS, inputs), (SCENE, scene), (REPLAY, replay)):
        path = folder / name
        if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"FX08 needs an unlinked private file: {name}")
        before = path.read_bytes()
        if sha256(before).hexdigest() != EXPECTED[name]:
            raise ValueError(f"FX08 unexpected {name} SHA; use a fresh stock/lab copy plus FX02")
        planned[name] = edit(before.decode("utf-8")).encode("utf-8")
    # All file identity, digest, and anchor checks precede any write.
    for name, blob in planned.items():
        (folder / name).write_bytes(blob)
    return {name: (EXPECTED[name], sha256(blob).hexdigest()) for name, blob in planned.items()}
