"""For the main thread, in the GPU slot. Image runs on native05, everything else is tools/run4.py.

python3 -B drive.py <batch> <tag> ... [--safe] [--period 0|1] [--pts 558,565] [--start 1]

run4.py already sends --binary native05 to work/host5. Two things are missing there, and are added in
memory only: the tag files accept native03/04 (native05 has the same routes as native03), and MAC_MATH.
--safe sets MAC_MATH=safe for every tag, F included, so a batch is all safe or all normal.
A safe batch must be named safe..., no other batch may be. Always read=1: no timing here.
"""
from pathlib import Path
import argparse, fcntl, re, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]


def settings(base, safe):
    """run4.config for native05."""
    def config(tag, period, binary):
        assert binary == 'native05'
        assert not re.fullmatch(r'(e_)?(Bc|Bcn|Wc|Wcn)', tag), f'{tag}: native05 has the r1 mac_b_route.rs, not for this tag'
        v = dict(base(tag, period, 'native03'))
        assert 'MAC_MATH' not in v
        if safe: v['MAC_MATH'] = 'safe'
        return v
    return config


def options(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('batch'); ap.add_argument('tags', nargs='+'); ap.add_argument('--safe', action='store_true')
    ap.add_argument('--period', type=int, choices=(0, 1), default=0); ap.add_argument('--pts', default='558'); ap.add_argument('--start', type=int, default=1)
    a = ap.parse_args(argv)
    if a.batch.startswith('safe') != a.safe: ap.error('a --safe batch is named safe..., any other batch is not')
    a.pts = list(map(int, a.pts.split(',')))
    return a


def main():
    a = options(sys.argv[1:])
    sys.path.insert(0, str(M / 'tools'))
    import run4
    import check
    run4.config = settings(run4.config, a.safe)
    kinds = set()
    with open(M / 'tmp/gpu.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for i, tag in enumerate(a.tags, a.start):
            for trial in range(24):
                batch = a.batch + (f'r{trial}' if trial else '')
                try:
                    run4.launch(batch, i, tag, a.period, a.pts, 1, 1, True, 'native05')
                    break
                except InterruptedError as e:
                    print(e, flush=True)
                    run4.launch.start = True
            else: raise RuntimeError('frequent compilation')
            kinds.add(check.run(M / 'runs' / f'{batch}-{i:02d}-{tag}'))
            assert len(kinds) == 1, kinds


if __name__ == '__main__':
    main()
