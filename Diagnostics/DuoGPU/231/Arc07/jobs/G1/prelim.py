"""G1 read-only anonymous preview. No pairwise metrics in this step."""
from pathlib import Path
from hashlib import sha256
import csv, io
from PIL import Image, ImageDraw
HERE=Path(__file__).resolve().parent
BLIND=HERE.parent.parent/'maclab'/'blind'
INDEXSHA='f1762b404f46173b26935e86a15b3db08a38ad4878d15dbce799c9f1ae97067d'
def rows():
    buf=(BLIND/'index.csv').read_bytes()
    assert sha256(buf).hexdigest()==INDEXSHA
    lines=list(csv.DictReader(io.StringIO(buf.decode('ascii'))))
    assert len(lines)==270
    for n,row in enumerate(lines, 1):
        ident='%03d'%n
        grp='K' if n<=30 else 'M%d'%((n-31)//60+1)
        assert (row['id'],row['group'],int(row['seq']))==(ident,grp,0 if grp=='K' else (n-31)%60+1)
        dims=(int(row['width']),int(row['height']))
        assert dims==(1536,1081) or (grp=='K' and dims==(2853,2007))
        for side in 'LR':
            assert row[side]==ident+'-'+side+('.png' if grp=='K' else '.bgra')
    return lines
def decode(row, data):
    dims=(int(row['width']),int(row['height']))
    if row['group']=='K':
        with Image.open(io.BytesIO(data)) as image:
            assert image.format=='PNG' and image.size==dims and image.n_frames==1
            return image.convert('RGBA')
    assert len(data)==dims[0]*dims[1]*4 and dims==(1536,1081)
    return Image.frombytes('RGBA',dims,data,'raw','BGRA',dims[0]*4,1)
PRE=[1,3,5,8,12,14,18,23,27,30]+[start+off for start in (31,91,151,211) for off in (0,29,30,59)]
def view(row,width=512,phase='first'):
    l,r=[decode(row,(BLIND/row[s]).read_bytes()) for s in 'LR']
    h=round(l.height*width/l.width)
    im=Image.new('RGB',(2*width+6,h+22),(29,30,31)); d=ImageDraw.Draw(im)
    for x,side,src in ((0,'L',l),(width+6,'R',r)):
        d.text((x+5,4),f"{row['id']} {side}    {row['group']} / {row['seq']}   {src.width} x {src.height}",fill='white')
        im.paste(src.convert('RGB').resize((width,h),Image.Resampling.LANCZOS),(x,22))
    out=HERE/phase; out.mkdir(exist_ok=True)
    im.save(out/(row['id']+'-LR-'+phase+'.png'))
if __name__=='__main__':
    idx=rows()
    for num in PRE:
        view(idx[num-1])
    print(PRE)
