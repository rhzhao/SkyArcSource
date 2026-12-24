"""Compare the two same-scene frames, including unmodified cold draws."""
from pathlib import Path
import csv, re, sys
from startup import ms, verify, digest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from conditions import read,delta


def run(folder):
    records=[]
    for shot in ('06','07','20'):
        cases = ('untouched clear bind one facade town town-all masked-night masked async repeat'
                 if folder.name=='prime-cost' else 'untouched keep settle async tiny mid clip clip-night full repeat')
        for case in cases.split():
            src=folder/(shot+'-'+case)
            with (src/'poses.csv').open() as f:
                a,b=csv.DictReader(f)
            for key in ('id','pose','weather','visibility','metres','fov','rt'):
                verify(a[key]==b[key],(case,key))
            verify(a['id']==shot and a['weather']==a['visibility']=='0' and a['rt']=='true',src)
            line=src.with_suffix('.log').read_text()
            name=case not in ('untouched','repeat','keep')
            match=re.search(r'^PREP (\S+) (\S+)$',line,re.M)
            verify(bool(match)==name and (not name or match[1]==case),src)
            gpu=re.search(r'^PRIME_GPU (\S+) ([.0-9e+-]+)',line,re.M)
            draws=re.search(r'^PRIME_DRAW (\S+) ([0-9]+)',line,re.M)
            if folder.name=='prime-cost' and name:
                verify(gpu and gpu[1]==case and float(gpu[2])>0,(shot,case))
            first,second=[src/v['path'] for v in (a,b)]
            cold,warm=read(first),read(second)
            if case=='untouched':base=warm
            records.append(dict(id=shot,case=case,preparation_ms=ms(match[2]) if match else 0,
                                force_shadow_refresh=int(case!='keep'),
                                gpu_ms=float(gpu[2]) if gpu else None,draws=int(draws[2]) if draws else None,
                                **delta(cold,warm,'cold_'), **delta(warm,base,'vs_reference_'),
                                first=first,second=second,first_sha256=digest(first),second_sha256=digest(second)))
    with (folder/'results.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,list(records[0]))
        w.writeheader()
        w.writerows(records)


if __name__=='__main__':run(Path(sys.argv[1]))
