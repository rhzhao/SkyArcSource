if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""One whole process per member. The meter always exits before a flight starts."""
import sys,os,subprocess,json,time
from run import D
k=os.path.dirname(os.path.realpath(__file__))
os.chdir(k)
def once(*args):
 subprocess.run(list(args) if os.environ.get('EXCLUSIVE217')=='1' else [sys.executable,'-B','serial.py',*args],check=True)
def block(name,x,y,period,quality,mode,order,meter):
 assert order in ('ABBA','BAAB','AA','BB','BA','AB')
 keys=dict(A=x,B=y);specs=[f'{keys[ch]}:{period}:{quality}:{mode}:{name}{order}{i+1}' for i,ch in enumerate(order)]
 out=D/'blocks'/f'{name}{order}.json';out.parent.mkdir(exist_ok=True)
 data=dict(name=name,x=x,y=y,order=order,specs=specs,exe=os.environ.get('EXE','repro'),meter=meter)
 if out.exists():
  assert json.loads(out.read_text())==data
 else:out.write_text(json.dumps(data,indent=2))
 def cal(t):
  tag='iso'+name+order+t
  if meter and not (D/'cal'/tag/'ok').is_file():once('env','METER_ISOLATED=1','bash','M01/test.sh','meter3',tag,'4')
 cal('lo')
 for spec in specs:
  if not (D/'nora'/spec.replace(':','-')/'ok').is_file():once('env','EXE='+data['exe'],sys.executable,'-B','nora.py',spec)
 cal('hi')
if __name__=='__main__':
 for spec in sys.argv[1:]:
  vals=spec.split(':'); assert len(vals)==7
  block(*vals,os.environ.get('CAL','0')=='1')
