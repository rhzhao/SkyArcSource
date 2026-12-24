"""Read-only first submission, period transition and launch record for Duo release tests."""
import csv
import hashlib
import json
import math
import re
import sys
from itertools import groupby
from pathlib import Path


def verify(ok, reason):
    if not ok:
        raise ValueError(reason)


def ms(s):
    m = re.fullmatch(r'([\d.]+)(ns|µs|us|ms|s)', s.strip())
    verify(m,s)
    return float(m[1])*dict(ns=1e-6,µs=1e-3,us=1e-3,ms=1,s=1000)[m[2]]


def p95(values):
    return sorted(values)[math.ceil(len(values)*.95)-1] if values else None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def part(label, block, previous=None):
    # A zero callback breaks the chain. No double-width pseudo intervals.
    gpu = [float(r['gpu_end_s']) for r in block]
    shown = [float(r['present_s']) for r in block]
    verify(all(a<b for a,b in zip(gpu,gpu[1:])),(label,'gpu monotonicity'))
    pairs = [(a,b) for a,b in zip(shown,shown[1:]) if a>0 and b>0]
    verify(all(a<b for a,b in pairs),(label,'present monotonicity'))
    gaps = [(b-a)*1000 for a,b in pairs]
    g = [(b-a)*1000 for a,b in zip(gpu,gpu[1:])]
    def col(name):
        return [float(r[name]) for r in block]
    prior = float(previous['present_s']) if previous else 0
    return dict(window=label,id=block[0]['id'],period=block[0]['period'],
                scene=block[0]['scene'],n=len(block),warmup=sum(v<0 for v in col('t')),
                first_t=block[0]['t'],last_t=block[-1]['t'],
                missing=shown.count(0.),streams=sum(map(int,col('streaming'))),
                thermal='/'.join(sorted(set(r['thermal'] for r in block))),
                first_cpu_ms=block[0]['cpu_ms'],max_cpu_ms=max(col('cpu_ms')),
                first_encode_ms=block[0]['encode_ms'],p95_encode_ms=p95(col('encode_ms')),
                p95_drawable_ms=p95(col('drawable_ms')),p95_gpu_interval_ms=p95(g),
                max_gpu_interval_ms=max(g,default=None),p95_present_ms=p95(gaps),
                max_present_ms=max(gaps,default=None),gap_count=len(gaps),
                previous_present_gap_ms=1000*(shown[0]-prior) if prior>0 and shown[0]>0 else None,
                gt50=sum(x>50 for x in gaps),gt100=sum(x>100 for x in gaps),
                peak_mib=max(col('allocated_bytes'))/1048576)


def analyze(src,out):
    meta=json.loads((src/'run.json').read_text())
    raw=src/'data/flight.csv'
    log=src/'launch.log'
    msg=log.read_text()
    verify(meta['mode'] in ('timing','city','photos'),meta['mode'])
    verify('Apple A20 Pro GPU' in msg and 'hardware RT • 4947196 triangles' in msg, 'device or AS')
    setup=re.search(r'city triangles, (\d+) land triangles, ([\d.]+\S+?) build',msg)
    verify(setup,'missing scene initialization')
    facts=dict(source=str(src),mode=meta['mode'],build=meta['build'],
               launch_sha256=digest(log),flight_sha256=digest(raw),scene_ms=ms(setup[2]))
    for tag,pat in [('N','night N'),('D','daylight D')]:
        m=re.search(r'SkyArc '+pat+r' ready in (\S+) \(\+(\d+) bytes\)',msg)
        facts[tag+'_ready']=bool(m)
        facts[tag+'_ms']=ms(m[1]) if m else None
        facts[tag+'_bytes']=int(m[2]) if m else None
    facts['fallback']=[l for l in msg.splitlines() if 'RT OFF' in l or 'unavailable' in l or 'regular hardware RT' in l]
    with raw.open() as f:
        rows=list(csv.DictReader(f))
    verify(list(dict.fromkeys(r['id'] for r in rows))==meta['ids'],'route')
    verify(all(r['status']=='4' and r['interrupted']=='0' and r['rt']=='1' and
               r['quality']=='1' and r['fx']=='1' for r in rows), 'invalid flight mode')
    facts['peak_mib']=max(int(r['allocated_bytes']) for r in rows)/1048576
    facts['count']=len(rows)
    stats=[]
    if meta['mode']!='photos':
        blocks=[list(g) for k,g in groupby(rows,key=lambda r:r['id'])]
        verify(len(blocks)==len(meta['ids']),'duplicate shot')
        stats.append(part('first60-encoded',rows[:60]))
        prev=None
        for block in blocks:
            stats.append(part('leg-entry',block[:60],prev))
            timed=[r for r in block if float(r['t'])>=0]
            if len(timed)!=len(block):
                stats.append(part('leg-measured',timed[:60],block[len(block)-len(timed)-1]))
            prev=block[-1]
    out.mkdir(parents=True,exist_ok=False)
    (out/'setup.json').write_text(json.dumps(facts,indent=2,ensure_ascii=False)+'\n')
    if stats:
        with (out/'first.csv').open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(stats[0]))
            w.writeheader()
            w.writerows(stats)
    print(facts['build'],facts['mode'],round(facts['scene_ms'],1),facts['N_ms'],facts['D_ms'],
          round(facts['peak_mib'],1),facts['fallback'])


if __name__=='__main__':
    analyze(Path(sys.argv[1]),Path(sys.argv[2]))
