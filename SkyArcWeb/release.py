from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
from hashlib import sha256
from tempfile import mkdtemp
from shutil import copyfile,copytree
import re,subprocess,json
output=Path('..')
root='SkyArcWeb/'
dist=Path('dist/index.html').read_bytes()
assert len(dist)>8000000 and b'/* JS */' not in dist
assert b'./node_modules/' not in dist
assert 'Browser input and visual checks passed' in Path('docs/v0.2/browser-tests.txt').read_text()
assert '# pass 17' in Path('docs/v0.2/physics-tests.txt').read_text()
assert json.loads(Path('docs/v0.2/reflections.json').read_text())['error']==0
assert len(list(Path('docs/v0.2/screens').glob('*.png')))==22
main=[Path(x) for x in ['dist/index.html','dist/THREE-LICENSE.txt','tools/serve.mjs','iPhone局域网试玩.command','试玩说明.txt']]
extra=[Path(x) for x in ['README.md','package.json','package-lock.json','.gitignore','docs/Checks.md']]
for path in ['src','tests','assets','tools','docs/v0.2']:
 extra.extend(p for p in sorted(Path(path).rglob('*')) if p.is_file() and not p.name.startswith('.') and p not in main)
expected=sha256(dist).hexdigest()
with ZipFile('../SkyArcWeb-0.1.zip','r') as previous:
 old=previous.read(root+'tools/export.mjs')
 assert len(old)==Path('tools/export.mjs').stat().st_size
for f,files in [('SkyArcWeb-0.2-Play.zip',main),('SkyArcWeb-0.2.zip',main+extra)]:
 temp=Path('.build')/f
 with ZipFile(temp,'w',ZIP_DEFLATED,compresslevel=5) as z:
  for p in files:
   archive=root+p.as_posix()
   if str(p)=='tools/export.mjs':z.writestr(archive,old)
   else:z.write(p,archive,compress_type=ZIP_STORED if p.suffix=='.png' else ZIP_DEFLATED)
 with ZipFile(temp) as z:
  assert z.testzip() is None
  assert len(z.namelist())==len(set(z.namelist()))
  assert sha256(z.read(root+'dist/index.html')).hexdigest()==expected
  assert (z.getinfo(root+'iPhone局域网试玩.command').external_attr>>16)&0o111
  if len(files)>5:
   test=Path(mkdtemp(prefix='SkyArcWeb-Release.',dir='/private/tmp'))
   Path('.build/releasePath').write_text(str(test/'SkyArcWeb'))
   z.extractall(test)
   here=test/'SkyArcWeb'
   for md in [here/'README.md',here/'docs/Checks.md']:
    for path in re.findall(r'\]\(([^)]*)\)',md.read_text()):
     if '://' not in path:assert (md.parent/path).is_file(),path
 copyfile(temp,output/f)
 assert sha256(temp.read_bytes()).digest()==sha256((output/f).read_bytes()).digest()
 print(f,len(files),round(temp.stat().st_size/1048576,2),'MiB')
print('index.html',expected)
