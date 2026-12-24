from provenance import *
n=int(sys.argv[1])
f=snap(n); a=load(f/'audit.json')
assert n in (228,229,230)
sp=spec(n)
reviews={}
for name in sys.argv[2:]:
    w=Path('review')/slug(name)/'report.md'
    require(w.is_file() and w.stat().st_size>90,'review file')
    reviews[str(w)]=sha(w)
for arm,v in sp['arms'].items():
    p=P/v.split(':')[0]
    require(sha(p)==sha(f/f'{arm}.py')==sp['scripts'][arm],'reviewed revision changed')
require(reviews and a['spec']==sha(f/'spec.json'),'spec changed')
put(f/'allow.json',dict(at=now(),allow=True,scope='device photo comparison only until pixel check',arms=list(sp['arms']),reviews=reviews,audit=sha(f/'audit.json')))
