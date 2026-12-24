from pathlib import Path
import hashlib,re
for target,values in [('collect232.py',{'CLOCK_SHA':'chronology232.py','UNIFORM_SHA':'uniforms232.py'}),('compare232.py',{'COLLECT_SHA':'collect232.py'})]:
 p=Path(target);s=p.read_text()
 for k,n in values.items():
  s,count=re.subn(k+"='[a-f0-9]+'",k+"='"+hashlib.sha256(Path(n).read_bytes()).hexdigest()+"'",s)
  if count!=1:raise ValueError(k)
 p.write_text(s)
