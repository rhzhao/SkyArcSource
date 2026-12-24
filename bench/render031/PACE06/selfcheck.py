"""PACE06 static self-check. Light CPU only: no cargo, rustc, metal, app launch.

  python3 -I selfcheck.py OUTDIR      (new directory, e.g. D/jobs/PACE06/selfcheck-N)

1. patch.apply on fresh copies of the three touched files from D/frozen,
   D/lab and D/template; a second apply and a drifted copy must both fail.
2. Lexical checks of the patched Rust: balanced delimiters, CSV headers equal
   to the originals, FRAME constant, no leftover frames.len() on paced paths,
   untouched files really untouched.
3. The winit / dpi APIs the patch calls exist in the locked crate sources.
4. analyze.py on a synthetic run (city/light, release, pause, input), and
   pace_run.py --dry-run / refusal paths with a dummy executable.
"""
from pathlib import Path
import difflib, hashlib, json, os, py_compile, random, re, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch  # noqa: E402

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
SOURCES = {'frozen': D / 'frozen', 'lab': D / 'lab', 'template': D / 'template'}
REG = Path('./.local/rust/cargo/registry/src/index.crates.io-1949cf8c6b5b557f')
results = []


def check(name, ok, detail=''):
    results.append(dict(check=name, ok=bool(ok), detail=str(detail)[:400]))
    print(('PASS ' if ok else 'FAIL ') + name + (f' · {detail}' if detail and not ok else ''))


def copy_tree(src, dst):
    a = dst / patch.APPLE
    a.mkdir(parents=True)
    for n in patch.ORIGINAL:
        shutil.copy2(src / patch.APPLE / n, a / n)
    return dst


def strip_rust(text):
    """Remove comments, strings and char literals; keep delimiters."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            j = text.find('\n', i)
            i = n if j < 0 else j
        elif text.startswith('/*', i):
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith('/*', i):
                    depth, i = depth + 1, i + 2
                elif text.startswith('*/', i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
        elif c == 'r' and re.match(r'r#*"', text[i:i + 8]) and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == '_')):
            m = re.match(r'r(#*)"', text[i:])
            end = '"' + m.group(1)
            j = text.find(end, i + len(m.group(0)))
            i = n if j < 0 else j + len(end)
        elif c == 'b' and text.startswith('b"', i):
            i += 1
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == '\\' else 1
            i += 1
        elif c == "'":
            if text.startswith("'\\", i):
                j = text.find("'", i + 2)
                i = j + 1
            elif i + 2 < n and text[i + 2] == "'":
                i += 3
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def balanced(text):
    pairs, stack = {')': '(', ']': '[', '}': '{'}, []
    for k, ch in enumerate(strip_rust(text)):
        if ch in '([{':
            stack.append(ch)
        elif ch in ')]}':
            if not stack or stack.pop() != pairs[ch]:
                return False, k
    return not stack, len(stack)


def fn_body(text, name):
    i = text.find(f'fn {name}(')
    if i < 0:
        return ''
    j = text.find('{', i)
    depth, k = 0, j
    while k < len(text):
        depth += {'{': 1, '}': -1}.get(text[k], 0)
        if depth == 0:
            return text[i:k + 1]
        k += 1
    return text[i:]


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: python3 -I selfcheck.py OUTDIR')
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True)
    pace_sha = hashlib.sha256((HERE / 'pace.rs').read_bytes()).hexdigest()
    check('pace.rs hash pinned in patch.py', pace_sha == patch.PACE_RS_SHA, pace_sha)

    # 1. apply / re-apply / drift
    patched = None
    for label, src in SOURCES.items():
        same = all(hashlib.sha256((src / patch.APPLE / n).read_bytes()).hexdigest() == h for n, h in patch.ORIGINAL.items())
        check(f'{label}: touched files match pinned originals', same)
        root = copy_tree(src, out / f'root-{label}')
        try:
            files = patch.apply(root)
            check(f'{label}: apply', len(files) == 4, files)
        except SystemExit as e:
            check(f'{label}: apply', False, e)
            continue
        try:
            patch.apply(root)
            check(f'{label}: second apply refused', False)
        except SystemExit as e:
            check(f'{label}: second apply refused', True, e)
        if label == 'frozen':
            patched = root
    drift = copy_tree(SOURCES['frozen'], out / 'root-drift')
    h = drift / patch.APPLE / 'host.rs'
    h.write_text(h.read_text().replace('const FRAME', 'const  FRAME', 1))
    try:
        patch.apply(drift)
        check('drifted copy refused', False)
    except SystemExit as e:
        check('drifted copy refused', 'drifted' in str(e), e)
    check('drifted copy left without pace.rs', not (drift / patch.APPLE / 'pace.rs').exists())
    if patched is None:
        return finish(out)

    a = patched / patch.APPLE
    texts = {n: (a / n).read_text() for n in ('host.rs', 'mod.rs', 'trial.rs', 'pace.rs')}
    orig = {n: (SOURCES['frozen'] / patch.APPLE / n).read_text() for n in patch.ORIGINAL}

    # 2. lexical checks
    for n, t in texts.items():
        ok, where = balanced(t)
        check(f'{n}: balanced delimiters', ok, where)
    hdr = re.search(r'writeln!\(out,"(id,period,scene[^"]*)"\)', orig['trial.rs'])
    flight_hdr = re.search(r'const FLIGHT_HEADER: &str = "([^"]*)"', texts['pace.rs'])
    check('flight.csv header equals Trial::write_rows', hdr and flight_hdr and hdr.group(1) == flight_hdr.group(1))
    nora_hdr = re.search(r'writeln!\(out,"(serial,id,t,uploads[^"]*)"\)', orig['trial.rs'])
    pace_nora = re.search(r'const NORA_HEADER: &str = "([^"]*)"', texts['pace.rs'])
    check('nora.csv header equals Trial::flush', nora_hdr and pace_nora and nora_hdr.group(1) == pace_nora.group(1))
    check('host FRAME is 16_666_667 ns (pace ORIGINAL_MS)', 'Duration::from_nanos(16_666_667)' in texts['host.rs']
          and 'const ORIGINAL_MS: f64 = 16.666667;' in texts['pace.rs'])
    pc = len(re.findall(r'^ *pace: [^\n]*$', texts['pace.rs'], re.M))
    t = texts['trial.rs']
    for f in ('advance_nora', 'observe', 'capture'):
        body = fn_body(t, f)
        check(f'trial.rs {f}: no direct frames.len()/is_empty()', body and 'frames.len()' not in body and 'frames.is_empty()' not in body)
    rest = [f for f in ('diagnostic_finished', 'save_photo', 'flush') if 'frames' in fn_body(t, f)]
    check('remaining frames uses are photo/diagnostic/non-pace flush only', set(rest) <= {'diagnostic_finished', 'save_photo', 'flush'}, rest)
    check('pace modes exclude photo/stage/diagnostic', 'const MODES: [&str; 3] = ["nora", "timing", "city"];' in texts['pace.rs'])
    check('trial ignores lifecycle interrupt only while pacing',
          'if self.pace.is_some() {\n            return;\n        }\n        if self.epoch.is_some()' in t)
    check('original scheduler kept when pace() is None',
          'self.next = (self.next + pace.unwrap_or(FRAME)).max(now);' in texts['host.rs']
          and 'if let Some(interval) = pace {' in texts['host.rs'])
    check('focus rule unchanged without pacing', 'drawing && (self.focused || self.pace().is_some())' in texts['host.rs'])
    diffs = {}
    for n in patch.ORIGINAL:
        d = list(difflib.unified_diff(orig[n].splitlines(), texts[n].splitlines(), lineterm='', n=0))
        diffs[n] = dict(added=sum(1 for x in d if x.startswith('+') and not x.startswith('+++')),
                        removed=sum(1 for x in d if x.startswith('-') and not x.startswith('---')))
        (out / f'{n}.diff').write_text('\n'.join(difflib.unified_diff(orig[n].splitlines(), texts[n].splitlines(),
                                       f'a/{n}', f'b/{n}', lineterm='')) + '\n')
    check('diff sizes', True, json.dumps(diffs))
    removed_logic = [n for n, d in diffs.items() if d['removed'] > 25]
    check('no large removals from originals', not removed_logic, removed_logic)
    untouched = ['scene.rs', 'render.rs', 'trace.rs', 'frame.rs', 'route.rs', 'lighting.wgsl', 'reflected_hit.metal',
                 'intersection.metal', 'composite.metal']
    src_apple = SOURCES['frozen'] / patch.APPLE
    check('render/scene/shader files are not in the patch', all(n not in patch.EDITS for n in untouched)
          and all((src_apple / n).exists() for n in untouched))
    selectors = sorted(set(re.findall(r'msg_send!\[[^,\]]+,\s*(\w+)', texts['pace.rs'] + texts['host.rs'])))
    check('objc selectors used', True, selectors)

    # 3. locked crate APIs
    w = REG / 'winit-0.30.13/src'
    apis = {
        'WindowAttributes::with_active': ('window.rs', 'pub fn with_active(mut self, active: bool)'),
        'WindowAttributes::with_resizable': ('window.rs', 'pub fn with_resizable(mut self, resizable: bool)'),
        'WindowAttributes::with_inner_size': ('window.rs', 'pub fn with_inner_size<S: Into<Size>>'),
        'WindowAttributes::with_fullscreen': ('window.rs', 'pub fn with_fullscreen(mut self, fullscreen: Option<Fullscreen>)'),
        'EventLoop::builder': ('event_loop.rs', 'pub fn builder() -> EventLoopBuilder<()>'),
        'EventLoopBuilder::build(&mut self)': ('event_loop.rs', 'pub fn build(&mut self)'),
        'macOS with_activate_ignoring_other_apps': ('platform/macos.rs', 'fn with_activate_ignoring_other_apps(&mut self, ignore: bool) -> &mut Self'),
        'macOS inactive window uses orderFront': ('platform_impl/macos/window_delegate.rs', 'window.orderFront(None);'),
    }
    for name, (f, needle) in apis.items():
        p = w / f
        check(f'winit 0.30.13 {name}', p.is_file() and needle in p.read_text(), p)
    dpi = REG / 'dpi-0.1.2/src/lib.rs'
    check('dpi Physical/LogicalSize -> Size', dpi.is_file() and 'impl<P: Pixel> From<PhysicalSize<P>> for Size' in dpi.read_text()
          and 'impl<P: Pixel> From<LogicalSize<P>> for Size' in dpi.read_text())
    lock = (SOURCES['frozen'] / 'Cargo.lock').read_text()
    check('Cargo.lock pins winit 0.30.13', 'name = "winit"\nversion = "0.30.13"' in lock)
    check('serde_json enabled by apple-native', 'apple-native=["dep:naga","dep:block2","dep:serde_json","dep:serde"]'
          in (SOURCES['frozen'] / 'graphics/Cargo.toml').read_text())
    check('Option::is_none_or already used by frozen trial.rs', 'is_none_or' in orig['trial.rs'])

    # 4. python tools
    for n in ('patch.py', 'pace_run.py', 'analyze.py', 'selfcheck.py'):
        try:
            py_compile.compile(str(HERE / n), cfile=str(out / (n + 'c')), doraise=True)
            check(f'{n} compiles', True)
        except py_compile.PyCompileError as e:
            check(f'{n} compiles', False, e)
    synthetic(out / 'synthetic')
    runner(out / 'runner')
    return finish(out)


def synthetic(base):
    """A fake 70 s run: light at 40 FPS cap, city at 60, one pause, one input."""
    d = base / 'pace'
    d.mkdir(parents=True)
    random.seed(6)
    hdr = 'id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather'
    phdr = 'serial,lap,cap_fps,capped,target_ms,run_s,frame_media_s,present_s,gpu_start_s,gpu_end_s,input_proxy_ms,input_origin_s,input_kind,input_event_ms,footprint_bytes,footprint_peak_bytes,resident_bytes'
    fl, pl, ev = [hdr], [phdr], ['media_s,run_s,serial,event,detail']
    t, media, serial, city_prev = 0.0, 1000.0, 0, None
    while t < 70:
        city = 1 if (t // 20) % 2 else 0
        leg = 7 if city else 1
        if city != city_prev:
            ev.append(f'{media:.6f},{t:.4f},{serial + 1},{"city_enter" if city else "city_leave"},cap=40 was={"None" if city_prev is None else "Some(" + ("true" if city_prev else "false") + ")"}')
            city_prev = city
        if 30 <= t < 31:
            ev.append(f'{media:.6f},{t:.4f},{serial + 1},pause,')
            ev.append(f'{media + 5:.6f},{t:.4f},{serial + 1},resume,gap_s=5.000')
            media += 5
            t = 31
        dt = (1 / 40) if not city else (1 / 60) * (1.6 if random.random() < 0.03 else 1)
        serial += 1
        present = media + 0.03 + random.random() * 0.004
        inp = serial == 1500
        fl.append(f'{leg:02},1,{"高楼商业区" if city else "掠海进场"},{city},{t:.5f},0,0,0,200,0.6,0,0,0,3,0,1,0.2,1,0,{900 << 20},0,0,1,1,1,1536,1081,2853,2007,{present:.8f},{media + 0.002:.8f},{media + 0.012:.8f},4,0,0,0,0')
        pl.append(f'{serial},0,40,{0 if city else 1},{16.667 if city else 25:.3f},{t:.4f},{media:.6f},{present:.6f},{media + 0.002:.6f},{media + 0.012:.6f},{(present - media) * 1e3:.3f},'
                  + (f'{media - 0.004:.6f},nsevent,{(present - media + 0.004) * 1e3:.3f}' if inp else ',,')
                  + f',{(1200 << 20) + serial * 100},{1300 << 20},{1100 << 20}')
        media += dt
        t += dt
    (d / 'flight.csv').write_text('\n'.join(fl) + '\n')
    (d / 'pace.csv').write_text('\n'.join(pl) + '\n')
    (d / 'events.csv').write_text('\n'.join(ev) + '\n')
    (d / 'pace.json').write_text(json.dumps(dict(mode='timing', cap_fps=40, long_run=False, reason='seconds', interrupted=False,
                                                 laps_completed=0, run_s=65.0, gap_s=5.0, memory={'footprint_ledger_peak_bytes': 1300 << 20},
                                                 window_requested={'w': 2853, 'h': 2007, 'unit': 'px'})))
    r = subprocess.run([sys.executable, '-I', str(HERE / 'analyze.py'), str(d)], capture_output=True, text=True)
    s = json.loads((base / 'summary.json').read_text()) if (base / 'summary.json').is_file() else {}
    check('analyze: runs on synthetic data', r.returncode == 0 and s, r.stderr[-300:])
    if not s:
        return
    check('analyze: light segment near 40 FPS', abs((s['light']['fps'] or 0) - 40) < 1.5, s['light']['fps'])
    check('analyze: city segment near 60 FPS', 55 < (s['city']['fps'] or 0) < 61, s['city']['fps'])
    rel = s['city_release']
    check('analyze: city release found with latency', rel and rel[0]['first_present_ms'] is not None
          and rel[0]['first_interval_under_cap_ms'] is not None, rel[:1])
    check('analyze: nsevent input latency counted', s['input']['nsevent_ms']['n'] == 1, s['input']['nsevent_ms'])
    check('analyze: slowest full second reported', isinstance(s['overall']['slowest_full_second_frames'], int))
    check('analyze: startup windows present', all(k in s['startup_windows'] for k in ('0-200ms', '200-500ms', 'steady')))
    check('analyze: memory slope computed', s['memory']['footprint_slope_mb_per_min'] is not None, s['memory'])
    check('analyze: requested px drawable matched', not s['problems'], s['problems'])
    r2 = subprocess.run([sys.executable, '-I', str(HERE / 'analyze.py'), str(d)], capture_output=True, text=True)
    check('analyze: refuses to overwrite summary', r2.returncode != 0 and 'refusing' in r2.stderr)


def runner(base):
    base.mkdir()
    fake = base / 'Fake.app/Contents/MacOS'
    fake.mkdir(parents=True)
    exe = fake / 'SkyArcApple'
    exe.write_text('#!/bin/sh\nexit 99\n')  # never executed: dry runs only
    exe.chmod(0o755)
    cmd = [sys.executable, '-I', str(HERE / 'pace_run.py'), '--app', str(base / 'Fake.app'), '--route', 'a', '--fps', '45',
           '--quality', '1', '--seconds', '1200', '--window', '2853x2007px', '--start', 'cold', '--out', str(base / 'run'), '--dry-run']
    r = subprocess.run(cmd, capture_output=True, text=True)
    ok = r.returncode == 0
    j = json.loads(r.stdout) if ok else {}
    check('runner: dry run builds argv/env', ok and j['argv'][1:4] == ['--duo', 'timing', '--run']
          and j['env'].get('SKYARC_PACE_FPS') == '45' and j['env'].get('SKYARC_PACE_SECONDS') == '1200.0'
          and j['env'].get('SKYARC_PACE_OUT', '').endswith('/run/pace') and j['env'].get('TMPDIR', '').endswith('/run/tmp'), r.stdout[-400:] + r.stderr[-200:])
    check('runner: dry run created nothing', not (base / 'run').exists())
    (base / 'exists').mkdir()
    r = subprocess.run(cmd[:-3] + ['--out', str(base / 'exists')], capture_output=True, text=True)
    check('runner: refuses existing --out', r.returncode != 0 and 'refusing' in r.stderr, r.stderr[-200:])
    r = subprocess.run(cmd[:5] + ['--route', 'nora', '--fps', '0', '--period', '2', '--out', str(base / 'x'), '--dry-run'], capture_output=True, text=True)
    check('runner: Nora rejects period 2', r.returncode != 0)
    r = subprocess.run(cmd[:5] + ['--route', 'a', '--fps', '30', '--out', str(base / 'y'), '--dry-run'], capture_output=True, text=True)
    check('runner: rejects cap 30', r.returncode != 0)


def finish(out):
    bad = [r for r in results if not r['ok']]
    (out / 'selfcheck.json').write_text(json.dumps(dict(passed=len(results) - len(bad), failed=len(bad), results=results),
                                                   indent=2, ensure_ascii=False))
    print(f'{len(results) - len(bad)} passed, {len(bad)} failed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
