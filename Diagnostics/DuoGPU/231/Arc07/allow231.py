from provenance import *
f=snap(231)
a=load(f/'audit.json')
sp=spec(231)
reviews={}
for name in sys.argv[1:]:
    w=Path('review')/slug(name)/'report.md'
    require(w.is_file() and w.stat().st_size>90,'review file')
    reviews[str(w)]=sha(w)
require(a['spec']==sha(f/'spec.json') and a['source']==sha(f/'source.sha256') and sp['arms']==[],'spec changed')
require(reviews and all(sha(P/p)==h for p,h in sp['scripts'].items()),'reviewed changes')
tools={f:sha(P/f) for f in ('collect.py','provenance.py','check_pair.py','validate228.py','env.sh','allow231.py')}
put(f/'allow.json',dict(at=now(),build=231,allow=True,scope='Arc07 231 daytime q1 Nora F diagnostic only',arms=[],reviews=reviews,audit=sha(f/'audit.json'),tools=tools))
