"""Number-preserving index of original full-resolution Duo PNGs, never derivatives."""
from explain import *
from PIL import Image
import numpy as np
def frames(k,copy=False):
    base=P/f'R{k}'
    blind=P/'blind'/f'R{k}'
    labels=rows(base/'key.csv')
    aliases=rows(blind/'manifest.csv')
    index={a['label']:a for a in aliases}
    require(len(index)==len(aliases)==len(labels),'key count')
    spec=load(P/'snapshots'/f'b{k+224}'/'spec.json')
    ids=[f'{(k-4)*10+j:02}'for j in range(1,11)]
    groups=defaultdict(list)
    for i in labels:groups[i['scene']].append(i)
    require(list(groups)==ids,'order')
    screens=load(base/'screen.json')
    held=load(base/'hold.json')['held'] if (base/'hold.json').is_file() else {}
    seen=set()
    for scene,group in groups.items():
        seq=(int(scene)-1)%10
        period=seq//5
        nora=(seq%5)+1
        basename=f'r{k}-'+('day' if period==0 else 'dusk')+'-'
        arms=[a for a in ['A','F',*spec['arms']] if (P/'runs'/(basename+a)/'record.json').is_file()]
        require(arms==[i['arm']for i in group] and arms[:2]==['A','F'] and set(spec['arms'])-set(arms)<=set(held),'identity')
        fpath=P/'runs'/(basename+'F')/'data'/f'Nora-{nora:02}.png'
        ref=sha(fpath)
        for i in group:
            a,s=i['arm'],i['slot']
            p=Path(i['original'])
            alias=i['label']
            m=index[alias]
            actual=P/'runs'/(basename+a)/'data'/f'Nora-{nora:02}.png'
            require(p==actual and not p.is_symlink() and m['scene']==scene and i['period']==str(period) and i['round']==str(k) and i['nora']==str(nora) and alias==scene+'-'+s+'.png' and alias not in seen,'wrong alias')
            seen.add(alias)
            require(i['sha']==m['sha']==sha(p)==sha(blind/alias)==load(p.parent.parent/'record.json')['hashes']['data/'+actual.name],'bad source')
            with Image.open(p) as im:
                require(im.size==(2853,2007) and im.mode=='RGBA','pixel format')
                im.verify()
            count=peak=one=five=0
            px=py=None
            if i['sha']!=ref:
                x,y=[np.asarray(Image.open(o),dtype=np.int16)for o in (p,fpath)]
                diff=np.abs(x-y).max(axis=-1)
                count,peak,one,five=map(int,[(diff!=0).sum(),diff.max(),(diff>1).sum(),(diff>5).sum()])
                py,px=map(int,np.unravel_index(diff.argmax(),diff.shape))
            if a!='F':
                item,=[t for t in screens if t['period']==period and t['other']==a]
                require(count==item['pixels'][nora-1],'screen diff')
            else:require(count==0,'F')
            raw=rows(p.parent/'nora.csv')
            fr=rows(p.parent/'flight.csv')
            key,=[j for j,n in enumerate(raw) if n['shot']!='0' and int(n['id'])==nora]
            require(raw[key]['aircraft']=='Arc07' and int(fr[key]['period'])==period,'position')
            dest=OUT/'originals'/(scene+'-'+a+'.png')
            if copy:
                dest.parent.mkdir(parents=True,exist_ok=True)
                if not dest.exists():subprocess.run(['cp','-c',str(p),str(dest)],check=True)
                require(sha(dest)==i['sha'],'delivery image')
            yield dict(number=scene,build=k+224,stage=k,period=period,nora=nora,arm=a,scene=fr[key]['scene'].split(' ',1)[-1],time=float(fr[key]['t']),slot=s,file=dest.name,changed=count,peak=peak,over1=one,over5=five,x=px,y=py,sha256=i['sha'],original=str(p))
    require(seen==set(index),'orphan')
if __name__=='__main__':
    for arg in sys.argv[1:]:
        imgs=list(frames(int(arg),True)); print(arg,len(imgs),{a:sum(i['changed'] for i in imgs if i['arm']==a)for a in dict.fromkeys(i['arm']for i in imgs)},[(x['number'],x['scene'],x['time'])for x in imgs if x['arm']=='A'][:5])
