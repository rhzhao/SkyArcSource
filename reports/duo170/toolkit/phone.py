#!/usr/bin/env python3
"""Measure original RGB captures with identical scripted poses. No device access."""
from pathlib import Path
import csv
from PIL import Image
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
REF=ROOT.parent/'duo166/proof169'
def read(p):
    with Image.open(p) as image:
        assert image.size==(2853,2007)
        return np.array(image.convert('RGB'),dtype=np.int16)

def main():
    with (ROOT/'shots.csv').open() as f:
        shots=list(csv.DictReader(f))
    assert [r['id'] for r in shots]==[f'{i:02}' for i in range(1,57)]
    measurements=[]
    for shot in shots:
        i=shot['id']
        assert shot['path']=='images/'+i+'.png'
        a,b=read(REF/shot['path']), read(ROOT/shot['path'])
        e=np.abs(a-b)
        level=e.max(axis=2)
        measurements.append([i,int((level>0).sum()),int((level>8).sum()),int(level.max()),round(float(e.mean()),7)])
    with (ROOT/'checks/phone.csv').open('w',newline='') as f:
        out=csv.writer(f)
        out.writerow(['id','pixels','gt8','max','mean'])
        out.writerows(measurements)
    for pulse in (False,True):
        rows=[r for r in measurements if (int(r[0])%14==0)==pulse]
        print('pulse' if pulse else 'other',len(rows),'same',sum(not r[1] for r in rows),
            'changed',sum(r[1] for r in rows),'over 8',sum(r[2] for r in rows),
            'max',max(r[3] for r in rows),'largest mean',max(r[4] for r in rows))

if __name__=='__main__':main()
