"""Read-only supplement to I2's existing Nora validator. No launch or install."""
import argparse
import csv
import json
from pathlib import Path
import re
import runpy

N = runpy.run_path(str(Path(__file__).resolve().parents[1]/'duo-nora.py'))
require = N['require']


def inspect(data, window):
    match = re.fullmatch(r'([0-9]+)-([0-9]+)', window)
    require(match, 'Use LO-HI')
    lo,hi = map(int,match.groups())
    require(0<=lo<=hi<630 and hi-lo<32,'Window out of bounds')
    data=Path(data)
    app=json.loads((data/'nora219.json').read_text())
    require(app['mode']=='nora-photos' and app['interrupted'] is False and not app['recovery']
            and app['lab']['requested'] in N['ARMS'] and app['lab']['requested']!='GP'
            and app['rows']==690,'Unexpected mode, interruption, arm, or count')
    root=data.parent
    full=data.name=='data' and (root/'run.json').is_file()
    if full:
        N['validate'](root,mode='nora-photos')
    rows=N['read'](data/'nora.csv')
    require(len(rows)==690 and [i-60 for i,r in enumerate(rows) if r['shot']=='1']==list(N['SHOTS']),
            'Original shot list changed')
    for i,row in enumerate(rows):
        require(row['serial']==str(i+1) and row['shot'] in ('0','1') and
                abs(float(row['t'])-(i-60)/30.)<=.00001, 'Wrong serial, shot or clock')
    folder=data/'Motion'
    require(folder.is_dir() and not folder.is_symlink(),'Missing or linked Motion directory')
    names=[f'frame-{i:04}.png' for i in range(lo,hi+1)]
    require(sorted(p.name for p in folder.iterdir())==names,'Unexpected or missing motion frame')
    receipt=None
    if data.name=='data' and (root/'complete.json').is_file():
        receipt=json.loads((root/'complete.json').read_text())
        require(receipt['run']==app['run'],'Mixed receipt')
    ordered=[]
    for i,name in enumerate(names,lo):
        p=folder/name
        require(p.is_file() and not p.is_symlink(),'Invalid motion file')
        sha=N['verify_photo'](p,(2853,2007))
        if receipt is not None:
            require(receipt['hashes'].get('data/Motion/'+name)==sha,'Motion receipt mismatch')
        if i in N['SHOTS']:
            number=N['SHOTS'].index(i)+1
            require(rows[i+60]['id']==f'{number:02}' and
                    N['verify_photo'](data/f'Nora-{number:02}.png',(2853,2007))==sha,
                    'Overlap differs from numbered image')
        ordered.append(dict(index=i,serial=i+61,name=name,sha256=sha))
    return dict(run=app['run'],window=window,full_nora_checked=full,
                receipt_checked=receipt is not None,frames=ordered)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--data',required=True,type=Path)
    parser.add_argument('--motion219',required=True)
    opts=parser.parse_args()
    try:
        print(json.dumps(inspect(opts.data,opts.motion219),indent=2))
    except (OSError,KeyError,TypeError,ValueError,csv.Error) as exc:
        parser.error(str(exc))
