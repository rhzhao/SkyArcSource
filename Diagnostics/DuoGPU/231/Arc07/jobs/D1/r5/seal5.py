"""Post-analysis independent tie-out to the provided event list and pre-seal integrity checks."""
from shared5 import *
def link_rows():
    external=Y/'observe-repeat'
    observed={}
    for r in read('check/event_records.csv'):
        key=(r['run'],*xy(r),int(r['left']),int(r['right']))
        assert key not in observed
        observed[key]=r
    arms={k[0]for k in observed}
    assert arms=={'obs1-F','obs2-W','obs3-C','obs4-W'}
    def pair(r):
        lhs=int(r['left'].rsplit('_',1)[1]);rhs=int(r['right'].rsplit('_',1)[1])
        return (r['kind'],*xy(r),lhs,rhs)
    color={};trace={}
    for r in read(external/'changes.csv'):
        if r['kind']in arms and r['channel']=='main':
            k=pair(r);assert k not in color;color[k]=nums(r,'dR dG dB dA')
    for r in read(external/'overlap.csv'):
        if r['kind']in arms and int(r['trace_changed']):
            k=pair(r);assert k not in trace;trace[k]=r['before'],r['after']
    assert set(observed)==set(color)|set(trace)
    assert all(nums(observed[k],'dR dG dB dA')==v for k,v in color.items())
    assert all((observed[k]['lhs_words'],observed[k]['rhs_words'])==v for k,v in trace.items())
    assert (len(color),len(trace),len(set(color)&set(trace)),len(observed))==(78,153,24,207)
    print('post-analysis same-arm tie-out, main 78 pairs / trace 153 / both 24 / union 207')
    print('signed main deltas and both endpoint vectors agree')
    for p in [external/'overlap.csv',external/'changes.csv']:print(digest(p),p.name)
def check():
    assert Path.cwd()==A and sys.dont_write_bytecode and __debug__ and Path(os.environ['TMPDIR'])==A/'tmp'
    assert not any(A.rglob('__pycache__'))
    link_rows()
    raw={}
    counts=Counter()
    for sub in ('stage','detail','check'):
        for p in sorted((A/sub).iterdir()):
            counts[p.suffix]+=1
            if p.suffix=='.sha256':
                for row in p.read_text().splitlines():
                    h,k=row.split('  ',1)
                    assert len(h)==64 and raw.setdefault(k,h)==h and (R/k).is_file()
            if p.suffix=='.csv':
                with p.open()as f:
                    reader=csv.reader(f);header=next(reader)
                    assert len(set(header))==len(header),(p.name,header)
                    for n,fields in enumerate(reader):assert len(fields)==len(header),(p.name,n,len(fields),len(header))
    assert counts=={'.csv':134,'.z':148,'.sha256':16}
    print('first-pass artifacts',dict(counts))
    print('distinct pinned files',len(raw),'pinned bytes',sum((R/k).stat().st_size for k in raw))
    assert len(raw)==5737
    for r in read('repeatC/replay.csv'):
        assert r['match']=='1'and digest(A/r['reference']/r['artifact'])==r['hash_or_normalized']
    print('independent replay rows',len(read('repeatC/replay.csv')))
    for d in (A/'report.md',A/'receipt.md'):
        for link in re.findall(r'\]\(([^)]+)\)',d.read_text()):
            assert (A/link).is_file(),link
    print('relative report links pass')
if __name__=='__main__':check()
