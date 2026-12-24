"""Mac AIR audit: python3 -B air.py <base pilot231.metal> <xresolve_r1.metal> -> air.json. No GPU."""
import json, re, subprocess, sys
from pathlib import Path
if not __debug__: raise RuntimeError
H = Path(__file__).resolve().parent
def funcs(src, name):
    ll = H/f'tmp/{name}.ll'
    subprocess.run(['xcrun','-sdk','macosx','metal','-w','-S','-emit-llvm','-o',str(ll),src], check=True)
    o = {}
    for f in re.split(r'(?m)^define ', ll.read_text())[1:]:
        f = f[:f.index('\n}\n')]; o[re.search(r'@([\w.]+)\(', f)[1]] = f
    return o
def audit(o, root):
    seen, todo = set(), [root]
    while todo:
        n = todo.pop()
        if n in seen or n not in o: continue
        seen.add(n); todo += re.findall(r'call [^@\n]*@([\w.]+)\(', o[n])
    text = '\n'.join(o[n] for n in seen); count = lambda r: len(re.findall(r, text))
    cmp = [l for l in text.splitlines() if 'call' in l and '@air.sample_compare_depth_2d' in l]
    lod = [re.search(r'zeroinitializer, i1 (true|false)', l)[1] for l in cmp]
    return dict(functions=len(seen), air_lines=sum(o[n].count('\n')+1 for n in seen),
                derivatives=count(r'call [^@\n]*@air\.(?:dfdx|dfdy|fwidth)'), depth_compares=len(cmp),
                implicit_level=lod.count('false'), discards=count(r'call [^@\n]*@air\.discard'))
a, b = funcs(sys.argv[1], 'base'), funcs(sys.argv[2], 'cand')
r = dict(resolve_base=audit(a,'x2_resolve60'), resolve_r1=audit(b,'x2_resolve60_r1'), store_base=audit(a,'x2_store60'), F=audit(a,'facade_fs'))
assert r['resolve_base']['derivatives'] == 1 and r['resolve_base']['implicit_level'] == 4
assert r['resolve_r1']['derivatives'] == 0 and r['resolve_r1']['implicit_level'] == 0 and r['resolve_r1']['depth_compares'] == 4
assert r['store_base']['derivatives'] == 3
(H/'air.json').write_text(json.dumps(r, indent=1)+'\n'); print(json.dumps(r, indent=1))
