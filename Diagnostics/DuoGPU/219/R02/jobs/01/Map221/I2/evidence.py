"""Reproduce only local delivery evidence, never change a run."""
import csv
import json
from pathlib import Path
import runpy
import subprocess
import sys

here = Path(__file__).resolve().parent
test = runpy.run_path(str(here/'check_cpu.py'))
root = test['F']
cli = [sys.executable,'-I','-B',here/'map_replay.py']
raw = subprocess.run(cli+['--root',root],capture_output=True,check=True).stdout
paths = list(test['v'].scan(root))
assert raw == subprocess.run(cli+['--offline',*paths],capture_output=True,check=True).stdout
strict = test['original']()
runs = json.loads(raw)['runs']
assert len(runs)==len(strict)==8
(here/'replay221.json').write_bytes(raw)
(here/'strict221.json').write_text(json.dumps(strict,indent=2,ensure_ascii=False)+'\n')
with (here/'runs.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow('record,run,entry,period,q,stop,console,flight_submissions,map_submissions,gpu_completed,first_callback,first_screen,last_callback,settled_display,zero_serials,stream_samples,peak_missing,uploads,charged_bytes,original,r3,acceptance'.split(','))
    for r,s in zip(runs,strict):
        assert r['run']==s['run'] and r['receipt_sha256']==s['receipt_sha256']
        stream=r['streaming']
        w.writerow([r['directory'],r['run'],r['entry'],r['period'],r['quality'],r['stop'],
                    r['export']['console']['status'],r['flight_submissions'],r['map_submissions'],
                    len(r['gpu_completed_map_serials']),r['first_callback'],r['first_screen'],
                    r['callbacks'][-1]['presentation'],r['final_settled_display'],
                    ' '.join(map(str,r['zero_present_map_serials'])),stream['map_samples'],stream['peak_missing'],
                    stream['uploads'],stream['charged_bytes'],s['original_status'],s['r3_status'],r['acceptance']])
