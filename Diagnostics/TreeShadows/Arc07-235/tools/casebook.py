from pathlib import Path
import hashlib,json,csv,math,re,sys
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1]
def read(file):
 with file.open() as f:return list(csv.DictReader(f))
def sh(p):
 return hashlib.sha256(p.read_bytes()).hexdigest()
def dirs(x,ver,ctrl,panels):
 stage=x['stage']
 if stage=='UI':
  if x['view']=='panel':return panels+'-panels'
  if int(x['id'])==166:return 'Dev235-day-hud'
  return 'Duo'
 if stage in ('raster234','Dev233','A1234'):t='full'
 elif stage in ('noHorizon','oldRange','noBoat','repeated'):t=ctrl
 else:t=ver
 return stage+'-'+x['period']+'-'+t
def save(name,rows):
 with (D/'checks'/name).open('w') as f:
  out=csv.DictWriter(f,fieldnames=rows[0].keys())
  out.writeheader();out.writerows(rows)
def run(ver,ctrl,panels,part):
 xs=read(D/'checks/photo-plan.csv')
 rows=[]
 proof={}
 for x in sorted(xs,key=lambda x:int(x['id'])):
  dir=dirs(x,ver,ctrl,panels)
  if part=='panels' and x['view']!='panel':continue
  if part=='current' and x['stage'] in ('noBoat','noHorizon','oldRange','repeated','raster236','raster234'): continue
  where=D/'shots'/dir;path=where/x['file']
  if x['stage']=='UI' and not path.exists() and x['view']!='panel':continue
  assert path.exists() and int(path.name.split('-')[0])==int(x['id']),str(path)
  assert (x['stage']=='UI' or (where/'complete.txt').is_file())
  if dir not in proof and x['stage']!='UI':
   a=json.loads((D/'logs'/(dir+'.json')).read_text())
   assert a.get('exit')==0 and not a.get('overlap'),dir
   assert a['stage']==x['stage'] and a['period']==x['period']
   assert a['sha']==sh(D/'packages'/a['tag'])
   proof[dir]=a
  with Image.open(path) as im:
   im.load()
   assert im.format=='PNG'
   if x['stage']!='UI': assert im.size==(1536,1081)
   ext=im.convert('RGB').getextrema()
   assert max(h-l for l,h in ext)>15,(dir,x['file'])
  rows.append({**x,'width':im.width,'height':im.height,'folder':dir,'path':str(path),'sha256':sh(path)})
 assert len({r['id'] for r in rows})==len(rows)
 save('photo-index-'+part+'.csv',rows)
 print(len(rows),'PNG loaded',len(proof),'complete captures')
 (D/'checks'/('run-index-'+part+'.json')).write_text(json.dumps(proof,indent=2))
if __name__=='__main__':run(*sys.argv[1:])
