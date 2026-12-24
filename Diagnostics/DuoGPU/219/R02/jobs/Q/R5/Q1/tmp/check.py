from pathlib import Path
import csv,os,collections,hashlib
from PIL import Image
import numpy as np
I=Path(os.environ['I'])
rows=list(csv.DictReader(open(I/'index.csv')))
files={r['label']+'/'+r['file']:r['sha256'] for r in rows}
labels=list(dict.fromkeys(r['label'] for r in rows))
def paths(l):
    return [x for x in files if x.startswith(l+'/')]
if __name__=='__main__':
    print(hashlib.sha256((I/'index.csv').read_bytes()).hexdigest())
    print(len(rows),len(files),len(set(files.values())))
    for l in labels:
        print(l,' '.join(x.split('/')[-1][:-4] for x in paths(l)))
    sizes=collections.Counter()
    for p,h in files.items():
        assert (I/p).resolve().is_relative_to(I)
        assert hashlib.sha256((I/p).read_bytes()).hexdigest()==h,p
        with Image.open(I/p) as img:
            sizes[img.size,img.mode]+=1
            img.verify()
    print(sizes)
