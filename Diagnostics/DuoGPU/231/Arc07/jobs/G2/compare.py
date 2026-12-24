"""G2. Independent RGBA comparison. No threshold, no colorspace transform or registration."""
from initial import HOME, BLIND, dims
from integrity import entries, checked, digest
from PIL import Image
import numpy as np
import csv, io
from collections import Counter

def decode(record,side):
    raw=checked(record,side)
    w,h=dims(record)
    if record['group']=='K':
        assert raw[24]==8, 'invalid PNG sample depth'
        with Image.open(io.BytesIO(raw)) as image:
            assert image.format=='PNG' and image.size==(w,h) and image.n_frames==1
            rgba=image.convert('RGBA').tobytes()
    else:
        # BGRA contiguous, no row reversal.
        rgba=np.frombuffer(raw,np.uint8).reshape(h,w,4)[:,:,[2,1,0,3]].tobytes()
    assert len(rgba)==w*h*4
    return np.frombuffer(rgba,dtype=np.uint8).reshape(h,w,4)

def compare(row):
    w,h=dims(row)
    l=decode(row,'L')
    r=decode(row,'R')
    mask=l.view('=u4')[:,:,0]!=r.view('=u4')[:,:,0]
    flat=np.flatnonzero(mask)
    count=int(flat.size)
    result=dict(id=row['id'],group=row['group'],seq=row['seq'],L=row['L'],R=row['R'],width=w,height=h,
                L_RGBA_sha256=digest(l),R_RGBA_sha256=digest(r),pixel_verdict='不同' if count else '相同',
                diff_pixels=count,max_abs=0,alpha_changed='否',alpha_pixels=0,x='',y='',
                L_RGBA='',R_RGBA='',dR='',dG='',dB='',dA='',
                max_R=0,max_G=0,max_B=0,max_A=0,first_x='',first_y='',first_dRGBA='',
                bbox_x0='',bbox_y0='',bbox_x1_incl='',bbox_y1_incl='',
                semantic_identity='不可判',time_surface='不适用' if row['group']=='K' else '不可判')
    if count:
        lv=l.reshape(-1,4)[flat]
        rv=r.reshape(-1,4)[flat]
        delta=np.subtract(rv,lv,dtype=np.int16)
        mag=np.abs(delta)
        peak=int(mag.argmax())//4
        y,x=divmod(int(flat[peak]),w)
        ys,xs=np.divmod(flat,w)
        a=np.count_nonzero(delta[:,3])
        result.update(max_abs=int(mag[peak].max()),alpha_changed='是' if a else '否',
                      alpha_pixels=int(a),x=x,y=y,
                      L_RGBA=' '.join(map(str,lv[peak])),R_RGBA=' '.join(map(str,rv[peak])),
                      first_x=int(xs[0]),first_y=int(ys[0]),first_dRGBA=' '.join(map(str,delta[0])),
                      bbox_x0=int(xs.min()),bbox_y0=int(ys[0]),bbox_x1_incl=int(xs.max()),bbox_y1_incl=int(ys[-1]))
        for c,val,m in zip('RGBA',delta[peak],mag.max(axis=0)):
            result['d'+c]=int(val)
            result['max_'+c]=int(m)
    assert (count==0)==(result['L_RGBA_sha256']==result['R_RGBA_sha256'])
    return result

def run():
    rows=entries()
    data=[compare(row) for row in rows]
    with (HOME/'pixels.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
    for group in ('K','M1','M2','M3','M4'):
        sel=[r for r in data if r['group']==group]
        unique=[r for r in sel if r['diff_pixels']]
        print(group,len(sel),'different',len(unique),'changed pixels',sum(r['diff_pixels'] for r in sel),
              'max',max(r['max_abs'] for r in sel),'alpha',sum(r['alpha_pixels'] for r in sel))
        for r in unique:
            print(' '.join(str(r[k]) for k in ('id','diff_pixels','max_abs','x','y','dR','dG','dB','dA','bbox_x0','bbox_y0','bbox_x1_incl','bbox_y1_incl')))
if __name__=='__main__': run()
