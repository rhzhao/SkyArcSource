#!/usr/bin/env python3
"""Controlled Web-assist on/off comparison. Never changes the archived captures."""
from pathlib import Path
import csv
import subprocess
import sys
from tempfile import TemporaryDirectory
from compare import ROOT, trace, require

def compare_profiles(binary, target):
    inputs = ROOT / 'fixtures/inputs'
    trials = ['00-skimming','04-pitch','05-roll','06-yaw','08-takeoff','09-approach','11-stick']
    rows = []
    with TemporaryDirectory() as folder:
        trials_in = Path(folder) / 'controls'
        out = Path(folder) / 'computed'
        trials_in.mkdir()
        for name in trials:
            header, controls = (inputs / (name+'.csv')).read_text().split('\n', 1)
            h = header.split(',')
            for flag in ('0','1'):
                h[-1] = flag
                (trials_in / f'{name}-{flag}.csv').write_text(','.join(h)+'\n'+controls)
        subprocess.run([binary, trials_in, out], check=True,stdout=subprocess.DEVNULL)
        for name in trials:
            h = (inputs / (name+'.csv')).read_text().splitlines()[0].split(',')
            for flag,mode in [('1','WEB'),('0','CORE')]:
                raw = (out / f'{name}-{flag}.bin').read_bytes()
                if flag=='1':
                    require(raw==(ROOT/'out'/f'{name}.bin').read_bytes(),name+' baseline changed')
                if flag=='0' and name=='11-stick':
                    require(raw==(ROOT/'out'/'12-raw.bin').read_bytes(),'raw stick mismatch')
                frames = list(trace(raw,int(h[2]),int(h[1]),name))
                extra = max(abs(f[78]) for f in frames)
                rate = max(abs(f[k+79]-f[k+6]) for f in frames for k in range(3))
                if flag=='0':
                    require(extra==0 and rate==0,name+' core still adds a post-step turn')
                if flag=='1' and name=='04-pitch':
                    require(extra>0 and rate>0,'pitch control failed to exercise the Web path')
                if name in ('08-takeoff','09-approach'):
                    require(any(f[27]!=frames[0][27] for f in frames),name+' missing ground transition')
                change = next((t for t,f in enumerate(frames,1) if f[27]!=frames[0][27]),'')
                rows.append([name,mode,len(frames),round(extra,6),round(rate,6),change,int(frames[-1][-1])])
    with target.open('w',newline='') as stream:
        writer = csv.writer(stream,lineterminator='\n')
        writer.writerow(['scenario','mode','ticks','max_abs_added_g','max_abs_added_axis_rad_s','first_gear_contact_change','end_code'])
        writer.writerows(rows)
    print('7 paired input checks passed')

if __name__=='__main__':
    compare_profiles(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
