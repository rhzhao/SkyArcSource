"""Cross-check interactive reader, clickable print folio and the delivered ZIP."""
from pathlib import Path
import base64,hashlib,json,zipfile,io
from pypdf import PdfReader
from PIL import Image
from build import ROOT, LABELS, NAMES, DIRS, VIEWS
manifest=json.loads((ROOT/'manifest.json').read_text())
js=(ROOT/'index.html').read_text().split('const atlas=',1)[1].split(';\nconst $',1)[0]
atlas=json.loads(js)
assert len(atlas['maps'])==len(manifest)==56 and atlas['labels']==LABELS
book=PdfReader(ROOT/'Velnar-01-56.pdf')
assert len(book.pages)==57
pages={page.indirect_reference.idnum:i for i,page in enumerate(book.pages)}
def dest(i):
    annots=book.pages[i]['/Annots']
    return [pages[x.get_object()['/Dest'][0].idnum] for x in annots]
assert sorted(dest(0))==list(range(1,57))
with zipfile.ZipFile(ROOT/'Velnar-01-56.zip') as bundle:
    assert bundle.namelist()[:56]==[row['file'] for row in manifest]
    assert len(bundle.namelist())==len(set(bundle.namelist()))
    for n,(entry,r) in enumerate(zip(manifest,atlas['maps'])):
        assert entry['id']==r['id']==f'{n+1:02}'
        assert r['title']==entry['title'] and r['body']
        assert entry['file']==f"{DIRS[n//28]}/plates/{n+1:02}.png"
        assert (entry['author'],entry['era'],entry['scale'])==(NAMES[n//28],LABELS[n%28//2],VIEWS[n%2])
        assert dest(n+1)==[0,(n^1)+1,(n+28)%56+1]
        assert hashlib.sha256(bundle.read(entry['file'])).hexdigest()==entry['sha']
        with Image.open(io.BytesIO(base64.b64decode(r['src'].split(',')[1],validate=True))) as img:
            assert abs(img.width/img.height-entry['size'][0]/entry['size'][1])<0.003
            img.verify()
    assert bundle.testzip() is None
print('56 entries verified across JSON, offline reader, PDF links and archive')
