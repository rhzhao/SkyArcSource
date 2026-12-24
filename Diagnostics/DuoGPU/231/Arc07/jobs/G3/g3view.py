"""G3 blind inspection support. Offline CPU only, always left then right."""
from pathlib import Path
import csv, hashlib, io, os, sys
from PIL import Image, ImageDraw
HERE=Path(__file__).resolve().parent
os.environ['TMPDIR']=str(HERE/'tmp')
BLIND=HERE.parents[1]/'maclab'/'blind'
INDEX='f1762b404f46173b26935e86a15b3db08a38ad4878d15dbce799c9f1ae97067d'
SIDES=('L','R')
LOOK=((1,8,12,23,30),(31,32,33),(119,120,121),(186,187,188),(268,269,270))
def digest(data):
    return hashlib.sha256(data).hexdigest()
def index():
    raw=(BLIND/'index.csv').read_bytes()
    if digest(raw)!=INDEX:
        raise ValueError('unrecognized blind index')
    idx=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    if len(idx)!=270:
        raise ValueError('wrong pair count')
    for n,r in enumerate(idx,1):
        motion=n>30
        if r['id']!=f'{n:03}' or r['group']!=('M'+str((n-31)//60+1) if motion else 'K') or int(r['seq'])!=((n-31)%60+1 if motion else 0):
            raise ValueError('order mismatch')
        if size(r) not in ([(1536,1081)] if motion else [(1536,1081),(2853,2007)]):
            raise ValueError('wrong size')
        for side in SIDES:
            if r[side]!=f"{n:03}-{side}." + ('bgra' if motion else 'png'):
                raise ValueError('name mismatch')
    return idx
def size(row):
    return int(row['width']), int(row['height'])
def read(row,side):
    f=BLIND/row[side]
    if f.is_symlink() or not f.is_file():
        raise ValueError('missing original or symlink')
    return f.read_bytes()
def decode(row,raw):
    wh=size(row)
    if row['group']=='K':
        with Image.open(io.BytesIO(raw)) as im:
            if im.format!='PNG' or im.size!=wh or im.n_frames!=1:
                raise ValueError('wrong PNG format')
            ans=im.convert('RGBA')
    else:
        if len(raw)!=wh[0]*wh[1]*4: raise ValueError('wrong BGRA span')
        ans=Image.frombytes('RGBA',wh,raw,'raw','BGRA',wh[0]*4,1)
    return ans
def contact(idx,nums,width=512,sub='initial'):
    out=HERE/sub
    out.mkdir(exist_ok=True)
    ht=round(width*1081/1536)
    page=Image.new('RGB',(width*2+4,(ht+20)*len(nums)),(26,26,26))
    d=ImageDraw.Draw(page)
    for i,n in enumerate(nums):
        row=idx[n-1]
        for j,side in enumerate(SIDES):
            src=decode(row,read(row,side))
            prev=src.convert('RGB').resize((width,ht), Image.Resampling.LANCZOS)
            x=j*(width+4); y=i*(ht+20)
            d.text((x+4,y+2),f"{row['id']} {side}  /  {row['group']}  {row['seq']}  /  {row['width']} x {row['height']}",fill='white')
            page.paste(prev,(x,y+20))
    name=out/('_'.join(f'{n:03}' for n in nums)+'-LR.png')
    page.save(name,compress_level=1)
    print(name.relative_to(HERE))
if __name__=='__main__':
    rows=index()
    if len(sys.argv)==1:
        for ids in LOOK: contact(rows,ids,512 if len(ids)==5 else 672)
    else:
        contact(rows,tuple(map(int,sys.argv[1:])),512,'adjacent')
