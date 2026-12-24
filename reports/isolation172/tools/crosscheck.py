"""Recheck the two isolation confounders using only frozen captures and frame logs."""
import tarfile
from statistics import median

import numpy as np
from PIL import Image

from analyze import base, cams, groups, raw, read, write


def check_calls():
    with tarfile.open(base/'checks/diagnostic173.tgz') as archive:
        def calls(name):
            text = archive.extractfile(name).read().decode()
            return [line.strip() for line in text.splitlines() if '= scene_ray(' in line]

        original = calls('172.metal')
        glass = [line for line in original if ', false, g,' in line]
        assert len(original) == 3 and len(glass) == 1
        for name in ('isoE', 'isoM'):
            assert calls('graphics/src/apple/'+name+'.metal') == glass


def rgba(path):
    with Image.open(base/path) as image:
        assert image.size == (2853, 2007) and image.mode == 'RGBA'
        return np.asarray(image)


def reflections():
    check_calls()
    records = []
    by_shot = groups(read(base/'images.csv'), lambda r: r['id'])
    for shot in cams:
        probes = {r['variant']: r for r in by_shot[shot]}
        ref = probes['M']['reference']
        assert all(probes[k]['reference'] == ref for k in 'DEHM')
        a = rgba(ref)
        m = rgba(probes['M']['file'])
        mask = (a[:, :, :3] != m[:, :, :3]).any(axis=2)
        assert mask.sum() == int(probes['M']['changed'])
        assert np.array_equal(a[:, :, 3], m[:, :, 3])
        # Use exact coordinate matches. H's empirical RGB range is not a material ID.
        e, d, h = [rgba(probes[k]['file'])[mask] for k in 'EDH']
        colors = h[:, :3]
        in_band = ((colors >= [120, 117, 111]) & (colors <= [127, 124, 118])).all(axis=1)
        same = (e == m[mask]).all(axis=1)
        overlap = (d[:, :3] != a[mask][:, :3]).any(axis=1)
        records.append(dict(id=shot, M_changed=int(mask.sum()), M_equal_E_RGBA=int(same.sum()),
                            M_in_D_changed=int(overlap.sum()), M_outside_D=int((~overlap).sum()),
                            M_in_H_color_range=int(in_band.sum()), E_changed=int(probes['E']['changed']),
                            A=ref, **{k: probes[k]['file'] for k in 'DEHM'}))
    write('checks/reflection-overlap.csv', records)
    return records


def order():
    records = []
    for run in ('ta', 'ta2'):
        # Recompute pooled frame rates from the original timestamps, independently
        # of the slots and pairs CSV, preserving the frame gaps inside each slot.
        rows = read(raw/run/'flight.csv')
        steps = groups(rows, lambda r: int(r['step']))
        for shot in ('07', '21', '35'):
            start = min(i for i, block in steps.items()
                        if block[0]['id'] == shot and block[0]['block'] == 'G')
            prior = steps[start-1][0]['block']
            assert prior == ('H' if run == 'ta2' else 'F')
            rates = []
            for i, expected in enumerate('AGGA'):
                block = steps[start+i]
                assert all((r['id'], r['variant'], r['thermal'], r['streaming']) ==
                           (shot, expected, '2', '0') for r in block)
                ts = [float(r['present_s']) for r in block if float(r['segment_s']) >= .45]
                assert ts[0] > 0 and ts[-1] - ts[0] >= 1 and all(x < y for x,y in zip(ts, ts[1:]))
                rates.append((len(ts)-1, ts[-1] - ts[0]))
            def fps(*slots):
                return sum(rates[i][0] for i in slots)/sum(rates[i][1] for i in slots)
            drift = 100*abs(fps(3)-fps(0))/fps(0,3)
            records.append(dict(id=shot, run=run, prior=prior, A0=fps(0), G1=fps(1), G2=fps(2),
                                A3=fps(3), drift_pct=drift, delta_fps=fps(1,2)-fps(0,3),
                                drift_le10=int(drift <= 10)))
    records.sort(key=lambda r: (r['id'], r['run']))
    write('checks/proxy-order.csv', records)
    return records


if __name__ == '__main__':
    rows = reflections()
    print('M changed / same E / overlapping D / outside D / H range',
          *(sum(r[k] for r in rows) for k in list(rows[0])[1:6]))
    proxy = order()
    for filt in ('all','drift_le10'):
        by_id = groups([r for r in proxy if filt=='all' or r[filt]], lambda r: r['id'])
        assert len(by_id) == 3
        value = median(median(r['delta_fps'] for r in shot) for shot in by_id.values())
        ref = next(r for r in read(base/'sensitivity.csv') if r['filter']==filt
                   and r['thermal']=='2' and r['arm']=='G' and r['mode']=='timing')
        assert abs(value - float(ref['median_by_view'])) < 1e-5
        print('G',filt,'Δ FPS',round(value,5))
