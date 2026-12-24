from pathlib import Path
from shutil import copy2
import csv,os,hashlib,re
from PIL import Image
d=Path(os.environ['D'])
r=Path('/Volumes/SkyArcStorage/Deliveries/0.10.24')
out=r/'Data'
out.mkdir(exist_ok=True)
for name in '''sources210.sha256 support209.sha256 tools209.log binaries210.log sequence210.csv ship206-210.csv capture210.sha256 seq-cross210.csv first210.csv conditions210.csv conditions200to210.csv motion-210/motion.csv rolling210.log L210.csv L-cross210.csv roll-cross210.log sensitivity.py collect206.py album210.py prints210.py phys209.log dev209.log pedal209.log tests210.log pipelines210.log cold210.csv local210.log cold210.audit edges210.audit conditions210.audit sensitivity.log collect206.log pair-conditions210.log probe-final.log panel-check210.log panel-night210.rs panel-check210.py check-invalidation.sh edge-control210.py panel210.log compile bin210.py L210.check L210e.check L210r.check L210n.check workspace210-retest.log roll210/roll.csv motion210.log phone210/install.log phone210/final-version.txt phone210/tour.log phone210/timing.log phone206/paired.csv phone206/pairs.csv phone206/slots.csv phone206/stages-diff.csv phone206/sensitivity.csv phone206/summary.log phone206/c01.log phone206/diffs.csv phone206/valid.txt phone206/weather1.csv phone206/weather2.csv boot210.log sim210.err mac210tour.log'''.split():
 copy2(d/name,out/Path(name).name)
for name in ['edges210','edges210r','edges210s','edgesrebuilt210a','edgesrebuilt210b','edgesrebuilt210c']:
 copy2(d/name/'compare.csv',out/(name+'.csv'))
 copy2(d/(name+'.log'),out/(name+'.log'))
copy2(d/'phone207/index.csv',out/'touchdown207.csv')
copy2(d/'phone207/verify.log',out/'touchdown207.log')
for ver in (200,208,209,210):
 src=d/('base' if ver==200 else 'phone'+str(ver))
 f,=list(src.glob('timing-*/data/results.csv'))
 copy2(f,out/('results'+str(ver)+'.csv'))
 if ver==210:
  copy2(f.parent/'flight.csv',out/'flight210.csv')
  copy2(f.parent.parent/'launch.log',out/'launch210.log')
for f in ['Landing.md','Sequence.md']:
 refs=re.findall(r'\]\((/Volumes/[^)]+\.png)\)',(r/f).read_text())
 assert refs
 for name in refs:
  im=Image.open(name);im.verify()
 print(f,len(refs))
for n,k in [('Comparison.html',16),('Touchdown.html',28)]:
 data=(r/n).read_bytes()
 assert data.count(b'data:image/png;base64,')==k
 print(n,k)
print('files',len(list(out.iterdir())))
