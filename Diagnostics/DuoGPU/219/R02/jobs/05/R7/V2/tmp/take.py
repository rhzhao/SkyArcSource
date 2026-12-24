from pathlib import Path
import re, hashlib
p=Path('pins.py')
s=p.read_text()
for key,name in [('COHORT','cohort'),('REVIEW','review-inputs'),('COMPAT','compat')]:
    h=hashlib.sha256(Path(name+'.sha256').read_bytes()).hexdigest()
    s=re.sub('^'+key+"='[0-9a-f]+'",key+"='"+h+"'",s,flags=re.M)
p.write_text(s)
