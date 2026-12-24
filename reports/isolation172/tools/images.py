"""Compare unedited MetalFX readbacks and matched motion. Opens PNGs read-only."""
from hashlib import sha256
import os
import numpy as np
from PIL import Image
from analyze import base, cams, read, write

def pixels(path):
    with Image.open(path) as im:
        assert im.size == (2853,2007) and im.mode=='RGBA'
        a=np.asarray(im,dtype=np.int16)
    return a[:,:,:3].copy()

def edges(a):
    # Two-direction edge proxy. No engine material or depth IDs in RGB captures.
    m=np.zeros(a.shape[:2],bool)
    for d in (0,1):
        v=np.max(np.abs(np.diff(a,axis=d)),axis=2)>20
        if d==0:
            m[:-1,:]|=v
            m[1:,:]|=v
        else:
            m[:,:-1]|=v
            m[:,1:]|=v
    return m

def metrics(error,m):
    absolute=np.abs(error)
    diff=absolute.max(axis=2)
    hist=np.bincount(diff.ravel(),minlength=256)
    pos=int(diff.argmax())
    return dict(pixels=int(diff.size),changed=int(diff.size-hist[0]),
                mae=float(absolute.mean()),max=int(diff.max()),
                p99=int(np.searchsorted(np.cumsum(hist),.99*diff.size)),
                gt2=int(hist[3:].sum()),gt8=int(hist[9:].sum()),gt32=int(hist[33:].sum()),
                edge_gt8=int(np.count_nonzero(m&(diff>8))),edge_count=int(m.sum()),
                max_x=pos%diff.shape[1],max_y=pos//diff.shape[1])

def compare():
    frames=[]
    temporal=[]
    manifest=[]
    def rel(p):return os.path.relpath(p,base)
    def log(f,shot,series,arm):
        assert f.name.startswith(shot)
        manifest.append(dict(id=shot,run=series,variant=arm,path=rel(f),sha256=sha256(f.read_bytes()).hexdigest()))
    for shot in cams:
        path=base/'images'/'pic'
        ref=path/f'{shot}-01-A-00.png'
        if not ref.exists():continue
        reference=pixels(ref)
        mask=edges(reference)
        def compare_one(f,arm,run):
            log(f,shot,run,arm)
            frames.append(dict(id=shot,variant=arm,reference=rel(ref),file=rel(f),run=run,
                               **metrics(pixels(f)-reference,mask)))
        old=base.parent/'duo170'/'images'/f'{shot}.png'
        compare_one(old,'172','172')
        for idx,arm in enumerate('AABCDEFGHKLMNOPA'):
            file=path/f'{shot}-{idx:02d}-{arm}-00.png'
            if idx==1:log(file,shot,'pic','A')
            else:compare_one(file,{0:'cold',15:'return'}.get(idx,arm),'pic')
        restored=base/'images'/'174'/f'{shot}.png'
        if restored.exists():compare_one(restored,'174','174')
        print(shot,'static images checked',flush=True)
    for shot in cams:
        for sequence in ('move','motionN','motionP'):
            d=base/'images'/sequence
            fs=sorted(d.glob(f'{shot}-00-A-*.png'))
            if not fs:continue
            rows=[r for r in read(base/'raw'/sequence/'flight.csv') if r['id']==shot]
            tunings={int(r['slot']):r['variant'] for r in rows}
            final=max(tunings)
            assert tunings[0]==tunings[final]=='A' and len(fs)*len(tunings)==len(rows)
            prev={}
            for k,f in enumerate(fs):
                subrows=[r for r in rows if int(r['pose'])==k]
                assert len({tuple(r[x] for x in ('t','x','y','z','yaw','pitch','period')) for r in subrows})==1
                # Only the last A is guaranteed to follow an identical, warm route.
                # Preserve the first versus last A as an independent cold-start check.
                f=d/f'{shot}-{final:02d}-A-{k:02d}.png'
                a=pixels(f)
                mask=edges(a)
                log(f,shot,sequence,'A')
                for slot,arm in sorted(tunings.items()):
                    if slot==final:continue
                    tag=arm if arm!='A' else 'initial'
                    target=d/f'{shot}-{slot:02d}-{arm}-{k:02d}.png'
                    log(target,shot,sequence,tag)
                    err=pixels(target)-a
                    key=dict(id=shot,variant=tag,run=sequence,frame=k,t=float(subrows[0]['t']),reference=rel(f),file=rel(target))
                    temporal.append(dict(**key,measure='paired',**metrics(err,mask)))
                    if k:
                        temporal.append(dict(**key,measure='delta_error',**metrics(err-prev[slot],mask)))
                    prev[slot]=err
            print(shot,sequence,'motion checked',flush=True)
    write('images.csv',frames)
    write('motion.csv',temporal)
    write('manifest.csv',sorted(manifest,key=lambda r:(r['id'],r['run'],r['path'])))
if __name__=='__main__':compare()
