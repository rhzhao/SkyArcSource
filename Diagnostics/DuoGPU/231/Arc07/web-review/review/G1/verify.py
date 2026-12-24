"""Audit the side/number and exact 1x registration of the local layout."""
from pathlib import Path
import numpy as np, csv, hashlib
from PIL import Image
manifest=list(csv.DictReader(open('measurements.csv')))
findings=list(csv.DictReader(open('findings.csv')))
areas=list(csv.DictReader(open('roi.csv')))
assert [int(m['id']) for m in manifest]==[int(t['id']) for t in findings]==list(range(271,404))
assert len(areas)==34 and all(t['closer_unshifted']=='True' for t in areas)
norig=nzoom=ndetail=0
for z,t in zip(manifest,findings):
    n=int(z['id'])
    assert all(t[k]==z[k] for k in ['id','serial','changed','peak','max8','peak_xy'])
    evidence=t['evidence'].split(' | ')
    thumb=Path(evidence[0])
    row=n-int(thumb.stem.split('-')[0])
    assert 0<=row<5
    preview=np.asarray(Image.open(thumb))
    w,h=int(z['width']),int(z['height'])
    if z['peak_xy']:
        x,y=map(int,z['peak_xy'].split())
        x0,y0,x1,y1=map(int,z['max8_bbox'].split())
        p=[(x,y),((x0+x1)//2,(y0+y1)//2)]
    else:p=[(w//2,h//2),(w//3,h//3)]
    for sid,s in enumerate('LR'):
        assert t[s]==z[s+'_path']==f'stage/originals/{n}-{s}.png'
        path=Path('../../'+t[s])
        assert hashlib.sha256(path.read_bytes()).hexdigest()==z[s+'_png_sha256']
        orig=np.asarray(Image.open(path))
        norig+=1
        for i,(x,y) in enumerate(p):
            if orig[y,x,3]==255:
                px=[432,658][i]+sid*782;py=136+row*250
                assert np.array_equal(preview[py,px,:3],orig[y,x,:3]),(n,s,i,preview[py,px,:3],orig[y,x,:3])
                nzoom+=1
        for i,roi in enumerate([a for a in areas if int(a['id'])==n]):
            page=Path(evidence[1+(i//2)])
            assert page.name==f'{n}-detail-{i//2+1:02d}.png'
            x=int(roi['x']);y=int(roi['y'])
            x0=4+sid*774;y0=26+(i%2)*612
            screen=np.asarray(Image.open(page))
            assert np.array_equal(screen[y0:y0+580,x0:x0+768,:3],orig[y-290:y+290,x-384:x+384,:3]),(n,s,i)
            ndetail+=1
print('files',norig,'opaque zoom centres matched',nzoom,'1x windows RGB exact',ndetail)
