from pathlib import Path
import re,shutil,hashlib,os,csv,json
D=Path(os.environ['D']);out=Path(os.environ['DEL'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(label,rs):
 with (out/'data'/f'{label}.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rs[0].keys());w.writeheader();w.writerows(rs)
reviews=out/'reviews';reviews.mkdir(exist_ok=True)
docs=[]
for src in sorted((D/'reviews').glob('*.md')):
    dest=reviews/src.name
    s=src.read_text().replace('('+str(out)+'/', '(../').replace('(file://'+str(out)+'/', '(../')
    s=s.replace('('+str(D/'reviews')+'/', '(')
    dest.write_text(s)
    docs.append(dict(review=src.stem,document=str(dest.relative_to(out)),source_sha256=sha(src),delivery_sha256=sha(dest)))
write('reviews',docs)
dirs=[D/'inputs/159-compare.patch',D/'ops/roi.json']
for src in dirs:shutil.copyfile(src,out/'data'/src.name)
old=Path(os.environ['O'])/'legacy/source'
new=D/'src/159'
inventory=[]
for folder in ['graphics/assets','graphics/shaders','graphics/src/world','fixtures','maps']:
    files=sorted(p.relative_to(old) for p in (old/folder).rglob('*') if p.is_file() and p.name!='.DS_Store')
    for file in files:
        orig=sha(old/file);assert orig==sha(new/file)
        inventory.append(dict(path=str(file),folder=folder,archived159=orig,test159=orig))
write('inputs-159',inventory)
shared=[]
for name in ['graphics/assets','fixtures','maps']:
    reference=sorted((old/name).rglob('*'))
    for p in reference:
        if not p.is_file() or p.name=='.DS_Store':continue
        rel=p.relative_to(old)
        a=Path(os.environ['E'])/'frozen'/rel
        b=Path(os.environ['Y'])/'ship5/frozen'/rel
        assert sha(p)==sha(a)==sha(b)
        shared.append(dict(asset=str(rel),bytes=p.stat().st_size,sha256_all_3=sha(p)))
write('assets',shared)
print(len(docs),'reviews',len(inventory),'159 inputs',len(shared),'shared assets')
paths=[]
for x in (D/'inputs/159-compare.patch').read_text().splitlines():
  if x.startswith('+++ b/'):paths.append(x[6:])
print('extra files',paths)
if (D/'logs/readback.json').exists():
  info=json.loads((D/'logs/readback.json').read_text())
  assert info['installed_build']==195
  (out/'data/readback.json').write_text(json.dumps(info,indent=2))
