"""B1 experiment. Compile off-device only. Reject any drift in the tested F sources."""
from forge import *
import re,textwrap
sys.path.insert(0,str(T/'jobs/F1/R2/F1'))
from patch import _function
from verify import Flow, cases
from flow_check import parts
from inspect_branch import audit
SIG='inline metal::float4 f1_landscape'
TAGS=['== 7.0','< 0.5','>= 90.0','== 88.0','== 87.0','== 86.0','== 85.0','== 3.5']

def branch(src):
    # Skip an entire braced block, checking the alternate follows immediately.
    demand(src.startswith('{'),'missing block')
    depth=0
    for i,c in enumerate(src):
        depth+=(c=='{')-(c=='}')
        if not depth:return src[1:i],src[i+1:]
    raise ValueError('braces')

def shorten(text):
    f=_function(text,SIG)
    caller=_function(text,'fragment facade_fsOutput facade_fs')
    demand(len(re.findall(r'\bf1_landscape\b',text))==2 and text.count(f)==1,'shared helper')
    demand('    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4, g,' in caller,'tag')
    start=f.index('    if (s_22.part == 7.0) {')
    prefix=f[:start]
    demand(not re.search(r'\bs_22(?:\.part)?\s*=(?!=)',prefix),'modified tag')
    demand(not any(m in f for m in ('/*','//','#','"',"'")),'not a simple generated block')
    demand(not re.search(r'\bSurface\s*[*&]',text),'reference alias')
    demand(not re.search(r'(?:[+\-]{2}\s*s_22|\bs_22(?:\s*\.\s*part)?\s*(?:[+\-]{2}|[-+*/%&^|]=))',prefix),'mutable tag')
    demand(len(re.findall(r'\bs_22\b(?!\.)',prefix))==3 and all(x in prefix for x in ['Surface s_22,','night_scene(s_22,','hills(s_22,']),'unknown alias')
    chain=f[start:].lstrip()
    for i,tag in enumerate(TAGS):
        tok=f'if (s_22.part {tag}) '
        demand(chain.startswith(tok),'unexpected predicate '+tag)
        yes,rest=branch(chain[len(tok):])
        demand(rest.startswith(' else {'),'missing else')
        no,rest=branch(rest[6:])
        if not i:
            tail=rest
            demand(tail.startswith('\n    if (landing_1) {'),'trailing code')
        else:demand(not rest.strip(),'interleaved side effects')
        chain=no.lstrip()
    demand(yes.count('f1_forward(')==1 and yes.count(';')==3,'different color flow')
    short=prefix+textwrap.indent(textwrap.dedent(yes).strip(),'    ')+tail
    out=text.replace(f,short)
    kept=_function(out,SIG)
    demand(kept.startswith(prefix) and kept.endswith(tail),'prefix or tail changed')
    demand(audit(text)==audit(out),'sampling changes')
    return out

def run(lib):
    original=(P/'R2'/f'{lib}.metal').read_text()
    demand(lib in ('daylight','clear_dusk') and sha(original.encode())==read(P/'R2/pins.json')['libs'][lib]['F'],'not approved input')
    new=shorten(original)
    for bad in [original.replace('f_2.part = 3.5;', 'f_2.part = 4.0;'),original+'\nvoid unexpected(){ f1_landscape(dummy); }',original.replace('if (s_22.part < 0.5)','if (s_22.part < 5.0)'),original.replace('if (s_22.part == 86.0)','c_23.x *= 0.5; if (s_22.part == 86.0)')]:
        try:shorten(bad)
        except ValueError:continue
        raise AssertionError('missed structural negative')
    for edit in ['s_22.part += 1.0;', '++s_22.part;', 'alter(s_22);','// }']:
        try:shorten(original.replace('    if (s_22.part == 7.0) {', '    '+edit+'\n    if (s_22.part == 7.0) {'))
        except ValueError:continue
        raise AssertionError('tag mutation')
    ref=Flow((H/'baseline/A1'/f'{lib}.metal').read_text(),'a')
    model=Flow(original,'on')
    # Parse actual shortened shader; do not let Flow pre-prune the revised source.
    model.params,model.main=parts('\n'+_function(new,SIG)+'\n',SIG)
    count=0
    for args in cases(lib):
        demand(ref.shade(**args)==model.shade(**args),'changed expression order')
        count+=1
    alt=new.replace('n_27 = -(_e50);','n_27 = _e50;')
    model.params,model.main=parts('\n'+_function(alt,SIG)+'\n',SIG)
    demand(ref.shade(raw=57.,flip=True)!=model.shade(raw=57.,flip=True),'normal mutation')
    out=P/'R3'/f'{lib}.metal'
    if out.exists():demand(out.read_text()==new,'changed payload')
    else:out.write_text(new)
    if not (P/'R3'/f'{lib}.diff').exists():(P/'R3'/f'{lib}.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),new.splitlines(True),'F/'+out.name,'facade-only/'+out.name)))
    return dict(base=sha(original.encode()),output=sha(new.encode()),before=len(_function(original,SIG).splitlines()),after=len(_function(new,SIG).splitlines()),symbolic=count,negatives=9)
if __name__=='__main__':
    stats={lib:run(lib) for lib in ('daylight','clear_dusk')}
    pins=read(P/'R3/pins.json') if (P/'R3/pins.json').exists() else stats
    demand(all(stats[k]['output']==pins[k]['output'] for k in pins),'shader drift')
    (P/'R3/hardening.json').write_text(json.dumps(stats,indent=2))
    print(stats)
