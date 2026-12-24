"""Standalone offline regression cases for the reader. Run from R02 with -B."""
from pathlib import Path
import json
import numpy as np
from stop221 import check, decode, grid, masks, residual, support, unpack, RAW, RADII, W,H,w,h

def reject(label,fn):
    try:
        fn()
    except ValueError as exc:
        print('rejected',label,str(exc))
        return
    raise AssertionError(label)

def records():
    path = Path('frames/b220/images/epAE/01-GP-d1q1/data')
    orig = (path/RAW).read_bytes()
    meta = json.loads((path/(RAW+'.json')).read_bytes())
    def read(data,plane='A-E'):
        return unpack(data,1,meta['run'],meta['library_sha256'],meta['payload_crc32'],plane)
    read(orig)
    reject('wrong serial',lambda:read(orig.replace(b' 565 ',b' 504 ',1)))
    reject('payload cut',lambda:read(orig[:-1]))
    reject('CRC',lambda:read(orig[:-1]+bytes([orig[-1]^1])))
    reject('swap E/C',lambda:read(orig,'A-C'))

def words():
    t = dict(city=[[1,0,0]],terrain=[1,0,0],vehicle_triangles=1)
    e = np.array([[[0xe5000000,0x3f800000],[0xe0000000,0]]],dtype='<u4')
    c = np.array([[[0xc5000000,0x47800000],[0xc0000000,0]]],dtype='<u4')
    a = decode(e,c,t)
    e2 = e.copy()
    e2[0,0,1] ^= 1
    g = decode(e2,c,t)
    v = masks(a,g)
    check(v['same_id_distance_diff'][0,0] and not v['same_all_hit'][0,0],'1 bit distance')
    c2 = c.copy()
    c2[0,0,1] = 0x47800080
    check(masks(a,decode(e,c2,t))['same_id_material_diff'][0,0],'tag changed')
    c2[0,0,0] ^= 1
    reject('ID disagreement',lambda:decode(e,c2,t))
    e2[0,1,1] = 1
    reject('dirty no-ray',lambda:decode(e2,c,t))
    arbitrary = np.array([0,3,4,255],dtype='u1')
    d = residual(arbitrary,np.array([2,2,2,255],'u1'),np.array([3,3,3,255],'u1'))
    check(d.tolist()==[-2,0,1,0] and masks(a,a)['same_all_hit'][0,0],'signed excess survives equal-hit case')
    print('ok distance bit, material tag, equal-hit with nonzero signed excess')

def geometry():
    for src,dst in [(w,W),(h,H)]:
        q,l,r = grid(np.arange(dst),src,dst)
        check(q[0]==0 and q[-1]==src-1 and np.all((l<=q)&(q<=r)),'center')
        check(np.array_equal(l,src-1-r[::-1]),'half-open symmetry')
    x,y = (np.array([0,1,9,12,16,20,26]),np.array([0,13,5,9,11,8,16]))
    mask = np.arange(15*9).reshape(9,15)%3==0
    gx,gy = grid(x,15,27),grid(y,9,17)
    for rad,inside,touch in support(mask,gx,gy):
        for i,(u,v) in enumerate(zip(x,y)):
            xs = [n for n in range(15) if (n+1)*27>u*15 and n*27<(u+1)*15]
            ys = [n for n in range(9) if (n+1)*17>v*9 and n*17<(v+1)*9]
            vals = [mask[j,k] for j in range(9) for k in range(15)
                    if min(abs(j-m) for m in ys)<=rad and min(abs(k-m) for m in xs)<=rad]
            check((bool(inside[i]),bool(touch[i]))==(all(vals),any(vals)),'brute footprint')
    print('ok centers, half-open symmetry, clipped box brute cases',len(x)*len(RADII))

if __name__=='__main__':
    records()
    words()
    geometry()
