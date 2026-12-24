from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
from html.parser import HTMLParser
import csv,re,json,hashlib,os
D=Path(__file__).resolve().parents[1]; O=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
E=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
assert os.path.ismount('/Volumes/SkyArcStorage') and os.path.ismount('/Volumes/VOL 2026')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):
 with (O/'records'/name).open() as f:return list(csv.DictReader(f))
def load(name):return json.loads((O/'records'/name).read_text())
class Links(HTMLParser):
 def handle_starttag(self,t,at):
  if t=='a' and 'href' in dict(at) and not dict(at)['href'].startswith('#'):assert (O/dict(at)['href']).is_file(),dict(at)['href']
s=(O/'index.html').read_text()
Links().feed(s)
for link in re.findall(r'\]\(([^\)]+)\)',(O/'records/summary.md').read_text()):assert (O/'records'/link).is_file(),link
meta=json.loads(s.split('id="source" type="application/json">')[1].split('</script>')[0])
assert len(meta['photos'])==52 and len(meta['frames'])==4 and len(meta['spots'])==11
for row in meta['photos']:
 p=O/'photos'/row['name']
 assert p.is_file() and p.name.startswith(row['id']+'-') and row['sha256']==sha(p)
for row in meta['timing']:
 tag=row['tag']
 x=read(tag+'-flight.csv')
 assert len(x)==61
 if row['platform']=='Duo':assert x==meta['frames'][tag]
inst=load('device.json')
assert len(inst['runs'])==4 and len(list((D/'duo').glob('launch-*')))==4 and inst['installedOnly234']
assert inst['installs'][-1]['new']['bundleVersion']=='234' and inst['installs'][-1]['sameDevice']
assert len(load('approved.json')['msl'])==7
for run in inst['runs']:
 for name,digest in run['files'].items():
  dest=O/'photos'/name if name.endswith('png') else O/'records'/(run['label']+'-'+name)
  assert sha(dest)==digest,(dest,digest)
for n in [3,4]:
 lines=[s for s in (D/'duo'/f'console-{n}.log').read_text().splitlines() if s.startswith(('SkyArc A1 •','SkyArc A1 Metal hardware','SkyArc night N','SkyArc daylight D','SkyArc clear dusk','Tree review A1 first frame','Tree233 timed'))]
 assert len(lines)==7,lines
 (O/'records'/('A1-scene-'+str(n)+'.txt')).write_text('\n'.join(lines)+'\n')
for row in (O/'records/manifest-production.sha256').read_text().splitlines():
 digest,name=row.split('  ',1)
 if name in load('final2.json'):assert sha(E/name)==digest,name
payload=[O/'index.html',*sorted((O/'photos').glob('*.png')),*sorted(p for p in (O/'records').rglob('*') if p.is_file() and not p.name.startswith('.'))]
catalog=O/'SHA256SUMS'
catalog.write_text(''.join(sha(f)+'  '+str(f.relative_to(O))+'\n' for f in payload))
pkg=O/'Arc07-Comparison.zip'
with ZipFile(pkg,'w') as z:
 for f in [*payload,catalog]:
  z.write(f,'Arc07-Comparison/'+str(f.relative_to(O)),compress_type=ZIP_STORED if f.suffix=='.png' else ZIP_DEFLATED)
with ZipFile(pkg) as z:
 assert len(z.namelist())==len(payload)+1 and z.testzip() is None
 assert all(not p.startswith('.') and '.app/' not in p for p in z.namelist())
 assert sum(p.endswith('.png') for p in z.namelist())==52
 for f in payload:assert sha(f)==hashlib.sha256(z.read('Arc07-Comparison/'+str(f.relative_to(O)))).hexdigest()
print('All data, links, 13 final source paths, 4 device run exports, 52 images, ZIP verified.',len(payload),pkg.stat().st_size,sha(pkg))
