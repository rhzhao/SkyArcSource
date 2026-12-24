from pathlib import Path
p=Path('patch.py')
s=p.read_text()
def replace(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
replace('from pathlib import Path','from pathlib import Path\nimport json')
replace('# Independent of material code.',"""PASS = (
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
)

# Independent of material code.""")
replace('    if (s_20.part == 3.5f && (k_8 == 32.f', '''    if (s_20.part == 1.0f && n_26.y < 0.7f) gp.bits |= 100u;
    if (s_20.part == 8.0f) gp.bits |= 108u;
    if (s_20.part == 3.5f && (k_8 == 32.f''')
replace("""def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    if mode not in ('split', 'on') or 'GP219' in src or sha256(src.encode()).hexdigest() not in DIGESTS:
        raise ValueError('GP219 needs one unmodified frozen 218 RT library and on/split/off')""","""def transform_rt(src: str, mode='on') -> str:
    # Strict five-library interface for versions of M1 which reject pass-through.
    if sha256(src.encode()).hexdigest() not in DIGESTS:
        raise ValueError('not one of the five frozen RT libraries')
    return transform(src, mode)


def transform(src: str, mode='on') -> str:
    digest = sha256(src.encode()).hexdigest()
    if mode not in ('off','split','on') or digest not in DIGESTS + PASS:
        raise ValueError('GP219 needs one unmodified frozen 218 library and on/split/off')
    if mode == 'off' or digest in PASS:
        return src""")
replace("        s = s[:pos] + '    GP219 gp = {};\\n' + body + s[end:]", """        # Excluded from the ray denominator, but still real depth winners.
        if mode == 'on' and name in ('deck_fs','air_fs','skin_fs'):
            body = f"    gp.bits = {121 if name == 'deck_fs' else 122}u;\\n" + body
        s = s[:pos] + '    GP219 gp = {};\\n' + body + s[end:]""")
replace('gp.request(trial.as_ref().is_some_and(|t| t.wants_gp219()));','gp.request(cmd, trial.as_ref().is_some_and(|t| t.wants_gp219()));')
replace('''        if gp219 && (!matches!(mode, "photos" | "nora-photos")''','''        if !super::gp219::configure(args, mode, gp219) {
            eprintln!("Duo save error GP219 invalid or unavailable diagnostic plane");
            return None;
        }
        if gp219 && (!matches!(mode, "photos" | "nora-photos")''')
replace('''"--rt-off" | "--meter" | "--verify"''','''"--rt-off" | "--meter" | "--verify" | "--verify-tour" |
                "--map" | "--drone" | "--arc49" | "--full-mirror" | "--mist-test" | "--photo-weather" |
                "--experiment218" | "--meter-recover" | "--diag219" | "--v3-proof" | "--v3-hiz"''')
replace("    return [\n        ('mod.rs',", "    return snapshot_edits() + [\n        ('mod.rs',")
replace("""    draw = (base[start:town] + '        let town = &pipes.town;\\n' +""","""    draw = (base[start:town] + '''        let town = &pipes.town;
        #[cfg(any(target_os = "ios", test))]
        let town = if mixed_night {
            self.gp219_night.as_ref().expect("GP219 checked paired town")
        } else {
            town
        };
''' +""")
replace('''            if gp.requested.get() && measured && !mixed_night && !map && !v.map && !v.preview''','''            #[cfg(any(target_os = "ios", test))]
            let has_town = !mixed_night || self.gp219_night.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let has_town = true;
            if gp.requested.get() && measured && has_town && !map && !v.map && !v.preview''')
replace('''                let mut u = u;
                u.direction[3] = 219.;''','''                gp.before.set(self.gp219_snapshot(&u, v, mixed_night));
                let mut u = u;
                u.direction[3] = 219.;''')
replace('''            gp.ready.set(measured && gp.requested.get() && self.poses.len() as u64 == n
                && gp.poses.take().is_some_and(|poses| poses == self.poses));''','''            if measured && gp.requested.get() {
                #[cfg(any(target_os = "ios", test))]
                let mixed = eligible_night && self.night_town.is_some();
                #[cfg(not(any(target_os = "ios", test)))]
                let mixed = false;
                gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n);
            }''')
replace('def host_sources(files):','def host_sources(files, g3=False):')
replace("    files['gp219.rs'] = Path(__file__).with_name('gp219.rs').read_text()", """    files['trial.rs'] = cold_route(files['trial.rs'])
    files['gp219.rs'] = Path(__file__).with_name('gp219.rs').read_text()
    if g3:
        files['gp219.rs'] = one(files['gp219.rs'], 'const EXTRA: &[Plane] = &[];', extra_planes())
        files['pipeline.rs'] = one(files['pipeline.rs'], '        let p = lab::pick(lib, a);',
            '        let p = super::gp219::pick(lib, lab::pick(lib, a));')""")
replace('def apply(root: Path):','def apply(root: Path, g3=False):')
replace('    root = Path(root).resolve(strict=True)',"""    root = Path(root).absolute()
    if root.resolve(strict=True) != root:
        raise ValueError('GP219 refuses a linked root')""")
replace('    out = host_sources(files)','    out = host_sources(files, g3)')
replace("    if 'fn lib_origin(' not in (apple/'lab218.rs').read_text():", """    if any(k not in (apple/'lab218.rs').read_text() for k in ('fn lib_origin(', 'fn partial(', 'fn seal(')):""")
p.write_text(s)
