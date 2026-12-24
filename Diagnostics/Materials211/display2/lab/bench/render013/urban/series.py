"""Compare only matching camera, clock and series sample. Slot 01 is the settled A."""
from pathlib import Path
import numpy as np
import sys, csv
from PIL import Image
def read(path):
    with Image.open(path) as im:
        assert im.size==(2853,2007)
        return np.asarray(im.convert('RGB'),dtype=np.int16)
def check(root):
    with (root/'motion.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['file','against','changed','gt8','max','mae','x','y'])
        for p in sorted((root/'data').glob('*.png')):
            shot,slot,arm,sample=p.stem.split('-')
            if int(slot)<2:continue
            ref=p.with_name(f'{shot}-01-A-{sample}.png')
            diff=np.abs(read(p)-read(ref))
            peak=diff.max(axis=2)
            y,x=np.unravel_index(peak.argmax(),peak.shape)
            w.writerow([p.name,ref.name,(peak>0).sum(),(peak>8).sum(),
                        peak.max(),round(float(diff.mean()),8),x,y])
if __name__=='__main__':check(Path(sys.argv[1]))
