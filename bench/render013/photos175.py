"""Offline RGB checks of numbered phone PNGs. Source captures are immutable."""
import sys, csv
from pathlib import Path
from PIL import Image
import numpy as np

def rgb(path):
    with Image.open(path) as img:
        assert img.size == (2853,2007)
        return np.asarray(img.convert('RGB'), dtype=np.int16)

def main(folder):
    files=sorted((folder/'data').glob('*.png'))
    with (folder/'compare.csv').open('w', newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['file','against','changed','gt8','max','mae','x','y'])
        for p in files:
            shot,slot,arm,k=p.stem.split('-')
            if slot=='00' or (slot=='01' and arm=='A'):
                assert arm=='A'
                previous=p
                ref=rgb(p)
                continue
            assert previous.stem.split('-')[0] == shot
            diff=np.abs(rgb(p)-ref)
            peak=diff.max(axis=2)
            y,x=np.unravel_index(peak.argmax(),peak.shape)
            writer.writerow([p.name,previous.name,(peak>0).sum(),(peak>8).sum(),
                           peak.max(),round(float(diff.mean()),8),x,y])
if __name__=='__main__':
    main(Path(sys.argv[1]))
