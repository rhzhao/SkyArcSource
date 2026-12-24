from inspect_runs import *
R=H/'runs/225'
completed={int(p.name[:2]):p for p in R.iterdir() if p.name[:2].isdigit() and (p/'acquisition.json').is_file()}
def tiles(i):
    return dict(re.findall(r'S07Tiles shot=(\d+) cold=false .*?active=(\[[^\]]+\])',(completed[i]/'launch.log').read_text()))
for ids in [(5,6,1),(8,7,2)]:
    if any(i not in completed for i in ids):continue
    a,s,p=[completed[i]/'data' for i in ids]
    imgs=sorted(a.glob('*.png'))
    print('paths',ids,'images',len(imgs),'A=S',sum(sha(im)==sha(s/im.name) for im in imgs),'A=P',sum(sha(im)==sha(p/im.name) for im in imgs),'same active',sum(len(set(tiles(i)[im.stem] for i in ids))==1 for im in imgs))
    for im in imgs:
        if im.stem in ('06','10','20'):diff(im,p/im.name)
    f,g=[rows(x/'flight.csv') for x in (a,s)]
    print('city=1 GPU delta ms',[(x['id'],round(1000*((float(y['gpu_end_s'])-float(y['gpu_start_s']))-(float(x['gpu_end_s'])-float(x['gpu_start_s']))),3)) for x,y in zip(f,g) if x['city']=='1'])
for i,p in completed.items():
    if i<9 or json.loads((p/'run.json').read_text())['mode']!='photos':continue
    for im in (p/'data').glob('*.png'):
        base,proof=(5,1) if int(im.stem)<=14 else (8,2)
        print(p.name,im.stem, 'A equal',sha(im)==sha(completed[base]/'data'/im.name),'P equal',sha(im)==sha(completed[proof]/'data'/im.name),'tile match',tiles(i)[im.stem]==tiles(base)[im.stem])
