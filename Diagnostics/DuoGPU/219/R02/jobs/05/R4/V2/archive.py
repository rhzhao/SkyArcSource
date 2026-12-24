"""Subset of frozen b220 V-A receipts for the offline topology monitor only."""
from collections import defaultdict
import hashlib
import json
import mmap

# Day/dusk receipts pinned independently of the live working copy.
RUNS = [
    ('02-VO-d0q1','99439bf279650d74c947970e76b6000196670f0b00ed426fc22639686fcdd465'),
    ('01-VO-d1q1','ecf31178ac77d6101853284608c8e5ced3e207ef9cc80877bc8479d701f57ea4'),
]
SERIALS = [1,261,325,565,652]
PAGES = [1,3,22]


def extract(d, out):
    for period, (name, expected) in enumerate(RUNS):
        root = d / 'frames/b220/images/voProof' / name
        receipt = (root/'complete.json').read_bytes()
        assert hashlib.sha256(receipt).hexdigest() == expected
        hashes = json.loads(receipt)['hashes']
        print('archive 220', name, expected)
        def stream(suffix):
            rel = 'data/v3.' + suffix + '.csv'
            with (root/rel).open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
                assert hashlib.sha256(data).hexdigest() == hashes[rel]
                for serial in SERIALS:
                    prefix = b'\n%d,' % serial
                    start = data.find(prefix)
                    if start < 0:
                        assert serial == 652 and suffix == 'rows'
                        continue
                    data.seek(start+1)
                    while (line:=data.readline()).startswith(prefix[1:]):
                        yield list(map(int,line.split(b',')))
        groups = defaultdict(list)
        for serial,phase,w,h,lib,group,first,n,head,tail in stream('groups'):
            assert (phase,w,h,lib,head,tail) == (period,1536,1081,2+period,1,2)
            assert group == len(groups[serial]) and first == sum(g[2] for g in groups[serial])
            assert (n == 0) == (serial == 652) and 0 <= n <= 8190
            groups[serial].append((group,first,n,head,tail))
        pages = {}
        for s,p,g,np,ni,width,main,selected,draws in stream('pages'):
            assert g > 0 and (s,p) not in pages
            pages[s,p] = (g,np,ni,width,main,selected)
        rows = defaultdict(list)
        total = defaultdict(int)
        for row in stream('rows'):
            s,slot,p,t,start,end,first,count,plane,samples,g = row
            assert slot == total[s] and g == pages[s,p][0]
            assert (not plane or not samples) and (p!=3 or not plane)
            rows[s,p].append(row)
            total[s]+=1
        for s in SERIALS:
            assert groups[s] and total[s] == sum(g[2] for g in groups[s])
            assert {p for k,p in pages if k==s} == set(range(1,23))
            with (out/f'{period}-{s}.groups').open('x') as f:
                for group in groups[s]:
                    print(period,s,*group,file=f)
            for p in PAGES:
                with (out/f'{period}-{s}-{p}.rows').open('x') as f:
                    first=sum(len(v) for (k,q),v in rows.items() if k==s and q<p)
                    print(total[s],first,first+len(rows[s,p]),file=f)
                    print(*pages[s,p],file=f)
                    for row in rows[s,p]:
                        print(*row,file=f)
