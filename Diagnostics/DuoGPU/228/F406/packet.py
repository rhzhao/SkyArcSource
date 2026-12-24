"""G team receives only numbered full-size originals in per-scene shuffled positions."""
from collect import *
import fixed,random
from PIL import Image
def send(k):
    require(k in (4,5,6),'scope')
    b=k+224
    sp=certified(b)
    full_order=['A','F']+list(sp['arms'])
    target=P/'blind'/f'R{k}'
    root=P/f'R{k}'
    target.mkdir()
    key=[]; blind=[]
    for p in range(2):
        order=[a for a in full_order if (P/'runs'/fixed.name(k,p,a)/'record.json').is_file()]
        require(order[:2]==['A','F'],'controls')
        if len(order)!=len(full_order):
            record=load(root/'hold.json')
            require(record['build']==b and all(a in record['held'] for a in set(full_order)-set(order)),'missing nonheld')
        for a in order:fixed.checked(k,p,a)
        for j in range(1,6):
            number=f'{10*(k-4)+p*5+j:02d}'
            shuffled=order.copy()
            random.SystemRandom().shuffle(shuffled)
            for arm in order:
                slot='XYZWUVPQ'[shuffled.index(arm)]
                name=number+'-'+slot+'.png'
                path=P/'runs'/fixed.name(k,p,arm)/'data'/f'Nora-{j:02}.png'
                require(path.is_file() and not path.is_symlink(),'path')
                dest=target/name
                with dest.open('xb')as f: f.write(path.read_bytes())
                sig=sha(dest)
                require(sha(path)==sig,'copy')
                with Image.open(dest) as f:
                    size=f.size
                    f.verify()
                key.append(dict(scene=number,round=k,period=p,nora=j,arm=arm,slot=slot,original=str(path),label=name,sha=sig))
                blind.append(dict(scene=number,slot=slot,label=name,sha=sig,width=size[0],height=size[1]))
    output(root/'key.csv',key)
    output(target/'manifest.csv',sorted(blind,key=lambda a:(a['scene'],a['slot'])))
    print('blind',k,len(key))
if __name__=='__main__': send(int(sys.argv[1]))
