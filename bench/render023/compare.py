"""Validate each process and compare the submitted scene with a settled reference.

Usage: python3 -B bench/render023/compare.py /Volumes/SkyArcStorage/Diagnostics/Shadow198
The three repeated views retain their original numbers, with weather as a separate key.
"""
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import sys

from verify import diff, phone, pixels, rows

validate = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'platform/Apple/duo-flight.py'))['validate']
cases = {('06', 0): 3, ('07', 0): 3, ('49', 1): 3, ('49', 2): 3,
         **{(n, 0): 1 for n in ('20', '21', '27', '34', '35', '48', '49')}}
builds = {198: 'phone', 199: 'phone199', 200: 'phone200'}


def compare(root):
    by_key = {}
    for build, name in builds.items():
        for file in sorted((root / name).glob('photos-*/run.json')):
            run = file.parent
            log = (run / 'launch.log').read_text()
            if not (run / 'data/flight.csv').is_file():
                if 'locked' in log.lower() and 'Duo start' not in log:
                    print('Locked before launch, excluded:', run.name)
                    continue
                raise ValueError('Missing capture: ' + str(run))
            meta = json.loads(file.read_text())
            assert meta['build'] == build and not meta['mist_test'] and not meta['full_mirror']
            assert 'hardware RT • 5038538 triangles' in log
            assert 'night N ready' in log and 'daylight D ready' in log
            value = float(re.search(r'initialization Completed ([0-9.]+)ms', log)[1])
            validate(run/'data', 'photos', meta['ids'], weather=meta['weather'])
            (key, _, a, b), = list(phone(run))
            n, w = key[:2]
            assert key[2:] == ('2853', '2007', build, '1536', '1081')
            view, = rows(run / 'data/flight.csv')
            pose = tuple(view[k] for k in 'id period t x y z speed mach bank yaw pitch weather'.split())
            by_key.setdefault((n, int(w), build), []).append((pose, run, a, b, value))
    assert {key: len(samples) for key, samples in by_key.items()} == {
        (n, w, build): count for (n, w), count in cases.items() for build in builds}
    out = []
    for n, w in sorted(cases):
        pose, ref, _, stable, _ = by_key[n, w, 198][0]
        reference = pixels(stable)
        for build in builds:
            for rep, (pv, run, a, b, ms) in enumerate(by_key[n, w, build], 1):
                assert pose == pv
                first, second = pixels(a), pixels(b)
                out.append([n, w, build, rep, run.name, ref.name, ms, *diff(first, second),
                            *diff(second, reference), sha256(a.read_bytes()).hexdigest(),
                            sha256(b.read_bytes()).hexdigest()])
    with (root / 'phone-pairs.csv').open('w') as file:
        writer = csv.writer(file)
        writer.writerow('id weather build rep run ref init_ms redraw gt8 peak x y stable_to_198 stable_gt8 stable_peak stable_x stable_y first_sha256 replay_sha256'.split())
        writer.writerows(out)
    for b in builds:
        selected = [r for r in out if r[2] == b]
        print(b, len(selected), 'first/replay differences', sum(r[7] for r in selected),
              'stable vs 198', sum(r[12] for r in selected),
              'identical PNG pairs', sum(r[-1] == r[-2] for r in selected))


if __name__ == '__main__':
    compare(Path(sys.argv[1]))
