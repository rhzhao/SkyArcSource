#!/usr/bin/env python3
import os,sys,subprocess,json
from pathlib import Path
from run import ROOT,verify,sha,require
from summarize import rows,select
def main():
    out=(ROOT/sys.argv[1]).resolve()
    require(out.parent==ROOT,'child outputs')
    out.mkdir()
    os.chdir(out)
    os.environ.update(TMPDIR=str(ROOT/'tmp'))
    require(verify()==(ROOT/'data/inputs.sha256').read_text(),'inputs')
    args=json.loads((ROOT/'data/build.json').read_text())
    args[args.index(str(ROOT/'project.rs'))]=str(ROOT/'pixel_probe.rs')
    args[args.index('project')]='pixel_probe'
    subprocess.run(args,check=True)
    with open('pixels.csv','x') as f:subprocess.run(['./pixel_probe'],stdout=f,check=True)
    rr=rows('pixels.csv')
    for pair in rows(ROOT/'peers2/peer.csv'):
        sn=pair['serial']
        if sn not in ['325','565']:continue
        ds=select(rr,'serial',sn)
        for row,tag in [(ds[0],'d1'),(ds[3],'b3')]:
            require(row['center_samples']==pair[tag+'_center_samples'] and row['facade_only_pixels']==pair[tag+'_pixel']
                    and row['winning_triangles']==pair[tag+'_winning_tri'],(sn,row,tag))
    print('D1 and B3 occupancy, winning triangle counts and sample counts reproduced at 325 and 565.')
if __name__=='__main__':main()
