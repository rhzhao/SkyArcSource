"""Second CPU pass covers every independently discovered raw repeat event and selected controls."""
from shared5 import *
def more(label):
    assert label.isalnum()
    source=A/label
    points=set(map(xy,read(source/'pixels.csv')))
    observed={};rows=[]
    for tag in ('formal','repeat'):
        collect=defaultdict(set)
        for r in read(source/(tag+'_deltas.csv')):
            if r['tag']in ('main','mainZ','a','b','c','d','e'):
                collect[r['run'],xy(r)].add(r['tag'])
        for k,t in sorted(collect.items()):
            run,(s,x,y)=k;observed[k]=t
            rows.append((run,s,x,y,int('main'in t),int(bool(t&set('abcde'))),'+'.join(sorted(t))))
            points.update((s,i,j)for i in range(max(0,x-5),min(W,x+6))for j in range(max(0,y-5),min(H,y+6)))
    for x in range(204,302):
        for y in range(682,738):
            points.add((558,x,y))
    for r in read(source/'formal_examples.csv'):
        if r['run']=='obs2-W':
            s,x,y=xy(r);points.update((s,i,j)for i in (x&~1,x|1)for j in(y&~1,y|1))
    table('events.csv','run serial x y color attachment changed',rows)
    table('pixels.csv','serial x y',sorted(points))
    print('event and model control pass',len(points),len(rows),flush=True)
def run(source,dest):
    assert dest.isalnum()
    path=A/dest;path.mkdir();os.chdir(path);watch();prior()
    more(source);project_metadata()
    cpu('facade',facade_source())
    for tool in ('ground_cpu','other_cpu','grove_cpu'):cpu(tool,T/'proof'/f'{tool}.rs')
    raw_fine();registration()
    for name in ('expected_f.csv','view_check.csv','camera_body.csv','byte_check.csv','more_bytes.csv','active.csv','geo.csv'):
        assert read(name)==read(A/source/name)
    store('detail.sha256')
if __name__=='__main__':run(*sys.argv[1:])
