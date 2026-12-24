"""Restore checks after a signed version bump. Preserve the original numerical IDs."""
import sys,hashlib,csv
from pathlib import Path
from PIL import Image,ImageChops
import numpy as np
def data(path):
    with (path/'flight.csv').open() as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==len({r['id'] for r in rows})
    return {r['id']:r for r in rows}
def verify_warmup(path):
    rows=data(path)
    i=next(iter(rows))
    original=data(path/'warmup')
    assert list(original)==[i]
    a,b=original[i],rows[i]
    for k in 'id scene t period x y z speed mach bank yaw pitch quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status streaming'.split():
        assert a[k]==b[k],(k,a[k],b[k])
    assert a['streaming']=='0' and a['status']=='4'
    images=[Image.open(p/(i+'.png')).convert('RGB') for p in (path/'warmup',path)]
    assert all(img.size==(int(a['out_w']),int(a['out_h'])) for img in images)
    d=np.asarray(ImageChops.difference(*images)).max(axis=2)
    print('cold vs replay',i,'present',a['present_s'],b['present_s'],'changed',int((d>0).sum()),'above 8',int((d>8).sum()),'peak',int(d.max()))
def measure(a,b):
    before,after=data(a),data(b)
    keys='t period x y z speed mach bank yaw pitch quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status'.split()
    assert list(before)==list(after)==[f'{i:02}' for i in range(1,57)]
    if (b/'warmup').is_dir():
        verify_warmup(b)
    out=[]
    for i in after:
        assert all(before[i][k]==after[i][k] for k in keys),i
        assert before[i]['streaming']==after[i]['streaming']=='0'
        files=[d/(i+'.png') for d in (a,b)]
        hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
        count=peak=over=0
        if hashes[0]!=hashes[1]:
            diff=ImageChops.difference(*[Image.open(p).convert('RGB') for p in files])
            box=diff.getbbox()
            if box:
                delta=np.asarray(diff.crop(box)).max(axis=2)
                count,over,peak=int((delta>0).sum()),int((delta>8).sum()),int(delta.max())
        out.append([i,after[i]['scene'],after[i]['t'],count,over,peak,*hashes])
    return out
if __name__=='__main__':
    a,b,dest=map(Path,sys.argv[1:])
    out=measure(a,b)
    with dest.open('w') as f:
        w=csv.writer(f)
        w.writerow('id scene t changed gt8 max previous final'.split())
        w.writerows(out)
    print('RGB matches',sum(r[3]==0 for r in out),len(out))
    for r in out:
        if r[3]:print(*r[:6])
