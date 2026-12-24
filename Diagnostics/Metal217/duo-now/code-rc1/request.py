"""Queue an explicit one-shot job at the next existing serial experiment boundary."""
import sys,json,re,os,datetime
from pathlib import Path
if not __debug__:raise RuntimeError('Cannot run validation with -O')
D=Path(os.environ['D'])
q=D/'duo-now'
tag,job,*args=sys.argv[1:]
assert tag.isalnum() and len(tag)<25 and not (q/('taken-'+tag+'.json')).exists()
assert all(re.fullmatch('[a-zA-Z0-9_:.+-]+',x) for x in args)
assert job in ('start','queue','rc','rerun','resume','install-first')
item=dict(tag=tag,job=job+'.sh',args=args,issued=datetime.datetime.now().astimezone().isoformat())
pending=q/('request-'+tag+'.json')
with pending.open('x') as f:json.dump(item,f)
os.link(pending,q/'priority.json')
print('Scheduled in serial lock',tag,job)
