from patch import *
from pathlib import Path
import re
for name in B:
    path=Path(__file__).resolve().parents[2]/'proof/M03stable'/(name+'.metal')
    s=path.read_text()
    out=apply(s)
    for bad in (out,s+' ',s+ANCHOR):
        try: apply(bad)
        except ValueError: pass
        else: raise AssertionError()
    rev=out.replace(HEIGHT,'')
    for old,new in EDITS:
        assert rev.count(new)==1
        rev=rev.replace(new,old)
    assert rev==s
    for line in HEIGHT.splitlines():
        if re.match('    (metal::float[24]|float [uv]_)',line): assert line in s
        if '= h09_packet(' in line: assert line.split('h09_')[1] in s
        if 'return metal::dot(' in line: assert line[11:-1] in s
    for token in ('g.sun.w','g.climate.x','g.atmosphere.x','scene_ray(','.sample(','metal::dfdx','metal::dfdy'):
        assert out.count(token)==s.count(token)
    print(path,B[name],sha256(out.encode()).hexdigest(),'ok')
