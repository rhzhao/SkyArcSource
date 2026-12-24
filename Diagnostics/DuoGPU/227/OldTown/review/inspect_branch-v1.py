"""Inspect the reachable code from the rescheduled material helper, not just the call site."""
import re,sys,json
from pathlib import Path
def audit(s):
    calls={}
    for x in re.finditer(r'(?m)^(?:inline )?([\w:]+) (\w+)\(\n',s):
        name=x.group(2)
        assert name not in calls,name
        body=s[x.end():].split('\n}',1)[0].split(') {',1)[-1]
        calls[name]=body
    seen=set();work=['f1_forward'];samplers=[]
    while work:
        k=work.pop()
        if k in seen:continue
        seen.add(k)
        v=calls[k]
        if re.search(r'\b(?:dfdx|dfdy|fwidth|sample_compare|gather)\s*\(',v): raise ValueError(k+' derivative')
        for row in v.splitlines():
            if '.sample(' in row:
                if row.count('.sample(')!=1 or not row.rstrip().endswith(', metal::level(0.0));'):raise ValueError(k+' implicit texture')
                samplers.append(k)
        work.extend(f for f in re.findall(r'(?<![:.])\b(\w+)\(',v) if f in calls)
    assert len(calls)>110 and len(seen)>14 and len(samplers)>2 and {'facade_glass','kovik_surface','wall_finish','district_paving'}<=seen
    return sorted(seen),sorted(samplers)
if __name__=='__main__':
    root=Path(sys.argv[1])
    checks={}
    for name in sorted(root.glob('*.metal')):
        s=name.read_text()
        seen,taps=audit(s)
        for altered in [s.replace(', metal::level(0.0));',');'),s.replace('inline F1Surface f1_forward(','inline F1Surface f1_forward(').replace('    metal::float3 finish = {};','    metal::float3 finish = metal::dfdx(c_23);')]:
            try:audit(altered)
            except ValueError:continue
            raise AssertionError('missed mutation')
        print(name,len(seen),len(taps),'negative controls 2/2')
        checks[name.stem]=dict(helpers=seen,samplers=taps)
    (root/'branch.json').write_text(json.dumps(checks,indent=2))
