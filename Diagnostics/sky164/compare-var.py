from pathlib import Path
import sys,numpy as np
root=Path('/tmp/sky164')
for run in sys.argv[1:]:
 for b in ['before','after']:
  changed=0
  for f in sorted((root/('capture-'+run)).glob('*.bgra')):
   g=(root/('capture-'+b))/f.name
   a=np.fromfile(f,'uint32')
   x=np.fromfile(g,'uint32')
   changed+=np.count_nonzero(a!=x)
  print(run,b,changed)
