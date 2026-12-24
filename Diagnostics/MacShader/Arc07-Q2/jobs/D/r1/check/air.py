#!/usr/bin/env python3
"""Per-entry AIR comparison: only facade_fs (and what it alone calls) may differ from F."""
import re,sys
from pathlib import Path
T=Path(__file__).resolve().parent.parent/'tmp'
def funcs(p):
    s=re.sub(r'(, )?![\w.]+( ![\w.]+)?|#\d+','',p.read_text()); d={}
    for m in re.finditer(r'(?ms)^define [^\n]*?@"?([\w.$]+)"?\(.*?^\}',s): d[m.group(1)]=m.group(0)
    return d
for f,c in(('F-daylight','daylight'),('F-daylight','control'),('F-clear_dusk','clear_dusk')):
    a,b=funcs(T/(f+'.ll')),funcs(T/(c+'.ll'))
    ch=sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
    ok=len(a)==len(b) and len(ch)==1 and 'f1_landscape' in ch[0]
    print('PASS' if ok else 'FAIL',c,'functions',len(a),len(b),'changed: f1_landscape only' if ok else ch,'lines',*[d[ch[0]].count('\n') for d in(a,b)])
