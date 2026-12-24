from pathlib import Path
import os,time,csv,json,collections
d=Path(os.environ['D'])
p=d/'stock'
def done(root,pat):
    return sum((i/'ok').is_file() for i in root.glob(pat))
def end(fn):
    if not fn.is_file():return '-'
    text=fn.read_text(errors='replace').strip().splitlines()
    return text[-1][:63] if text else '-'
print(time.strftime('%T'),'phone shock',len((d/'phone217/shock-sequence.csv').read_text().splitlines())-1, end(d/'phone217/shock-pairs.log'))
print('lock runs',done(p/'run','*'),'Nora time',done(p/'nora','*-time-nf*'),'/32; stage g3',done(p/'nora','*g3*'),'city',done(d/'jobs/FX03/runs','*flight*-time'),'removal',done(d/'jobs/FX03/runs','*remove*'))
print(' '.join(f'{tag}:{done(p/"run","*-"+tag+"*")}' for tag in 'first base lang second x gate grid daydusk pulse glass3 sky4 reef0 fp16'.split()))
for key in ['agenda','pulse','fleet2','recheck','daydusk','glass3','reef','downward','late_measure','revisit']:
    file=p/(key+'.log')
    if file.exists() and (time.time()-file.stat().st_mtime<125 or 'FAIL' in end(file) or 'Error' in end(file)):print(key,end(file))
