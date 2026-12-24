#!/usr/bin/env python3
import os,sys,subprocess,json
from pathlib import Path
from run import ROOT,verify,sha,require
from summarize import rows,select,table
def main():
    out=(ROOT/sys.argv[1]).resolve()
    require(out.parent==ROOT,'child outputs')
    out.mkdir()
    os.chdir(out)
    os.environ.update(TMPDIR=str(ROOT/'tmp'))
    require(verify()==(ROOT/'data/inputs.sha256').read_text(),'inputs')
    args=json.loads((ROOT/'data/build.json').read_text())
    args[args.index(str(ROOT/'project.rs'))]=str(ROOT/'sensitivity.rs')
    args[args.index('project')]='sensitivity'
    subprocess.run(args,check=True)
    with open('area.csv','x') as f:subprocess.run(['./sensitivity'],stdout=f,check=True)
    rr=rows('area.csv')
    b=ROOT.parent/'B3/geom_buckets.csv'
    stamp=sha(b)
    diffs=[]
    for row in rows(b):
        sn=row['serial']
        for own in select(rr,'serial',sn):
            key=own['bin']
            require(own['triangles']==row['area_'+key],'B3 count')
            actual=float(own['alt_f32_clip_area'])
            target=float(row['w_'+key])
            diffs.append(dict(serial=sn,bin=key,fp32_area=f'{actual:.12f}',b3_two_decimals=target,abs_diff=f'{abs(actual-target):.12f}',
                matches_rounded=int(f'{actual:.2f}'==f'{target:.2f}'),same_d1_bucket=int(own['changed_bin_or_winding']=='0')))
    require(sha(b)==stamp,'peer input changed')
    Path('peer.sha256').write_text(f'{stamp}  {b}\n')
    table('contrast.csv',diffs)
    print('B3 rounded areas matched',sum(d['matches_rounded'] for d in diffs),'/',len(diffs),'and all-five-bin counts matched.')
    print('Changed bins or winding with f32 edge intersections',sum(int(r['changed_bin_or_winding']) for r in rr))
if __name__=='__main__':main()
