"""PACE06 runner for the main thread. One real-display run of a patched native
Mac build (sky-apple --features apple-native,arc49). Never builds, installs,
or touches a phone or simulator. Serialize through ../serial.py.

  python3 pace_run.py --app "<...>/SkyArc Apple.app" --route nora --fps 0 \
      --quality 1 --out /Volumes/SkyArcStorage/Diagnostics/Metal217/jobs/PACE06/runs/N-q1-f0-r1

Layout of --out (must not exist):
  launch.json   argv, env, app hash, timeout          (runner)
  stderr.log    process output                        (runner)
  tmp/          TMPDIR for the process                (runner)
  pace/         flight.csv pace.csv events.csv [nora.csv] pace.json   (app)
  summary.json, summary.md                            (analyze.py, unless --no-analyze)
"""
from pathlib import Path
import argparse, hashlib, json, os, signal, subprocess, sys, time

HERE = Path(__file__).resolve().parent
ROUTES = {'nora': 'nora', 'a': 'timing', 'city': 'city'}
# One pass in route seconds. Nora: 2 s lead + 21 s. A per period: legs 1-5 one
# 36 s sweep + 2 s warm-up, legs 6-14 54 s + 9 x 2 s warm-ups = 110 s. City: 2 legs.
PASS = {'nora': 23.0, 'a': 4 * 110.0, 'city': 4 * (5 + 2 + 7 + 2.0)}


def binary(app):
    app = Path(app)
    exe = app / 'Contents/MacOS/SkyArcApple' if app.suffix == '.app' else app
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise SystemExit(f'PACE06: no executable at {exe}')
    return exe


def command(a):
    exe = binary(a.app)
    mode = ROUTES[a.route]
    argv = [str(exe), '--duo', mode, '--run', 'pace06', '--quality', str(a.quality)]
    if a.period is not None:
        if a.route == 'nora' and a.period not in (0, 1):
            raise SystemExit('PACE06: Nora runs period 0 (day) or 1 (clear dusk)')
        argv += ['--only-period', str(a.period)]
    if a.rt_off:
        argv.append('--rt-off')
    out = Path(a.out).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'NORA_'))}
    env.update(SKYARC_PACE_FPS=str(a.fps), SKYARC_PACE_OUT=str(out / 'pace'),
               SKYARC_PACE_START=a.start, TMPDIR=str(out / 'tmp'))
    if a.seconds:
        env['SKYARC_PACE_SECONDS'] = str(a.seconds)
    if a.window:
        env['SKYARC_PACE_WINDOW'] = a.window
    route = a.seconds or (PASS[a.route] / 4 if a.period is not None and a.route != 'nora' else PASS[a.route])
    timeout = route + a.margin
    return exe, argv, env, out, timeout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--app', required=True, help='SkyArc Apple.app or its executable')
    ap.add_argument('--route', choices=sorted(ROUTES), required=True, help='nora | a (14 legs x 4 periods) | city')
    ap.add_argument('--fps', type=int, choices=(0, 40, 45, 48), required=True, help='light-segment cap; 0 = original cadence')
    ap.add_argument('--quality', type=int, choices=(1, 2), default=1, help='1 balanced (1536 + spatial upscale), 2 native')
    ap.add_argument('--period', type=int, choices=(0, 1, 2, 3), help='Nora: 0/1; A: restrict to one period')
    ap.add_argument('--seconds', type=float, help='run time excluding window pauses; laps the route; omit = one pass')
    ap.add_argument('--window', help='WxH points or WxHpx drawable pixels, e.g. 2853x2007px')
    ap.add_argument('--start', choices=('cold', 'warm', 'unspecified'), default='unspecified', help='recorded only')
    ap.add_argument('--rt-off', action='store_true', help='separate RT-off group (default keeps hardware RT)')
    ap.add_argument('--out', required=True, help='new directory, must not exist')
    ap.add_argument('--margin', type=float, default=240., help='startup + save allowance in seconds')
    ap.add_argument('--dry-run', action='store_true', help='print the command and environment only')
    ap.add_argument('--no-analyze', action='store_true')
    a = ap.parse_args()
    exe, argv, env, out, timeout = command(a)
    shown = {k: env[k] for k in sorted(env) if k.startswith('SKYARC_') or k == 'TMPDIR'}
    if a.dry_run:
        print(json.dumps(dict(argv=argv, env=shown, timeout_s=timeout), indent=2, ensure_ascii=False))
        return 0
    if out.exists():
        raise SystemExit(f'PACE06: {out} exists; refusing to overwrite')
    out.mkdir(parents=True)
    (out / 'tmp').mkdir()
    meta = dict(task='PACE06', argv=argv, env=shown, timeout_s=timeout, started=time.time(),
                exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), args=vars(a))
    (out / 'launch.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print('start', out.name, flush=True)
    with (out / 'stderr.log').open('wb') as log:
        # Plain exec from the terminal: no LaunchServices activation, no focus change.
        p = subprocess.Popen(argv, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            code = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.send_signal(signal.SIGINT)
            try:
                code = p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
                code = p.wait()
            meta['timeout'] = True
    meta.update(exit=code, ended=time.time())
    (out / 'launch.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print('exit', code, flush=True)
    if not (out / 'pace' / 'pace.json').is_file():
        print('PACE06: pace.json missing; see stderr.log (streamed CSVs may still be usable)', file=sys.stderr)
        return 1
    if not a.no_analyze:
        return subprocess.call([sys.executable, '-I', str(HERE / 'analyze.py'), str(out / 'pace')])
    return 0


if __name__ == '__main__':
    sys.exit(main())
