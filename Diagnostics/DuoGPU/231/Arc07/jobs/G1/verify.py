"""Read-only release checks for G1 analysis files. Re-evaluate stream order and signed diffs."""
import csv, io
from hashlib import sha256
from collections import defaultdict
from PIL import Image
import numpy as np
from prelim import rows,HERE,BLIND,PRE

def load(name):
    with (HERE/name).open() as fp:
        return list(csv.DictReader(fp))

def group(name):
    by_id=defaultdict(list)
    for r in load(name):by_id[r['id']].append(r)
    return by_id

def numseq(s):
    return tuple(map(int,s.split()))

def check():
    index=rows()
    review=load('review.csv')
    assert len(review)==len(index)==270
    points=group('points.csv')
    comps=group('components.csv')
    atlas=group('atlas.csv')
    loc=group('location.csv')
    checks=group('integrity.csv')
    assert all(list(x)==list(points) for x in [comps,atlas,loc])
    storeimages={}
    n_total=n_nonzero=n_pixels=n_components=n_wider=0
    for raw,r in zip(index,review):
        tag=raw['id']
        assert all(raw[k]==r[k] for k in raw)
        assert [v['side'] for v in checks[tag]]==['L','R']
        w,h=int(r['width']),int(r['height'])
        n_total+=w*h
        images=[]
        for side,entry in zip('LR',checks[tag]):
            inp=(BLIND/r[side]).read_bytes()
            assert entry['filename']==r[side] and int(entry['bytes'])==len(inp)
            assert sha256(inp).hexdigest()==entry['observed_sha256']==entry['expected_sha256']==r[side+'_sha']
            if r['group']=='K':
                with Image.open(io.BytesIO(inp)) as src:
                    assert src.size==(w,h)
                    decoded=np.asarray(src.convert('RGBA'))
            else:
                # Independent raw decoding from ordered bytes, no Pillow raw decoder.
                decoded=np.frombuffer(inp,dtype='u1').reshape(h,w,4)[:,:,[2,1,0,3]].copy(order='C')
            assert sha256(decoded.tobytes()).hexdigest()==r[side+'_RGBA_sha']
            images.append(decoded)
        l,t=images
        # Extract all differing bytes; collapse their coordinates to pixel indexes.
        bad_bytes=np.flatnonzero(t.ravel()!=l.ravel())
        flat=np.unique(bad_bytes//4)
        y,x=divmod(flat,w)
        assert len(flat)==int(r['diff_pixels'])==len(points[tag])
        assert r['verdict']==('不同' if len(flat) else '相同')
        assert r['alpha_changed']=='no' and np.array_equal(l[:,:,3],t[:,:,3])
        assert r['object_identity']=='不可判'
        for link in ['initial_view','crop_L','crop_R','focus','edge','adjacent']:
            path=r[link]
            if path:
                assert (HERE/path).is_file() and (HERE/path).name.startswith(tag+'-')
        assert bool(r['initial_view'])==(int(tag) in PRE)
        if not len(flat):
            assert r['max_abs']=='0' and not any(r[k] for k in ['x','y','L_RGBA','R_RGBA','dR','dG','dB','dA','focus'])
            continue
        n_nonzero+=1
        n_pixels+=len(flat)
        d=t[y,x].astype('i2')-l[y,x].astype('i2')
        peaks=np.max(np.abs(d),axis=1)
        peak=int(peaks.argmax())
        assert int(r['max_abs'])==peaks[peak]
        assert int(r['x'])==x[peak] and int(r['y'])==y[peak]
        assert int(r['peak_ties'])==sum(peaks==peaks[peak])
        assert tuple(int(r['d'+ch]) for ch in 'RGBA')==tuple(d[peak])
        assert numseq(r['L_RGBA'])==tuple(l[y[peak],x[peak]]) and numseq(r['R_RGBA'])==tuple(t[y[peak],x[peak]])
        grouped=defaultdict(list)
        for idx,p in enumerate(points[tag]):
            xx,yy=int(p['x']),int(p['y'])
            assert xx==x[idx] and yy==y[idx]
            assert numseq(p['L_RGBA'])==tuple(l[yy,xx]) and numseq(p['R_RGBA'])==tuple(t[yy,xx])
            assert tuple(int(p['d'+ch]) for ch in 'RGBA')==tuple(d[idx]) and int(p['max_abs'])==peaks[idx]
            assert int(p['primary'])==int(idx==peak)
            grouped[int(p['component'])].append((xx,yy))
        assert len(loc[tag])==1
        a,b,z,q=numseq(loc[tag][0]['crop_xyxy_exclusive'])
        for s,im in zip('LR',images):
            with Image.open(HERE/r['crop_'+s]) as crop:
                assert np.array_equal(im[b:q,a:z],np.asarray(crop))
            if r['group']!='K':
                with Image.open(HERE/'focus'/f'{tag}-{s}-original.png') as original:
                    assert np.array_equal(im,np.asarray(original))
        with Image.open(HERE/r['focus']) as card:
            cy=round(520*h/w)+57
            for cx,im in zip((14,574-282),images):
                assert np.array_equal(im[b:q,a:z,:3],np.asarray(card)[cy:cy+193,cx:cx+257])
        assert len(comps[tag])==int(r['n_cc'])==len(atlas[tag])==len(grouped)
        assert max(map(len,grouped.values()))==int(r['largest_cc_pixels'])
        n_components+=len(grouped)
        n_wider+=sum(len(v)>16 for v in grouped.values())
        seen=set()
        for idx,(component,entry) in enumerate(zip(comps[tag],atlas[tag]),1):
            assert idx==int(entry['component'])==int(component['component'])
            targets=set(grouped[idx])
            assert len(targets)==int(component['n'])
            # No prior component can touch this one. All nodes are reachable via 8-connectivity.
            rem=targets.copy()
            work=[rem.pop()]
            for i,j in work:
                for u in range(i-1,i+2):
                    for v in range(j-1,j+2):
                        assert (u,v) not in seen
                        if (u,v) in rem:
                            work.append((u,v))
                            rem.remove((u,v))
            assert not rem
            seen.update(targets)
            key=entry['image']
            if key not in storeimages:
                with Image.open(HERE/key) as sheet:storeimages[key]=np.array(sheet)
            sx=(int(entry['column'])-1)*184
            sy=23+(int(entry['row'])-1)*63+15
            ax,ay=int(entry['x0']),int(entry['y0'])
            for px,im in zip((2,59),images):
                cell=storeimages[key][sy:sy+45,sx+px:sx+px+55]
                assert np.array_equal(cell,im[ay:ay+45,ax:ax+55,:3])
            support=storeimages[key][sy:sy+45,sx+116:sx+171].any(axis=2)
            yy0,xx0=np.nonzero(support)
            assert set(zip(xx0+ax,yy0+ay))==targets
    print(f'Anonymous index {len(index)} pairs, {len(index)*2} source hashes and decoded hashes checked')
    print(f'{n_total} pixel coordinates, {n_nonzero} nonzero pairs, {n_pixels} signed points')
    print(f'{n_components} components, {n_wider} components over 16 pixels, {len(storeimages)} component sheets')
    print('Checked all nonzero crop files, original RGBA, review rows, primary locations, native card panels and component panels')
    assert (n_total,n_nonzero,n_pixels,n_components,n_wider)==(468640095,17,4212,710,54)
if __name__=='__main__':
    check()
