"""Rebuild the published timing tables from the original measurements."""
from pathlib import Path
from statistics import median, quantiles
import csv
import re

HERE = Path(__file__).resolve().parent
DATA = HERE / 'checks'


def read(name):
    with (DATA / (name + '.csv')).open() as src:
        return list(csv.reader(src))


def save(name, header, rows):
    with (HERE / (name + '.csv')).open('w', newline='') as dest:
        writer = csv.writer(dest)
        writer.writerow(header.split())
        writer.writerows(rows)


def stats(samples):
    return [round(median(samples), 4),
            round(quantiles(samples, n=100, method="inclusive")[94], 4)]


def collect():
    timing = []
    memory = []
    cameras = {}
    for mode in ['fixed', 'motion']:
        for build, version in [(163, 'old'), (164, 'new')]:
            series = {}
            for run in [1, 2]:
                name = f'{mode}-{version}{run}'
                text = (DATA / (name + '.log')).read_text()
                assert '8772752 triangles' in text and 'test result: ok' in text
                memory.append([mode, build, run] + [
                    int(re.search(r'(\d+)  ' + label, text)[1])
                    for label in ('maximum resident set size', 'peak memory footprint')])
                rows = read(name)
                if mode == 'motion':
                    rows = rows[1:]
                views = sorted({r[0] for r in rows})
                assert views == (['03', '15', '20', '25', '33', '34'] if mode == 'fixed'
                                 else ['03', '33', '34'])
                for view in views:
                    seq = [r for r in rows if r[0] == view]
                    a, b, cpu = series.setdefault(view, ([], [], []))
                    if mode == 'motion':
                        assert [int(r[1]) for r in seq] == list(range(361))
                        positions = [r[6:9] for r in seq]
                        assert cameras.setdefault(view, positions) == positions
                        for prev, cur in zip(seq[60:], seq[61:]):
                            a.append(1000 * (float(cur[3]) - float(prev[3])))
                            b.append(1000 * (float(cur[3]) - float(cur[2])))
                            cpu.append(float(cur[4]))
                    else:
                        assert [int(r[1]) for r in seq] == list(range(1, 121))
                        a.extend(float(r[2]) for r in seq[60:])
                        b.extend(float(r[3]) for r in seq[60:])
            for view, (a, b, cpu) in series.items():
                assert min(a) > 0 and min(b) > 0
                timing.append([mode, view, build, len(a), *stats(a), *stats(b),
                               *(stats(cpu) if cpu else ['', '']), sum(x > 1000/60 for x in a)])
    save('timing', 'mode view build n elapsed_p50_ms elapsed_p95_ms gpu_time_p50_ms gpu_time_p95_ms encode_p50_ms encode_p95_ms over_16_67_ms', timing)
    save('memory', 'mode build run max_rss_bytes peak_footprint_bytes', memory)
    stages = []
    for n in ['0', '1b', '2d', '3']:
        stream = read('passes' + n)
        text = (DATA / ('profile' + n + '.log')).read_text()
        for view in sorted({r[0] for r in stream}):
            allocated = int(re.search(r'allocation\[' + view + r'\] (\d+) B', text)[1])
            steady = [r for r in stream if r[0] == view and int(r[1]) > 60]
            for label in dict.fromkeys(r[2] for r in steady):
                part = [r for r in steady if r[2] == label]
                assert len(part) == 60
                stages.append([n, view, label,
                               *[round(median(float(r[k]) for r in part), 5) for k in [3,4,5,6,7]],
                               allocated])
    save('stages', 'round view pass vertex_ms fragment_ms vertex_start_ms fragment_start_ms frame_cpu_encode_ms allocated_bytes', stages)


if __name__ == '__main__':
    collect()
