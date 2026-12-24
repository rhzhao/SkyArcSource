from pathlib import Path
p=Path('evidence_scope.py')
s=p.read_text().replace('import csv','import csv\nimport text_index')
s=s.replace('    rows=[]','    batch=text_index.incoming()\n    r6=Archive("R6")\n    rows=[]',1)
s=s.replace('independent_signature=False','external_seal_verified=False')
s=s[:s.index('            peer = path.read_bytes()')]+'''            text_index.entries(row,path,root/"input"/folder/mode,root/"input"/patch,batch,r6)
'''+s[s.index('        rows.append(row)'):]
s=s.replace('    return dict(manifest=F1_MANIFEST','    check(not batch,"extra peer records")\n    return dict(tools=text_index.TOOLS,manifest=F1_MANIFEST')
s=s.replace('def summarize():','''RUNS={"0":"02-GP-d0q1","1":"01-GP-d1q1"}


def report_path(key):
    check(key in {b+"-"+p for b in ("220","221") for p in RUNS}, "unknown build/period")
    build,period=key.split("-")
    return "M5/evidence/real/"+build+"-"+RUNS[period]+"/report.json"


def summarize():''')
s=s[:s.index('        build,period = key.split')]+'''        path = report_path(key)
'''+s[s.index('        raw = a.raw(path)'):]
s=s.replace('    for key,d in base["diagnostic"].items():','    check(set(base["diagnostic"])=={"220-0","220-1","221-0","221-1"},"bad period coverage")\n    for key,d in base["diagnostic"].items():')
s=s.replace('independent_signatures=0','external_seals_verified=0')
p.write_text(s)
for n in ['crossread','proof','r6_controls']:
 p=Path(n+'.py')
 p.write_text(p.read_text().replace('independent_signatures=0','external_seals_verified=0').replace('independent_freeze_verified','external_seal_verified'))
