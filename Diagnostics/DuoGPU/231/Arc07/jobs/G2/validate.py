"""Read-only recheck against originals with Pillow, verify CSVs and lossless crops. Numbered visual census."""
from initial import HOME,original,dims
from integrity import entries,digest
from PIL import Image,ImageDraw
from pathlib import Path
from collections import defaultdict
import csv
import os
def read(name):
    with (HOME/name).open(newline='') as f:
        return list(csv.DictReader(f))
def run():
    rows=entries()
    sha=read('sha.csv')
    refs=read('pixels.csv')
    evid={r['id']:r for r in read('evidence.csv')}
    pts=defaultdict(list)
    for p in read('points.csv'):
        pts[p['id']].append(p)
    clusters=defaultdict(list)
    for c in read('components.csv'):
        clusters[c['id']].append(c)
    assert len(sha)==2*len(rows)==2*len(refs)
    assert set(pts)==set(evid)==set(clusters)
    checks=[]
    out=HOME/'census'
    out.mkdir(exist_ok=True)
    for ix,(row,ref) in enumerate(zip(rows,refs)):
        tag=row['id']
        assert all(row[k]==ref[k] for k in ('id','seq','group','L','R','width','height'))
        if ix%15==0:
            page=Image.new('RGB',(1392,910),(18,18,21))
            draw=ImageDraw.Draw(page)
            group=row['group']
            sheet=f"{tag}_{rows[ix+14]['id']}-LR.png"
        assert group==row['group']
        pair=[original(row,s) for s in 'LR']
        w,h=dims(row)
        y0,gridx=divmod(ix%15,3)
        for k,(side,im) in enumerate(zip('LR',pair)):
            sn=sha[ix*2+k]
            assert sn['status']=='OK' and sn['name']==row[side] and sn['actual_sha256']==row[side+'_sha']
            assert im.mode=='RGBA' and im.size==(w,h) and digest(im.tobytes())==ref[side+'_RGBA_sha256']
            x=gridx*464+k*227
            y=y0*182
            draw.text((x+1,y+1),f"{tag} {side}     {group} {row['seq']}",fill='white')
            page.paste(im.convert('RGB').resize((224,158),Image.Resampling.LANCZOS),(x,y+18))
        same=pair[0].tobytes()==pair[1].tobytes()
        assert same==(ref['pixel_verdict']=='相同')==(tag not in pts)
        assert (len(pts.get(tag,[]))==int(ref['diff_pixels']))
        if not same:
            rec=evid[tag]
            q=int(rec['x']),int(rec['y'])
            assert q==(int(ref['x']),int(ref['y']))
            box=tuple(int(rec[k]) for k in 'crop_x0 crop_y0 crop_x1_excl crop_y1_excl'.split())
            assert box[0]<=q[0]<box[2] and box[1]<=q[1]<box[3]
            for s,im in zip('LR',pair):
                with Image.open(HOME/'evidence'/(tag+'-'+s+'-crop.png')) as crop:
                    assert crop.mode=='RGBA' and crop.tobytes()==im.crop(box).tobytes()
                if group!='K':
                    with Image.open(HOME/'evidence'/(tag+'-'+s+'-decoded.png')) as full:
                        assert full.tobytes()==im.tobytes()
            assert (HOME/rec['locator']).exists() and Path(rec['locator']).name.startswith(tag+'-')
            with Image.open(HOME/rec['mask']) as mk:
                assert mk.size==dims(row) and mk.convert('L').histogram()[255]==len(pts[tag])
                uniques=set()
                for pt in pts[tag]:
                    loc=(int(pt['x']),int(pt['y']))
                    assert loc not in uniques and mk.getpixel(loc)==(255,255,255)
                    uniques.add(loc)
                    lv,rv=(im.getpixel(loc) for im in pair)
                    assert lv==tuple(int(pt['L_'+ch]) for ch in 'RGBA')
                    assert rv==tuple(int(pt['R_'+ch]) for ch in 'RGBA')
                    assert tuple(b-a for a,b in zip(lv,rv))==tuple(int(pt['d'+ch]) for ch in 'RGBA')
                    assert int(pt['absmax'])==max(abs(b-a) for a,b in zip(lv,rv))
                    assert int(pt['peak'])==int(q==loc)
            assert len(clusters[tag])==int(rec['cc8_count'])
            assert sum(int(c['n']) for c in clusters[tag])==len(pts[tag])
            assert max(int(c['n']) for c in clusters[tag])==int(rec['cc8_largest'])
        checks.append([tag,row['group'],row['seq'],'OK','相同' if same else '不同','OK' if not same else 'NA',
                       'census/'+sheet,y0+1,gridx+1])
        if ix%15==14:
            page.save(out/sheet,compress_level=1)
    with (HOME/'validate.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow('id group seq hashes whole_RGBA_second_check local_evidence_check full_pair_preview row column'.split())
        writer.writerows(checks)
    print('Pillow full RGBA validated',len(checks),'items',len(sha),'nonzero',len(pts),'points',sum(map(len,pts.values())),'CC8',sum(map(len,clusters.values())))
if __name__=='__main__': run()
