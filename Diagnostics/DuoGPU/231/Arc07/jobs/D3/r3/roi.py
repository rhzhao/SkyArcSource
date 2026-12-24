"""Retain all full-frame dependencies of the pre-registered 325 crop. CPU candidates only."""
from common import *
from raw import loadraw
from analyze import index,asnum
import zlib,numpy as np
def roi():
    base=D/'jobs/D1/r3/proof'
    q=D/'jobs/X1/sample.npz'
    inputs=[q,base/'tiles.csv',J/'roi.py',J/'cpu/pixels.csv',J/'raw.py',J/'common.py',J/'analyze.py',
            J/'tile_points.csv',J/'ff_points.csv',J/'host_files.csv',R/'expected_f.csv',R/'expected_tile.csv']
    pts=index(asnum(rows(J/'cpu/pixels.csv')))
    p={(x,y):v for (s,x,y),v in pts.items() if s==325 and v['flags']&8}
    assert len(p)==128*96
    f=groups(R/'expected_f.csv')[325];tile=groups(R/'expected_tile.csv')[325]
    assert sum(o['triangles'] for o in f)==6341445 and len(f)==36 and len(tile)==266
    with np.load(q,allow_pickle=False) as raw:
        assert raw['crop'].tolist()==[704,640]
        keys=[(int(u)<<24)|int(v) for u,v in zip(raw['page'],raw['first'])]
        members=set(keys[1:]);assert len(members)==43871 and set(v>>24 for v in members)=={14,15,16,18}
        assert all(sum(d['page']==k>>24 and d['first_index']<=k&0xffffff<d['end_index'] for d in f)==1 for k in members)
        old={};samples=Counter()
        for x,y,k,z in zip(raw['x'],raw['y'],raw['tid'],raw['z']):
            pt=(704+int(x),640+int(y));assert pt in p and k>0
            if not pt in old or z>=old[pt][0]:old[pt]=(z,keys[k])
            samples[pt]+=1
    assert len(old)==9781 and sum(samples.values())==50257
    visible=defaultdict(set)
    for r in rows(base/'tiles.csv'):
        if r['serial']=='325' and r['visible']==r['in_detail']=='1':
            visible[(r['series'],r['rep'])].add(int(r['tile']))
    assert len(visible)==11 and len({frozenset(t) for t in visible.values()})==1
    active=next(iter(visible.values()))
    dep=defaultdict(lambda:defaultdict(int))
    for label in ('terrain','other','grove'):
        def read(suffix):
            a=base/(label+'-'+suffix+'.csv.z');inputs.append(a)
            return csvread(zlib.decompress(a.read_bytes()))
        tri={int(d['id']):d for d in read('tris') if d['serial']=='325'}
        for r in read('cover'):
            if r['mode']!='0' or int(r['id']) not in tri:continue
            point=int(r['x']),int(r['y'])
            if point not in p:continue
            t=tri[int(r['id'])];kind=t['kind'];page=int(t['page'])
            if (kind=='base' and page in active) or (kind=='fine' and page not in active):continue
            dep[kind][point]=max(dep[kind][point],int(r['depth_bits']))
    ids=sorted(dep)
    slots=Counter()
    for key,v in p.items():
        k=v['id']
        assert k>0
        slots['covered']+=1
        slots['in_X1_source_set']+=int(k in members)
        slots['X1_had_sample']+=int(key in old)
        slots['X1_same_modeled_triangle']+=int(key in old and k==old[key][1])
        slots['air_or_outfit_front']+=int(any(dep[lab].get(key,0)>v['z'] for lab in ('air','outfit')))
        slots['snap_change']+=int(k!=v['snap256'])
    inputs.append(base/'air325.csv')
    registered={(int(d['x']),int(d['y'])) for d in rows(inputs[-1])}
    assert len(registered)==165 and registered=={k for k,v in p.items() if any(dep[t].get(k,0)>v['z'] for t in ('air','outfit'))}
    out=[]
    for kind in ids:
        subset=dep[kind]
        closer={a for a in subset if subset[a]>p[a]['z']}
        out.append([kind,len(subset),len(closer),min(x for x,y in subset),max(x for x,y in subset),min(y for x,y in subset),max(y for x,y in subset)])
    table('xwindow_candidates.csv','kind,covered,closer_than_cpu_facade,min_x,max_x,min_y,max_y',out)
    diag=[]
    for pt in sorted(p,key=lambda a:(a[1],a[0])):
        e=p[pt]
        diag.append([*pt,e['id']>>24,e['id']&0xffffff,e['tag'],e['hits'],e['z'],int(e['id'] in members),samples[pt],old.get(pt,('',0))[1],
                     ' '.join(k for k in ids if pt in dep[k]),' '.join(k for k in ids if dep[k].get(pt,0)>e['z'])])
    table('xwindow.csv','x,y,page,first,tag,hits,z,source_present_in_sample,sample_hits,sample_owner_key,other_candidates,other_closer',diag)
    receipts=[]
    for record in rows(J/'host_files.csv'):
        if record['serial']!='325':continue
        run=record['run'];rep=int(record['rep'])
        path=M/run/f'325-{rep:04}.bgra';inputs.append(path)
        mat,h=loadraw(path);assert record['sha256']==h
        receipts.append((run,rep,record['mode'],sha(mat[640:736,704:832].tobytes())))
    assert len(receipts)==32 and len({d[-1] for d in receipts})==1
    assert not any(r['serial']=='325' and (int(r['x']),int(r['y'])) in p for n in ('tile_points','ff_points') for r in rows(J/(n+'.csv')))
    table('xwindow_reads.csv','run,rep,mode,sha256_bgra',receipts)
    print('Full-window F facade projection',dict(slots))
    print('Same crop bytes',len(receipts),receipts[0][-1])
    print((J/'xwindow_candidates.csv').read_text())
    listed(inputs,'roi_inputs.sha256')
if __name__=='__main__':roi()
