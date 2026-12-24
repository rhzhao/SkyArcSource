"""Join the completed 191 experiments and 192 delivery to the unmodified raw captures.

Usage: python3 bench/render020/phone/ledger.py H Y NEW_DIR [--partial]
H = Diagnostics/7h-20261218, Y = Diagnostics/0.10.20/metal.
No GPU, device, writes to inputs, or flattening of alternative experimental cohorts.
"""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


@lru_cache(None)
def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def check(p, sha):
    require(len(sha) == 64 and digest(p) == sha, f'file mismatch: {p}')
    return str(p)


def read(p):
    with p.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def emit(folder, name, data):
    require(data, f'empty {name}')
    with (folder / name).open('x', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, list(data[0]))
        w.writeheader()
        w.writerows(data)


def index(root, metal, dest, partial=False):
    dest.mkdir(parents=True, exist_ok=False)
    subset, images, frame_pairs, entry, released = [], [], [], [], []
    bundles = {}
    imgs = defaultdict(list)
    runs = set()
    segments = {'entry':20, 'res':21, 'night':22, 'cache':23, 'land':24,
                'sh1':25, 'sh2':25, 'sh3':25, 'final':26}
    media = ['pixel-1','pixel-tree','pixel-res','pixel-resG']
    for series in ['night','sh1','sh2','sh3','cache','land','final']:
        for cohort in (('base',) if series=='final' else ('base','extra')):
            label = series+'-'+cohort
            path = root/'results'/label
            if not (path/'batches.csv').exists():
                require(partial or cohort=='extra', 'missing batches: '+label)
                continue
            rows = read(path/'batches.csv')
            for r in rows:
                if r['included']=='True':
                    check(Path(r['source'])/'run.json', r['sha256'])
            n = sum(r['included']=='True' and r['spec'].split()[1]!='photos' for r in rows)
            if n:
                require(len(read(path/'timing/runs.csv')) == n, label+' timings incomplete')
                bundles[label] = (path/'timing', series)
            if any(r['included']=='True' and r['spec'].split()[1]=='photos' for r in rows):
                media.append('results/'+label+'/photos')
    for label in ('res-primary','res-repeat'):
        bundles[label] = (root/label, 'res')

    # One image index across async callbacks, strictly ordered by the assigned route.
    for name in media:
        for r in read(root/name/'manifest.csv'):
            require(1 <= int(r['id']) <= 56, r['file'])
            p, ref = Path(r['path']), Path(r['reference_path'])
            require(p.name == r['file'] and p.name.startswith(r['id']+'-')
                    and ref.name.startswith(r['id']+'-'), p)
            check(p,r['sha256'])
            check(ref,r['baseline'])
            im = {k:r[k] for k in ('id','period','scene','t','altitude_m','batch',
                  'arm','slot','sample','role','heat','path','sha256','reference_path','baseline')}
            images.append(im)
            if r['role']=='candidate':
                imgs[r['id'],r['arm']].append(im)
    images.sort(key=lambda x:(int(x['id']), x['batch'], int(x['slot']), int(x['sample'])))
    require(len({r['path'] for r in images})==len(images),'duplicate image index')

    for label,(folder,series) in bundles.items():
        raw = {}
        for r in read(folder/'runs.csv'):
            p = Path(r['source'])
            require(r['build']=='191' and p.parent.resolve()==(metal/'phone').resolve(), p)
            require(r['batch'] not in runs, 'repeat across cohorts: '+r['batch'])
            runs.add(r['batch'])
            for leaf,field in [('data/flight.csv','raw_sha256'),('run.json','run_sha256'),
                               ('launch.log','launch_sha256'),('data/stages.csv','stages_sha256')]:
                if r.get(field):
                    check(p/leaf, r[field])
            raw[r['batch']] = r
        pairs = defaultdict(list)
        for r in read(folder/'pairs.csv'):
            x = raw[r['batch']]
            p = Path(x['source'])
            keys = ['series','mode','window','id','heat','arm']
            key = tuple(r[k] for k in keys)
            pairs[key].append(r)
            frame_pairs.append(dict(work='0.10.'+str(segments[series]), set=label,
                                    **{k:r[k] for k in keys+['batch','order','first_step','usable','reason']},
                                    raw=str(p/'data/flight.csv'), sha256=x['raw_sha256'],
                                    stages=str(p/'data/stages.csv') if x.get('stages_sha256') else '',
                                    pairs=str(folder/'pairs.csv')))
        if not (folder/'gate/screen.csv').exists():
            require(pairs and all(key[-1]=='A' for key in pairs), 'missing candidate results: '+label)
            continue  # A-only repeat groups remain separate, with no candidates to screen.
        for r in read(folder/'gate/screen.csv'):
            key = tuple(r[k] for k in keys)
            good = [p for p in pairs[key] if p['usable']=='1']
            base = [p for p in pairs[key[:-1]+('A',)] if p['usable']=='1']
            require((len(good), len(base)) == (int(r['n']), int(r['aa'])), key)
            example = [m for m in imgs[r['id'],r['arm']] if m['heat']==r['heat']]
            sample = min(example, key=lambda m:(int(m['sample']),m['batch'],int(m['slot']))) if example else None
            # Link photographs only by route, arm and heat. Timed runs have no image readback.
            subset.append(dict(work='0.10.'+str(segments[series]), set=label, **r,
                               usable_batches=' '.join(x['batch'] for x in good),
                               control_batches=' '.join(x['batch'] for x in base),
                               separate_sample=sample['path'] if sample else '',
                               separate_A=sample['reference_path'] if sample else '',
                               pairs=str(folder/'pairs.csv'),screen=str(folder/'gate/screen.csv')))
    for r in read(root/'entry-v6/runs.csv'):
        p = Path(r['source'])
        require(r['build']=='191',p)
        entry.append(dict(**r, flight=check(p/'data/flight.csv',r['flight_sha256']),
                          entrance=check(p/'data/entrance.csv',r['side_sha256'])))
    require(len(entry)==18 and sum(int(r['entries']) for r in entry)==108, 'entry coverage')
    if not partial:
        # "timing" is the accepted complete retry. Do not also add its alias
        # "retry-timing", or fill holes from the rejected 07:36 attempt.
        sessions = ('photos', 'city', 'timing', 'repeat-timing')
        timing_hashes = set()
        for session in sessions:
            mode = 'timing' if session == 'repeat-timing' else session
            run = Path((root/'release'/(session+'.ok')).read_text().strip())
            data = run/'data'
            meta = json.loads((run/'run.json').read_text())
            require((meta['mode'],meta['build']) == (mode,192),run)
            ids = ('06','07','20','21','34','35','48','49') if mode == 'city' else tuple(f'{i:02d}' for i in range(1,57))
            require(tuple(meta['ids']) == ids, run)
            frames = data/'flight.csv'
            if mode != 'photos':
                result = json.loads((root/'release'/session/'run.json').read_text())
                check(frames, result['hash'])
                require(Path(result['source']) == frames and result['run'] == run.name, frames)
                require(result['ids'] == meta['ids'] and result['build'] == 192,run)
                if mode == 'timing':
                    timing_hashes.add(result['hash'])
            for shot in ids:
                png = data/(shot+'.png') if mode=='photos' else None
                released.append(dict(build=192, id=shot,mode=mode,session=session,run=run.name,
                                     flight=str(frames),sha256=digest(frames),image=str(png) if png else '',
                                     image_sha256=digest(png) if png else ''))
        require(len(timing_hashes) == 2 and len(released)==176 and sum(bool(r['image']) for r in released)==56,'delivery coverage')
        emit(dest,'release.csv',sorted(released,key=lambda x:(int(x['id']),sessions.index(x['session']))))
    for out,data in [('entry.csv',entry), ('images.csv',images), ('pairs.csv',frame_pairs), ('trials.csv',subset)]:
        emit(dest,out,data)
    stats = dict(partial=partial, timings=len(runs), pairs=len(frame_pairs), entry_runs=len(entry),
                 images=len(images), gate_rows=len(subset), release_rows=len(released),
                 hashed_inputs=digest.cache_info().currsize)
    print(json.dumps(stats, ensure_ascii=False))
    (dest/'counts.json').write_text(json.dumps(stats, indent=2)+'\n')
    (dest/'SHA256SUMS').write_text(''.join(digest(f)+'  '+f.name+'\n' for f in sorted(dest.iterdir()) if f.is_file()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('root','metal','dest'):
        parser.add_argument(arg,type=Path)
    parser.add_argument('--partial',action='store_true')
    a = parser.parse_args()
    index(a.root, a.metal, a.dest, a.partial)
