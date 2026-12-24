"""Analyse completed lab runs only. Keep re-tests, exclusions and thermal groups visible."""
import argparse, csv, hashlib, re, subprocess, sys
from pathlib import Path

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('jobs',type=Path)
    ap.add_argument('root',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--upto',type=int)
    ap.add_argument('--start',type=int,default=1)
    opts=ap.parse_args()
    src=Path(__file__).resolve().parents[1]
    photos,times,inventory=[],[],[]
    for spec in opts.jobs.read_text().splitlines():
        if not spec.strip() or spec.startswith('#'):continue
        name,mode,shots,arms,*rest=spec.split()
        seq=re.fullmatch(r'(.*?)([0-9]+)',name)
        if mode not in ('photos','flight','timing','stages'):continue
        if mode!='photos' and seq and not (opts.start<=int(seq[2])<=(opts.upto or 999)):continue
        if mode=='photos' and opts.start>1:continue
        folder=opts.root/name
        replacement=None
        if not (folder/'valid').exists() and seq and mode in ('flight','timing'):
            retry=opts.root/(seq[1]+str(int(seq[2])+1000))
            if (retry/'valid').exists():
                assert folder.exists() and not (folder/'valid').exists()
                replacement,folder=retry.name,retry
        complete=(folder/'valid').exists()
        inventory.append(dict(spec=spec,name=name,actual=folder.name,
                excluded=bool(replacement),included=complete,source=str(folder),
                sha256=hashlib.sha256((folder/'run.json').read_bytes()).hexdigest() if complete else ''))
        if not complete:continue
        import json
        r=json.loads((folder/'run.json').read_text())
        assert r['mode']==mode and r['build']==191 and r['ids']==shots.split(',') and r['arms']==arms
        assert bool(r['reverse'])==('--reverse' in rest)
        for flag in ('series','seconds','samples'):
            if '--'+flag in rest:assert float(r[flag])==float(rest[rest.index('--'+flag)+1])
        (photos if mode=='photos' else times).append(folder)
    assert inventory and len(set(row['name'] for row in inventory))==len(inventory)
    dst=opts.out
    dst.mkdir()
    with (dst/'batches.csv').open('x') as f:
        w=csv.DictWriter(f,fieldnames=list(inventory[0]));w.writeheader();w.writerows(inventory)
    def run(script,*args):
        with (dst/(script+'.log')).open('x') as out:
            subprocess.run([sys.executable,'-B',src/(script+'.py'),*args],stdout=out,check=True)
    if times:
        run('measure','-o',dst/'timing',*times)
        run('gate',dst/'timing')
    if photos:
        run('compare','-o',dst/'photos',*photos)
    print(dst.name,'complete',len(photos)+len(times),'of',len(inventory),'retries',sum(r['excluded'] for r in inventory))
if __name__=='__main__':main()
