import verify as v,patch as p,os,sys
from pathlib import Path
b=p.frozen(os.environ['A'])
p.LIBS=('hardware',)
h=v.variants(b,p.transform_height)
l=v.variants(b,p.transform_light)
for name in sys.argv[1:]:
    print('Trial',name,flush=True)
    src=l[1]['hardware']
    alt=Path(name).read_text().strip()
    try:
        v.cpu_schedule(b,h,(l[0],{'hardware':p._replace(src,p._function(src,'f5_lake_light'),alt)}))
    except AssertionError as e:print(e)
