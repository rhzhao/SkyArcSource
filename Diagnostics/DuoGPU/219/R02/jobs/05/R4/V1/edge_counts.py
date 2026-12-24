"""Check three fixed V photo routes against the CPU ranges. No image or timing verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import frames

HERE=Path(__file__).resolve().parent
COUNTS=(('batches','logical'),('candidates','edge_runs'),('tris','tris'),('candidate_tris','edge_tris'))


def check_rows(route,expected):
    frames.require(len(route)==len(expected)==690,'expected all 690 fixed frames')
    for n,(got,ref) in enumerate(zip(route,expected),1):
        frames.require(got['arm']==got['actual']==got['requested']=='V' and got['library_origin']=='A',
                       f'wrong selection at {n}')
        frames.require(got['serial']==ref['serial']==str(n),'wrong serial')
        frames.require(all(got[a]==ref[b] for a,b in COUNTS),f'edge counters differ at {n}')
    frames.require([int(r['serial']) for r in route if r['batches']=='0']==list(range(652,691)),
                   "unexpected empty selections")


def check_group(group):
    frames.require(len(group)==len({r['run'] for r in group})==3,'need three distinct runs')
    fields=('build','model','period','quality','library_sha256','resources','weather','lock')
    frames.require(all(all(r[k]==group[0][k] for k in fields) for r in group),'mixed captures')
    frames.require(all(r['mode']=='nora-photos' and r['arm']=='V' and r['quality']==1 and
                       not r.get('recovery') and not r.get('motion219') and not r.get('motion') and
                       not set(r['args']).intersection({'--v3-proof','--v3-hiz','--v3-merge','--map-cut219','--motion219','--motion'})
                       for r in group),'expected ordinary V photo captures only')


def validate(runs,validator):
    expected=frames.rows(HERE/'evidence/cpu-690.csv')
    group=[]
    for run in runs:
        meta=json.loads((run/'run.json').read_text())
        frames.require(not (run/'complete.json').is_symlink() and (run/'complete.json').is_file(),'missing receipt')
        frames.require(not any((run/'data').glob('v[13].*')) and not (run/'data/Motion').exists(),'mixed probe')
        receipt=json.loads((run/'complete.json').read_text())
        frames.require(receipt['run']==meta['run'],'invalid receipt')
        for key in ('run.json','data/route218.csv'):
            src=run/key
            frames.require(src.is_file() and not src.is_symlink() and
                           hashlib.sha256(src.read_bytes()).hexdigest()==receipt['hashes'][key],
                           'missing or changed '+key)
        validator(run,mode='nora-photos',arm='V')
        frames.callbacks(frames.rows(run/'data/flight.csv'),frames.rows(run/'data/nora.csv'))
        check_rows(frames.rows(run/'data/route218.csv'),expected)
        group.append(meta)
    check_group(group)
    print('V counts only: three aligned photo routes, 690 frames each. Image and motion gates separate.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs=3,type=Path)
    parser.add_argument('--i2',type=Path)
    args=parser.parse_args()
    i2=frames.matching_tool(args.i2,HERE.parents[3]/'packages/dev221c/proof/src/platform/Apple','duo-nora.py')
    validate(args.runs,runpy.run_path(str(i2))['validate'])
