"""Check this frozen MSL subset, not arbitrary C++. See the per-file SHA gate."""
import re,sys,json
from pathlib import Path
def audit(s):
    calls={}
    s=re.sub(r'//[^\n]*|/\*.*?\*/','',s,flags=re.S)
    for x in re.finditer(r'(?m)^(?:inline\s+)?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{',s):
        name=x.group(1)
        if name in calls:raise ValueError('overload '+name)
        pos=x.end()
        depth=1
        while depth and pos<len(s):
            depth+=(s[pos]=='{')-(s[pos]=='}')
            pos+=1
        if depth:raise ValueError('truncated helper')
        calls[name]=s[x.end():pos-1]
    seen=set();work=['f1_forward'];samplers=[]
    while work:
        k=work.pop()
        if k in seen:continue
        seen.add(k)
        v=calls[k]
        if re.search(r'\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(',v):raise ValueError(k+' derivative')
        for row in v.splitlines():
            if re.search(r'\.\s*sample\s*\(',row):
                if row.count('.sample(')!=1 or not row.rstrip().endswith(', metal::level(0.0));'):raise ValueError(k+' implicit texture')
                samplers.append(k)
        work.extend(f for f in re.findall(r'(?<![:.])\b(\w+)\s*\(',v) if f in calls)
    assert len(calls)>110 and len(seen)>14 and len(samplers)>2 and {'facade_glass','kovik_surface','wall_finish','district_paving'}<=seen
    return sorted(seen),sorted(samplers)
if __name__=='__main__':
    root=Path(sys.argv[1])
    checks={}
    for name in sorted(root.glob('*.metal')):
        s=name.read_text()
        seen,taps=audit(s)
        site='    metal::float3 finish = {};'
        def inject(body):
            return s.replace(site,site+'\n    extra();')+'\ninline void extra() { '+body+'; }\n'
        tests=[s.replace(', metal::level(0.0));',');'),s.replace(site,'    metal::float3 finish = metal::dfdx(c_23);'),
               inject('tex.calculate_unclamped_lod(samp, uv)'),inject('float x=tex.sample(s, uv).x'),inject('quad_sum(1)')]
        for altered in tests:
            try:audit(altered)
            except ValueError:continue
            raise AssertionError('missed mutation')
        print(name,len(seen),len(taps),'negative controls 5/5')
        checks[name.stem]=dict(helpers=seen,samplers=taps,negatives=len(tests))
    (root/'branch-v2.json').write_text(json.dumps(checks,indent=2))
