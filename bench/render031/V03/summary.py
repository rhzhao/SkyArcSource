import csv, pathlib
D=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
def read(p): return list(csv.DictReader(open(p)))
for q,first,second in [(1,'q1-rt','q1-rt2'),(2,'q2-rt1','q2-rt2')]:
 p=D/'jobs/DYN/out'
 f,g=[read(p/s/'frames.csv') for s in [first,second]]
 print(q, len(f),len(g))
 for a,b in zip(f,g):
  assert (a['scene'],a['shot'],a['stamp'])==(b['scene'],b['shot'],b['stamp'])
  if (a['color'],a['mirror'])!=(b['color'],b['mirror']):print(a['scene'],a['shot'], a['color'], b['color'], a['mirror'],b['mirror'])
 for s in [first,second]:
  data=read(p/s/'pairs.csv')
  print(s,len([x for x in data if x['expect']=='equal']),[(x['check'],x['shot'],x['diff_px'],x['bbox']) for x in data if x['expect']=='equal' and x['pass']!='true'])
  print([(x['check'],x['shot'],x['diff_px'],x['mirror_px']) for x in data if x['expect']=='differ' and (x['shot'] in ['dome-dusk','east-dusk','east-flip'] or 0<int(x['diff_px'])<100)])
 data=[]
 for s in [f'A-B-{q}-photo-vis0',f'B-A-{q}-photo-vis1']:
  path=D/'survey'/s
  f=read(path/'diff.csv');data.append(f)
  print(s,len(f),'vis',set(z['vis'] for z in f), 'raw vis',set(z['vis'] for z in read(path/'raw.csv')))
  for pair in ['AA','BB','AB','AB2']:
   t=[x for x in f if x['pair']==pair and int(x['n'])]
   print(pair,len(t),sum(int(z['n']) for z in t),sum(int(z['gt8']) for z in t),sum(int(z['gt32']) for z in t),sum(int(z['alpha']) for z in t),max([int(z['peak']) for z in t]+[0]),[(z['id'],z['n'],z['peak'],z['x'],z['y']) for z in t if pair in ['AA','BB'] or int(z['peak'])>3 or z['id'] in ['14','28','21','27']])
  print('AB n/peak', ' '.join(z['id']+'='+z['n']+'/'+z['peak'] for z in f if z['pair']=='AB'))
 print('direction changes',[(a['id'],a['pair'],a['n'],b['n'],a['peak'],b['peak']) for a,b in zip(*data) if a!=b])
