"""Read-only supplement to I2's existing Nora validator. No launch or install."""
import argparse
import csv
import json
from pathlib import Path
import re
import runpy

N = runpy.run_path(str(Path(__file__).resolve().parents[1]/'duo-nora.py'))
require = N['require']


def inspect(data, window, **expected):
    data=Path(data)
    require(data.name=='data' and not data.is_symlink(),'Expected RUN/data')
    result=N['validate'](data.parent,mode='nora-photos',motion219=window,**expected)
    return dict(run=result['run'],**result['motion219'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--data',required=True,type=Path)
    parser.add_argument('--motion219','--motion',required=True)
    parser.add_argument('--build',type=int)
    parser.add_argument('--content')
    parser.add_argument('--period',type=int,choices=(0,1))
    parser.add_argument('--quality',type=int,choices=(1,2))
    parser.add_argument('--experiment219',dest='arm',choices=N['ARMS'])
    opts=parser.parse_args()
    try:
        print(json.dumps(inspect(opts.data,opts.motion219,arm=opts.arm,quality=opts.quality,period=opts.period,build=opts.build,content=opts.content),indent=2))
    except (OSError,KeyError,TypeError,ValueError,csv.Error) as exc:
        parser.error(str(exc))
