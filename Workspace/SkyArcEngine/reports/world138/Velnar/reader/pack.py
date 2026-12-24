"""Check the print and web editions and assemble the source bundle."""
from pathlib import Path
import json,zipfile,hashlib,io,re,base64
from PIL import Image
from pypdf import PdfReader
from make import root,parse,stops,scratch
from collections import Counter

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run():
    records=parse()
    plan=json.loads((root/'plan.json').read_text())['periods']
    assert all(t['title']==p['title'] for t,p in zip(records,plan))
    html=(root/'index.html').read_text()
    data=json.loads(html.split('const atlas=',1)[1].split(';\nconst $',1)[0])
    assert len(data['images'])==28
    assert len(records)==len(data['years'])==14
    assert sum(t['to']-t['from']+1 for t in data['years'])==1500
    pdf=PdfReader(root/'SkyArc-North.pdf')
    assert len(pdf.pages)==29
    assert len(pdf.pages[0]['/Annots'])==28
    entries=[]
    out=root/'SkyArc-North-01-28.zip'
    for i,src in enumerate(data['images']):
        n=i+1
        year=records[i//2]
        assert year['title']==data['years'][i//2]['title']
        png=root/f'plates/{n:02}.png'
        assert png.is_file()
        with Image.open(png) as im:
            wh=im.size
            im.verify()
        w=base64.b64decode(src.partition(',')[2],validate=True)
        assert w==(scratch/f'{n:02}-full.webp').read_bytes()
        with Image.open(io.BytesIO(w)) as im:
            assert abs(im.width/im.height-wh[0]/wh[1])<.003
            im.verify()
        assert len(pdf.pages[n]['/Annots'])==2
        entries.append(dict(plate=f'{n:02}',file=f'plates/{n:02}.png',year_start=year['from'],year_end=year['to'],theme=year['title'],view=['全境','市中心与河口'][i%2],pixels=wh,sha256=sha(png)))
    assert len(set(t['sha256'] for t in entries))==28
    manifest=root/'plates.json'
    manifest.write_text(json.dumps(entries,indent=2,ensure_ascii=False))
    print(Counter(tuple(i['pixels']) for i in entries))
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for row in entries:
            f=root/row['file']
            z.write(f,row['file'],compress_type=zipfile.ZIP_STORED)
        for f in sorted(root.iterdir()):
            if f.is_file() and f.suffix in ['.py','.md','.json','.html','.pdf','.csv','.txt']:
                z.write(f,f.name)
        for f in sorted((root/'reader').iterdir()):
            if f.suffix in ['.html','.py']:
                z.write(f,'reader/'+f.name)
        for src in ('base','water','modern','river.csv','terrain.json'):
            z.write(scratch.parent/src,'terrain/'+src)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        for row in entries:assert hashlib.sha256(z.read(row['file'])).hexdigest()==row['sha256']
    print('Verified 28 original plates, 28 reader images, 29 PDF pages, ZIP checksums.',out.stat().st_size)
if __name__=='__main__':run()
