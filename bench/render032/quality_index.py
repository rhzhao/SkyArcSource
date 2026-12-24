"""Rejoin numbered, blinded and original flight captures. Read-only source."""
import argparse, csv, hashlib, os, re
from pathlib import Path
from collections import Counter,defaultdict

def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def write(p,rows):
    with p.open('x',encoding='utf-8',newline='') as f:
        t=csv.DictWriter(f,fieldnames=list(rows[0]))
        t.writeheader()
        t.writerows(rows)
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.hexdigest()
def main(d,out):
    pics=d/'images'
    catalog,assign={},[]
    def add(path,name,h,source):
        path=Path(path)
        require(path.is_absolute() and path.resolve().is_relative_to(d) and path.name==name and path.suffix=='.png',path)
        if path not in catalog:
            with path.open('rb') as f:
                head=f.read(24)
            require(head[:8]==b'\x89PNG\r\n\x1a\n' and head[12:16]==b'IHDR',path)
            catalog[path]=dict(number=name,width=int.from_bytes(head[16:20],'big'),height=int.from_bytes(head[20:24],'big'),sha256=digest(path),original=str(path),tables=set(),blind=set())
        x=catalog[path]
        require(h==x['sha256'],(path,h))
        x['tables'].add(str(source.relative_to(d)))
        return x
    fixed=[]
    for b,ls in [(219,'fixedBase cut219 glass219 splitGlass wall219 splitWall f2test glassSurvey'),
                 (220,'first vsFixed VS01 fcheck gi01 gs01'),
                 (221,'fixedFive VS01 splitF splitG facade nativeFull1/envelope')]:
        for name in ls.split():
            src=pics/f'b{b}'/(name+'.csv')
            seen=set()
            rows=list(read(src))
            keys={(r['period'],r['q'],r['image'],r['run']):r for r in rows if r['arm']=='A'}
            require(len(keys)==sum(r['arm']=='A'for r in rows),src)
            for r in rows:
                key=r['period'],r['q'],r['image'],r['reference']
                require(key in keys and keys[key]['sha256']==r['base_sha'],(src,key))
                require(r['path'] not in seen,(src,r['path']))
                seen.add(r['path'])
                add(r['path'],r['image'],r['sha256'],src)
                fixed.append(dict(build=b,table=name,**r))
    moves=[]
    for name in ['vsMotionF','vsfEastMotion','vsfRoofMotion2','vsfLakeMotion','vsfPortMotion']:
        src=pics/'b221'/(name+'.csv')
        rows=list(read(src))
        for period in '01':
            indices=sorted(int(r['index'])for r in rows if r['period']==period)
            require(len(indices)==30 and indices==list(range(indices[0],indices[0]+30)),src)
        for r in rows:
            require(r['file']==f"frame-{int(r['index']):04}.png",src)
            for key,h in [('original','a'),('subject','b')]:
                add(r[key],r['file'],r[h],src)
            require((r['a']==r['b'])==(int(r['changed'])==0),r['file'])
            moves.append(dict(table=name,**r))
    for name,n in [('entryFloor1/frames',420),('nativeFull1/motion',300),('nativeFull1/stills',50)]:
        src=pics/'b221'/(name+'.csv')
        rows=list(read(src))
        require(len(rows)==n,src)
        for r in rows:
            add(r['path'],r.get('file') or r['image'],r.get('sha256') or r['digest'],src)
    for j,n in enumerate([324,330,480,600],1):
        num=f'{j:02}'
        base=pics/'blind'/num
        src=d/'reviews'/f'blind-{num}.csv'
        public=list(read(base/'index.csv'));private=list(read(src))
        require(len(public)==len(private)==n,src)
        seen=set()
        for a,b in zip(public,private):
            require(all(b[k]==a[k] for k in ['label','file','sha256']),(src,a))
            path=base/a['label']/a['file']
            require(path not in seen and path.resolve().is_relative_to(base) and digest(path)==b['sha256'],path)
            seen.add(path)
            x=add(b['original'],b['file'],b['sha256'],src)
            x['blind'].add(num+'/'+b['label'])
            assign.append(dict(batch=num,**b,copy=str(path)))
    unique=[]
    for p,r in sorted(catalog.items()):
        unique.append(dict(r,tables='|'.join(sorted(r['tables'])),blind='|'.join(sorted(r['blind']))))
    summary=[]
    group=defaultdict(list)
    for r in fixed:group[r['build'],r['table'],r['arm'],r['period'],r['q']].append(r)
    for (b,t,a,p,q),rs in sorted(group.items()):
        def total(k):return sum(int(r[k])for r in rs)
        z=max(rs,key=lambda r:int(r['excess']))
        pk=max(rs,key=lambda r:int(r['peak']))
        summary.append(dict(build=b,table=t,arm=a,period=p,q=q,images=len(rs),a_samples_min=min(int(r['a_samples']) for r in rs),different=sum(int(r['changed'])!=0 for r in rs),raw_changed=total('changed'),raw_peak=pk['peak'],raw_at=(pk['image']+' '+pk['at'])if int(pk['peak'])else'',beyond_images=sum(int(r['beyond'])!=0 for r in rs),beyond_pixels=total('beyond'),max_excess=z['excess'],at=(z['image']+' '+z['position'])if int(z['excess'])else''))
    out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('originals',unique),('blind',assign),('still_comparisons',fixed),('motion_pairs',moves),('still_groups',summary)]:
        write(out/(name+'.csv'),rows)
        print(name,len(rows))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();main(a.data.resolve(),a.output)
