"""Exact RGBA8 L → R over whole frames. No colour/gamma transform or registration."""
from pathlib import Path
from hashlib import sha256
import csv, io
import numpy as np
from PIL import ImageChops
from prelim import rows, BLIND, HERE, decode

def read_pair(row):
    result=[]
    for side in "LR":
        data=(BLIND/row[side]).read_bytes()
        if sha256(data).hexdigest()!=row[side+'_sha']:
            raise ValueError('REJECT '+row[side])
        image=decode(row,data)
        if row['group']!='K':
            raw=np.frombuffer(data,dtype='u1').reshape(image.height,image.width,4)
            rgba=np.asarray(image)
            for k,src in enumerate((2,1,0,3)):
                assert np.array_equal(rgba[:,:,k],raw[:,:,src])
        result.append(image)
    return result

def compare(row):
    l,r=read_pair(row)
    L=np.asarray(l)
    R=np.asarray(r)
    # One 32-bit word per RGBA pixel, no cross-pixel conversion.
    masks=L.view('u4')[:,:,0]!=R.view('u4')[:,:,0]
    ys,xs=np.where(masks)
    left=L[ys,xs].astype('i2')
    right=R[ys,xs].astype('i2')
    d=right-left
    vals=np.abs(d).max(axis=1)
    n=len(ys)
    # Independently check all RGBA channel histograms for consistency, including alpha.
    check=np.array(ImageChops.difference(l,r).histogram()).reshape(4,256)
    maxima=np.abs(d).max(axis=0,initial=0)
    for k in range(4):
        counts=np.bincount(np.abs(d[:,k]),minlength=256)
        counts[0]+=l.width*l.height-n
        assert np.array_equal(counts,check[k])
    out={key:row[key] for key in ['id','group','seq','L','R','width','height','L_sha','R_sha']}
    out.update(L_RGBA_sha=sha256(l.tobytes()).hexdigest(),R_RGBA_sha=sha256(r.tobytes()).hexdigest(),
               verdict='不同' if n else '相同',diff_pixels=n,max_abs=vals.max(initial=0),
               alpha_changed='yes' if maxima[3] else 'no',alpha_pixels=np.count_nonzero(d[:,3]))
    for k,ch in enumerate('RGBA'):
        out['max_abs_'+ch]=maxima[k]
        out['n_'+ch]=np.count_nonzero(d[:,k])
    out['n_1']=np.count_nonzero(vals==1)
    out['n_2']=np.count_nonzero(vals==2)
    out['n_gt2']=np.count_nonzero(vals>2)
    out['peak_ties']=np.count_nonzero(vals==out['max_abs'])
    for key in ['x','y','L_RGBA','R_RGBA','dR','dG','dB','dA','bbox_xyxy']:
        out[key]=''
    if n:
        # Highest absolute channel delta. Tie break in top-left row-major order.
        i=int(vals.argmax())
        out.update(x=xs[i],y=ys[i],L_RGBA=vec(left[i]),R_RGBA=vec(right[i]),
                   dR=signed(d[i,0]),dG=signed(d[i,1]),dB=signed(d[i,2]),dA=signed(d[i,3]),
                   bbox_xyxy=vec([xs.min(),ys.min(),xs.max(),ys.max()]))
        print(out['id'],n,'max',out['max_abs'],'at',out['x'],out['y'],'RGBA',vec(d[i]),'bbox',out['bbox_xyxy'])
    assert (out['L_RGBA_sha']==out['R_RGBA_sha'])==(n==0)
    return out

def vec(v):
    return ' '.join(str(int(a)) for a in v)
def signed(n):
    return f'{n:+d}' if n else '0'

def main():
    data=rows()
    with (HERE/'integrity.csv').open() as fp:
        checks=list(csv.DictReader(fp))
    assert len(checks)==540 and [(r['id'],s,r[s],r[s+'_sha']) for r in data for s in 'LR']==[
        (c['id'],c['side'],c['filename'],c['observed_sha256']) for c in checks if c['check']=='OK']
    out=[compare(row) for row in data]
    with (HERE/'rgba.csv').open('w',encoding='utf8',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    for g in ['K','M1','M2','M3','M4','all']:
        part=[r for r in out if g=='all' or r['group']==g]
        diff=[r for r in part if r['diff_pixels']]
        print(g,'pairs',len(part),'nonzero',len(diff),'n_diff',sum(r['diff_pixels'] for r in diff),
              'n_total',sum(int(r['width'])*int(r['height']) for r in part),
              'alpha_changed',sum(r['alpha_pixels'] for r in diff))
if __name__=='__main__':
    main()
