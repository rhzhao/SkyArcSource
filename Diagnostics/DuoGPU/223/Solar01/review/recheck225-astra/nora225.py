from inspect_runs import *
R=H/'runs/225'
paths=[p for p in sorted(R.iterdir()) if (p/'acquisition.json').is_file() and json.loads((p/'run.json').read_text())['mode']=='nora-photos']
base=next((H/'runs/223').glob('11-*/data/Nora-05.png'))
outlier=next((H/'runs/223').glob('12-*/data/Nora-05.png'))
hist={}
if not paths: print('No archived nora-photos at scan time')

for p in paths:
    data=read_run(p)
    n=rows(data/'nora.csv')
    f=rows(data/'flight.csv')
    log=(p/'launch.log').read_text()
    print('bind types',Counter(re.findall('S07Bind serial=\\d+ (.*)',log)))
    tile=re.findall(r'S07Tiles shot=(\d+) cold=(\w+) t=([.\d-]+) settled=(\w+) pending=(\w+) uploads=(\d+) charged=(\d+) active=(\[[^\]]+\])',log)
    print('tile lines',len(tile),'stopped or error',bool(re.search('worker disconnected|worker unavailable|Terrain tile',log)))
    expected=set(i for i,row in enumerate(n) if row['shot']=='1')
    expected.update(60+int(im.stem.split('-')[-1]) for im in (data/'Motion').glob('frame-*.png'))
    assert len(tile)==len(expected)
    assert expected==set(60+round(30*float(t[2])) for t in tile)
    print('covered serials',sorted(1+i for i in expected))
    for shot,cold,t,settled,pending,uploads,charged,active in tile:
        i=round(float(t)*30)+60
        assert cold=='false' and f[i]['t']==t and f[i]['id']==shot and f[i]['streaming']==str(int(pending=='true')) and (uploads,charged)==(n[i]['uploads'],n[i]['charged_bytes'])
        ids=json.loads(active)
        assert ids==sorted(set(ids))
        if i>=605 and i<=612:
            print('marker',i+1,t,settled,pending,uploads,charged,len(ids),hashlib.sha256(active.encode()).hexdigest()[:12],987 in ids)
        if i==609:
            print('223 same as normal?',sha(base)==sha(data/'Nora-05.png'),'same as outlier?',sha(outlier)==sha(data/'Nora-05.png'))
        hist.setdefault(i,[]).append((p.name,set(ids)))
    a04=hist[564][-1][1]
    a05=hist[609][-1][1]
    print('04 to 05',len(a04),len(a05),'added',sorted(a05-a04),'removed',sorted(a04-a05),'987 retained at both markers',987 in a04 and 987 in a05)
    print('successful uploads after 04 through 05',sum(int(v['uploads']) for v in n[565:610]))
for i,L in sorted(hist.items()):
    if len(L)<2:continue
    name,first=L[0]
    for ident,other in L[1:]:
        if first!=other:print('active delta',i+1,name,ident,sorted(first-other),sorted(other-first))
if len(paths)>1:
    for a,b in itertools.combinations(paths,2):
        common=sorted({p.relative_to(a/'data') for p in (a/'data').rglob('*.png')} & {p.relative_to(b/'data') for p in (b/'data').rglob('*.png')})
        print('pairs:',a.name,b.name,len(common),'different:',[str(p) for p in common if sha(a/'data'/p)!=sha(b/'data'/p)])
