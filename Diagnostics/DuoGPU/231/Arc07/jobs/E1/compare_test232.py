"""Recheck the real historical controls separately from the synthetic 232 sequence."""
from sample232 import *
import compare232 as d

def motion_archive(out):
    src=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
    a=src/'fEastMotion/02-F-d0q1'
    b=src/'nora02/01-A-d0q1'
    original=runpy.run_path(str(B/'platform/Apple/duo-nora.py'))
    revised=runpy.run_path(str(out/'duo-nora.py'))
    checks=[]
    for folder in (a,b):
        # Old parser, original receipt and original run remain untouched.
        args=dict(motion219='489-518',build=221,period=0,quality=1)
        x=original['validate'](folder,**args)
        y=revised['validate'](folder,**args)
        assert x==y and x['motion219']['receipt_checked'] and len(x['motion219']['frames'])==30
        checks.append(x['motion219']['frames'])
    assert checks[0]==checks[1]
    records=[]
    for r in checks[0]:
        frames=[d.decode(p/'data/Motion'/r['name'],r['sha256']) for p in (a,b)]
        assert frames[0]==frames[1]
        records.append(dict(**r,rgba_sha256=c.digest(frames[0])))
    put(out/'legacy221-motion.json',dict(build=221,window=[489,518],original_parser_same=True,
        receipts=[digest(p/'complete.json') for p in (a,b)],sources=[str(a),str(b)],frames=records,
        warning='Historical 30-frame positive control only, not a 232 run or two 60-frame segments'))
    print('Legacy 221 motion F/A exact',len(records),flush=True)

def run(out):
    assert out.parent.samefile(HERE/'samples')
    history=d.replay(O)
    put(out/'archived229-negative.json',history)
    print('Archived FT minus F', [r['nonzero_pixels'] for r in history],flush=True)
    motion_archive(out)
    for name,period,arm in [('TEST-DUSK-FN',1,'FN'),('TEST-DAY-FN',0,'FN'),('TEST-DAY-F2',0,'F')]:
        root=flight_fixture(out,name,period,arm)
        verify(root)
    for name,labels in [('dusk',['TEST-DUSK','TEST-DUSK-FN']),('day',['TEST-DAY','TEST-DAY-FN','TEST-DAY-F2'])]:
        result=d.compare([out/k for k in labels],**opts(out))
        put(out/f'{name}-comparison.json',result)
        assert result['synthetic'] and not result['grant_timing'] and not result['identity_verified']
        assert result['repeat_F_checked']==(name=='day')
        assert all(p['decoded_equal'] for p in result['pairs'])
        print(name,result['comparison'],result['grant_timing'],flush=True)

if __name__=='__main__':run(HERE/'samples'/sys.argv[1])
