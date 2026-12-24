"""Read only serial 250 of historical 220. This is not an R4 proof."""
import csv,json,mmap
from pathlib import Path
from verify import digest,ROWS
ROOT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/voProof')
for name in ['01-VO-d1q1','02-VO-d0q1']:
    folder=ROOT/name
    path=folder/'data/v3.rows.csv'
    assert digest(path)==json.loads((folder/'complete.json').read_text())['hashes']['data/v3.rows.csv']
    with path.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        assert data.readline().decode().strip()==ROWS
        start=data.find(b'\n250,')
        end=data.find(b'\n251,',start)
        assert 0<start<end
        rows=[list(map(int,x.split(b','))) for x in data[start+1:end].splitlines()]
    assert all(x[0]==250 and x[1]==i and not(x[8] and x[9]) for i,x in enumerate(rows))
    kept=[x for x in rows if not x[8]]
    hits=[x for x in kept if x[9]]
    assert hits and any(x[9] for x in kept[:16])
    print('historical 220',name,'serial 250',len(rows),'slots',len(kept),'kept',len(hits),'positive, first',hits[0])
