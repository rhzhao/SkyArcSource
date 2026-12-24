"""Process the Mac shader_cycle 197-v-198 paired runs and repeated trajectories."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import argparse
import csv
from verify import rows, diff, pixels

ids = ['06','07','20','21','27','34','35','48','49']


def motion(root):
    shots = [root / f'motion{i}' / 'N' for i in (1, 2, 3)]
    names = sorted(p.name for p in shots[0].glob('*.bgra'))
    assert len(names) == len(ids) * 16
    assert all(sum(n.startswith(i+'-') for n in names) == 16 for i in ids)
    assert all(names == sorted(p.name for p in f.glob('*.bgra')) for f in shots)
    with (root / 'motion.csv').open('w') as f:
        w = csv.writer(f)
        w.writerow(['id','ms','repeat','changed','gt8','peak','x','y'])
        for name in names:
            a = pixels(shots[0] / name)
            for j, folder in enumerate(shots[1:], 2):
                v = diff(a, pixels(folder / name))
                w.writerow([*Path(name).stem.split('-'),j,*v])
                if v[0]:
                    print(name, j, *v)


def timing(root, batches, candidate=198):
    paired = defaultdict(list)
    for batch in batches:
        for r in rows(root / batch / 'raw.csv'):
            paired[batch,r['id'],r['pair'],int(r['rep'])].append(r)
    assert set(paired) == {(b,i,p,r) for b in batches for i in ids for p in ('AN','AT') for r in range(4)}
    with (root / 'pairs.csv').open('w') as f:
        w = csv.writer(f)
        w.writerow('batch id pair rep base_ms test_ms extra_ms drift thermal valid'.split())
        for (b,i,p,r), a in sorted(paired.items()):
            assert [(int(x['slot']),int(x['frame'])) for x in a] == [(j,k) for j in range(4) for k in range(3,15)]
            seq = p+p[::-1] if r%2 == 0 else p[::-1]+p
            assert all(x['variant'] == seq[int(x['slot'])] for x in a)
            t = [median(float(x['gpu_ms']) for x in a[j:j+12]) for j in range(0,48,12)]
            h = sorted(set(x['thermal'] for x in a))
            g = t[::3], t[1:3]
            drift = max(abs(x-y)/median((x,y)) for x,y in g)
            x,y = map(median, g if r%2 == 0 else g[::-1])
            w.writerow([b,i,p,r,x,y,y-x,drift,'/'.join(h),int(len(h)==1 and drift <= .10)])
    data = rows(root/'pairs.csv')
    with (root/'cost.csv').open('w') as f:
        w = csv.writer(f)
        w.writerow(f'id thermal version197_ms version{candidate}_ms extra_ms control_max_ms valid reverse controls'.split())
        for i in ids:
            for heat in sorted(set(x['thermal'] for x in data if x['id']==i and x['valid']=='1')):
                a = [x for x in data if x['id']==i and x['thermal']==heat and x['valid']=='1']
                arms = [x for x in a if x['pair']=='AN']
                noise = [abs(float(x['extra_ms'])) for x in a if x['pair']=='AT']
                summary = [i,heat]+[round(median(float(x[k]) for x in arms),4) if arms else '' for k in ('base_ms','test_ms','extra_ms')]
                summary += [round(max(noise),4) if noise else '', len(arms),sum(int(x['rep'])%2 for x in arms),len(noise)]
                print(*summary)
                w.writerow(summary)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('batches', nargs='*')
    p.add_argument('--candidate', type=int, default=198)
    args = p.parse_args()
    if args.batches:
        timing(args.root, args.batches, args.candidate)
    else:
        motion(args.root)
