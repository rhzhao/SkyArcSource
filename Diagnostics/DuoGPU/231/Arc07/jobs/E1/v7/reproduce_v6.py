"""Reproduce v6 counterexamples in an independent isolated directory. Never edits v6."""
from pathlib import Path
import hashlib, json, runpy, shutil, subprocess, zlib
HERE=Path(__file__).resolve().parent
OLD=HERE.parent
OUT=HERE/'repro'
SRC=OLD/'samples/v6'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_text())
def store(p,x):
    p.write_text(json.dumps(x,indent=2,sort_keys=True))
def change(p,func):
    d=read(p)
    func(d)
    store(p,d)
def appseal(folder):
    root=folder/'data'
    def editor(m):
        for name in m['files_crc32']:
            buf=(root/name).read_bytes()
            m['files_crc32'][name]=f'{zlib.crc32(buf):08x}'
            if 'files_sha256' in m:m['files_sha256'][name]=hashlib.sha256(buf).hexdigest()
    change(root/'nora219.json',editor)
def clone(src,path):
    path.mkdir()
    for p in src.iterdir():
        if p.name=='record.json':continue
        subprocess.run(['cp','-cR',p,path/p.name],check=True)
    return path
def relabel(folder,label):
    orig=read(folder/'spec.json')['label']
    for sub in ['spec.json','data/nora219.json','data/capture232.jsonl','launch.log']:
        file=folder/sub
        file.write_text(file.read_text().replace(orig,label))
def inject(root,reason):
    file=root/'data/capture232.jsonl'
    if reason in ('sky','district','leaf','mirror','base','vehicle','fine','swap'):
        raw=[json.loads(line) for line in file.read_text().splitlines()]
        for row in raw:
            b=row['binding']
            for view in ('main','mirror'):
                u=b[view]['globals']
                if reason=='sky':
                    u[88:91]=[0]*3
                    u[48:64]=[0]*16
                if reason=='district':u[64:80]=[0]*16
                if reason=='leaf':u[188:192]=[0]*4
            if reason=='mirror':b['draws_mirror'].clear()
            if reason=='base':b['draws_main']=[t for t in b['draws_main'] if t[0]!=0]
            if reason=='vehicle':b['vehicles'].clear()
            if reason=='fine':b['fine'].clear()
        if reason=='swap':
            a,b=[next(r for r in raw if r['index']==i) for i in (229,230)]
            x,y=[root/'data'/r['files'][0] for r in (a,b)]
            buf=x.read_bytes()
            x.write_bytes(y.read_bytes());y.write_bytes(buf)
            a['rgba_crc32'],b['rgba_crc32']=b['rgba_crc32'],a['rgba_crc32']
        file.write_text(''.join(json.dumps(row,separators=(',',':'))+'\n' for row in raw))
    elif reason in ('drawables','heat'):
        p=root/'data/flight.csv'
        lines=p.read_text().splitlines()
        for i in (300,540):
            fields=lines[i].split(',')
            fields[lines[0].split(',').index('skips' if reason=='drawables' else 'thermal')]='3'
            lines[i]=','.join(fields)
        p.write_text('\n'.join(lines)+'\n')
    elif reason=='stale':
        for name,when in (('before','2026-12-21T10:30:00-08:00'),('after','2026-12-21T09:00:00-08:00')):
            change(root/(name+'.json'),lambda d: d.update(at=when))
        change(root/'ended.json',lambda d:d.update(at='2020-01-01T00:00:00+00:00',epoch=1577836800.0))
    elif reason=='control':return
    else:raise ValueError(reason)
    appseal(root)

def main():
    assert sha(OLD/'handoff.sha256')=='c8018d8163632193f1216cd3f446a85698c7b543e962334c657778a42e1571bb'
    OUT.mkdir()
    opts=dict(bundle=read(SRC/'SYNTHETIC-ONLY-BUNDLE.json'),validator=SRC/'duo-nora.py',
              validator_sha256='7891e4c9526799a6cc4c72aa083bd5193e5a044ed4fe3f544888332e03080cd5')
    C=runpy.run_path(str(OLD/'collect232.py'))
    D=runpy.run_path(str(OLD/'compare232.py'))
    results={}
    for reason in ('control','sky','district','leaf','mirror','base','vehicle','fine','drawables','heat','swap','stale'):
        d=clone(SRC/'TEST-DAY',OUT/reason)
        inject(d,reason)
        result={'identical_to_original':C['hashes'](d)==C['hashes'](SRC/'TEST-DAY')}
        try:
            r=C['check'](d,**opts)
            result.update(accepted=True,exclude=r['exclude'],skip_key='skips' in r)
        except Exception as e:
            result.update(accepted=False,reason=str(e))
        results[reason]=result
        print(reason,result,flush=True)
    for name,epochs in [('clone-F',[1,2,3]),('backwards',[3,2,1])]:
        roots=[]
        for j,base in enumerate(('TEST-DAY','TEST-DAY-FN','TEST-DAY')):
            root=clone(SRC/base,OUT/f'{name}-{j}')
            if j==2:relabel(root,'ArcF232-F-COPY-OF-ORIGINAL')
            change(root/'ended.json',lambda d:d.update(epoch=epochs[j]))
            appseal(root)
            r=C['check'](root,**opts)
            store(root/'record.json',dict(**r,hashes=C['hashes'](root)))
            roots.append(root)
        pair={k:sha(roots[0]/'data'/k)==sha(roots[2]/'data'/k) for k in ('flight.csv','nora.csv')}
        compared=D['compare'](roots,**opts)
        results[name]=dict(same_bytes_F=pair,epochs=epochs,verdict=compared['comparison'],
                           repeat=compared['repeat_F_checked'],grant_timing=compared['grant_timing'])
        print(name,results[name],flush=True)
    store(OUT/'observations.json',results)
if __name__=='__main__':main()
