"""Record all extra matched-view trials, including mismatches in either build."""
from pathlib import Path
from csv import writer
from hashlib import sha256
import sys
from PIL import Image
import numpy as np

work = Path(sys.argv[1])
here = Path(__file__).resolve().parent
with (here/'checks/recheck.csv').open('w') as f:
    rows = writer(f)
    rows.writerow(['mode','run','view','vs_original_pixels','max_delta','sha256'])
    for mode,views in [('pics',['01','02','09']),('four',['25'])]:
        for view in views:
            name = view+'.png'
            ref = np.asarray(Image.open(work/(mode+'reference')/name).convert('RGBA'),dtype=np.int16)
            other = [work/(mode+'deliver')/name]
            for variant in ['old','new']:
                other.extend(sorted(work.glob(f'{mode}-{variant}-*/{name}')))
            for path in other:
                px = np.asarray(Image.open(path).convert('RGBA'),dtype=np.int16)
                delta = np.abs(px-ref).max(axis=2)
                rows.writerow([mode,path.parent.name,view,(delta>0).sum(),delta.max(),sha256(path.read_bytes()).hexdigest()])
