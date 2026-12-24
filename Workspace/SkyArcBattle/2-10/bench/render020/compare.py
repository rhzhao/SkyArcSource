"""Read-only RGB comparison of numbered A20 Pro lab photos (Pillow, NumPy).

python3 -B bench/render020/compare.py -o "$X/pixel01" "$X"/phone/pics*/
Capture AA78A, or AA7878A for duplicate candidate exposures. Slot 00 is
reported separately as first_A. Slot 01 is the matched warm reference. Only
later A slots expand the per-channel reference interval. 'outside' is blank
without a repeated warm A at matching heat. gt8 counts pixels whose largest
channel error exceeds 8 levels. It is a locator, not an acceptance threshold.
hotspots.csv lists up to five affected tiles per frame. repeats.csv compares
each repeated candidate to its first capture and reports the intersection of
their error locations relative to A. Empty tables are omitted.
Coordinates are zero-based from top left. Rectangle right/bottom are exclusive.
No screenshots are generated or renamed. All rows retain original image IDs.
"""
import io
import sys
from collections import defaultdict

import numpy as np
from PIL import Image, ImageChops

sys.dont_write_bytecode = True
from measure import arguments, batches, require, sha, write


def photo_name(r):
    return f"{r['id']}-{int(r['slot']):02}-{r['variant']}-{int(r['pose']):02}.png"


def rgb(path, digest, cache):
    """Validate each distinct PNG before using a hash equality shortcut."""
    if digest not in cache:
        raw = path.read_bytes()
        require(sha(raw) == digest, f'changed input {path}')
        with Image.open(io.BytesIO(raw)) as im:
            require(im.format == 'PNG' and im.mode in ('RGB', 'RGBA') and im.size == (2853, 2007),
                    f'unexpected image format {path}')
            cache[digest] = im.convert('RGB')
    return cache[digest]


def difference(a, b, high=None):
    """Max absolute RGB delta to one reference or its observed interval."""
    if high is None or high is b:
        if a is b:
            return None
        d = ImageChops.difference(a, b)
    else:
        d = ImageChops.lighter(ImageChops.subtract(b, a), ImageChops.subtract(a, high))
    rect = d.getbbox()
    if rect:
        return rect, np.asarray(d.crop(rect)).max(axis=2)


def stats(delta):
    if delta is None:
        return dict(changed=0, gt8=0, peak=0, x='', y='', box='')
    (left, top, right, bottom), a = delta
    y, x = np.unravel_index(a.argmax(), a.shape)
    return dict(changed=int(np.count_nonzero(a)), gt8=int(np.count_nonzero(a > 8)), peak=int(a[y,x]),
                x=left+int(x), y=top+int(y), box=f'{left} {top} {right} {bottom}')


def hotspots(delta, identity, basis):
    # Rank 64x64 tiles by number of >8 outliers, then peak and changed count.
    if delta is None:
        return
    (left, top, right, bottom), a = delta
    tiles = []
    for y in range(top//64*64, bottom, 64):
        for x in range(left//64*64, right, 64):
            u, v = max(x, left), max(y, top)
            b = a[v-top:y+64-top, u-left:x+64-left]
            if not b.any():
                continue
            cell = stats(((u, v, min(x+64,right), min(y+64,bottom)), b))
            cell['box'] = f'{x} {y} {min(x+64,2853)} {min(y+64,2007)}'
            tiles.append(cell)
    tiles.sort(key=lambda t: (-t['gt8'], -t['peak'], -t['changed']))
    for rank, cell in enumerate(tiles[:5], 1):
        yield dict(identity, basis=basis, rank=rank, **cell)


def points(delta, threshold):
    if delta is None:
        return np.empty(0, dtype=np.int64)
    (left, top, _, _), a = delta
    y, x = np.nonzero(a > threshold)
    return (y+top)*2853 + x+left


def compare_pose(data, rows, batch, results):
    # Groups are made from a validated plan, never from filesystem order.
    cache = {}
    for r in rows:
        r['file'] = photo_name(r)
        r['sha256'] = sha((data / r['file']).read_bytes())
    def image(r):
        return rgb(data / r['file'], r['sha256'], cache)
    ref = rows[1]
    warm = [r for r in rows[1:] if r['variant'] == 'A']
    low = high = reference = image(ref)
    for r in warm[1:]:
        if image(r) is not reference:
            low, high = ImageChops.darker(low, image(r)), ImageChops.lighter(high, image(r))
    first = {}
    for r in rows:
        arm, slot = r['variant'], int(r['slot'])
        role = ('first_A' if slot == 0 else 'reference' if slot == 1 else
                'repeat_A' if arm == 'A' else 'candidate')
        ident = dict(batch=batch, id=r['id'], slot=slot, arm=arm, sample=int(r['pose']),
                     file=r['file'], reference=ref['file'])
        entry = dict(ident, step=r['step'], period=r['period'], scene=r['scene'], t=r['t'], altitude_m=r['y'],
                     role=role, heat=r['thermal'], reference_heat=ref['thermal'], sha256=r['sha256'],
                     baseline=ref['sha256'], warm_A=len(warm), controls=' '.join(q['file'] for q in warm))
        results['manifest'].append(dict(entry, path=str((data/r['file']).resolve()),
                                        reference_path=str((data/ref['file']).resolve())))
        if r is ref:
            continue
        current = image(r)
        raw = difference(current, reference)
        record = dict(entry, **stats(raw))
        highlight, basis = raw, 'reference'
        if role == 'candidate':
            same_heat = all(a['thermal'] == r['thermal'] for a in warm)
            calibrated = len(warm) > 1 and same_heat and r['thermal'] in ('0', '1', '2')
            record['calibrated'] = int(calibrated)
            if calibrated:
                highlight = raw if low is reference else difference(current, low, high)
                basis = 'outside'
                record.update({'outside_'+k: v for k,v in stats(highlight).items()})
            if arm in first:
                prior, prior_raw, prior_delta, prior_basis = first[arm]
                compare_delta, compare_basis = highlight, basis
                if prior_basis != basis:
                    prior_delta, compare_delta, compare_basis = prior_raw, raw, 'reference'
                repeat = dict(ident, previous=prior['file'], basis=compare_basis, heat=r['thermal'],
                              previous_heat=prior['thermal'], **stats(difference(current, image(prior))))
                # Intersection uses exactly the same camera and sample. Adjacent
                # poses are different moments, never replicate exposures.
                for key, threshold in [('both_changed', 0), ('both_gt8', 8)]:
                    common = np.intersect1d(points(prior_delta, threshold), points(compare_delta, threshold), assume_unique=True)
                    repeat[key] = len(common)
                    if len(common):
                        repeat[key+'_x'], repeat[key+'_y'] = int(common[0]%2853), int(common[0]//2853)
                results['repeats'].append(repeat)
            elif any(q['variant'] == arm for q in rows[slot+1:]):
                first[arm] = r, raw, highlight, basis
        results['pixels'].append(record)
        results['hotspots'].extend(hotspots(highlight, ident, basis))
        # Keep only warm controls and candidate images needed by a later slot.
        if current is not reference and not any(v[0]['sha256'] == r['sha256'] for v in first.values()):
            cache.pop(r['sha256'], None)


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['batch'], r['arm'], r['role']].append(r)
    for (batch, arm, role), group in groups.items():
        peak = max(group, key=lambda r: r['peak'])
        summary = dict(batch=batch, arm=arm, role=role, images=len(group),
                       changed_frames=sum(r['changed'] > 0 for r in group),
                       changed=sum(r['changed'] for r in group), gt8=sum(r['gt8'] for r in group),
                       peak=peak['peak'], worst_file=peak['file'] if peak['peak'] else '', x=peak['x'], y=peak['y'])
        if role == 'candidate':
            summary['calibrated'] = sum(r['calibrated'] for r in group)
        if all('outside_changed' in r for r in group):
            summary.update(outside_changed=sum(r['outside_changed'] for r in group),
                           outside_gt8=sum(r['outside_gt8'] for r in group),
                           outside_peak=max(r['outside_peak'] for r in group))
        yield summary


def main():
    args = arguments(__doc__, photos=True)
    results = {k: [] for k in ('runs', 'manifest', 'pixels', 'hotspots', 'repeats')}
    for path, run, info, blocks in batches(args, photos=True):
        data = path / 'data'
        groups = defaultdict(list)
        for (row,) in blocks:
            groups[row['id'], row['pose']].append(row)
        expected = {photo_name(r) for (r,) in blocks}
        actual = {p.name for p in data.glob('*.png')}
        require(expected == actual, f'{path} missing or extra PNGs: {sorted(expected ^ actual)}')
        results['runs'].append(info)
        for key in sorted(groups):
            compare_pose(data, groups[key], info['batch'], results)
        print(path.name, len(expected), 'images,', len(groups), 'matched poses', flush=True)
    for name in ('manifest', 'pixels', 'hotspots', 'repeats'):
        results[name].sort(key=lambda r: (r['id'], r['batch'], r['slot'], r['sample']))
    results['summary'] = list(summarize(results['pixels']))
    write(args.out, results)
    print('batch arm role images changed_frames changed gt8 peak worst_file x y calibrated outside_changed outside_gt8 outside_peak')
    for r in results['summary']:
        print(*r.values())


if __name__ == '__main__':
    main()
