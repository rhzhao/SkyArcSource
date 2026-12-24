"""ON5: compare each patch's delta on OLD B (proof/M03stable) vs its delta on stock B as used in stock/proof/Mix*."""
import difflib,runpy,re,sys
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
O=D/'proof/M03stable'; S=D/'stock/proof/M03stable'
def funcs(text):
    # map line -> enclosing top-level function name
    names=[];cur='?'
    for l in text.splitlines():
        m=re.match(r'^(?:static\s+|inline\s+|\[\[[^\]]*\]\]\s*)*(?:fragment|vertex|kernel)?\s*[\w:<>]+\s+(\w+)\(',l)
        if m and not l.startswith(' '): cur=m.group(1)
        names.append(cur)
    return names
def delta(a,b):
    return [l for l in difflib.unified_diff(a.splitlines(),b.splitlines(),lineterm='',n=0) if l[:1] in '+-' and not l.startswith(('+++','---'))]
lib='hardware.metal'
o=(O/lib).read_text(); s=(S/lib).read_text()
fo=funcs(o)
chg=set()
for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(None,o.splitlines(),s.splitlines(),autojunk=False).get_opcodes():
    if tag!='equal':
        for i in range(i1,max(i2,i1+1)): chg.add(fo[min(i,len(fo)-1)])
print('OLD->stock hardware changed functions:',sorted(chg))
for key in sys.argv[1:]:
    name,_,var=key.partition(':')
    mix=D/'stock/proof'/('Mix'+name+var)/lib
    if not mix.exists(): print(key,'no stock proof');continue
    m=runpy.run_path(str(D/'jobs'/name/'patch.py'))
    try:
        a=m['apply'](o,var) if name.startswith('PH') else (m['apply'](o,keys=[var]) if var else m['apply'](o))
    except Exception as e:
        print(key,'author patch on OLD failed',type(e).__name__,e);continue
    d1=delta(o,a); d2=delta(s,mix.read_text())
    same=d1==d2
    touched=sorted({fo[i] for i,l in enumerate(o.splitlines()) if False})
    print(f"{key:24s} deltaOLD={len(d1)} deltaStock={len(d2)} identical={same}")
    if not same:
        x=[l for l in d1 if l not in d2][:3]; y=[l for l in d2 if l not in d1][:3]
        print('   only-OLD:',x); print('   only-stock:',y)
