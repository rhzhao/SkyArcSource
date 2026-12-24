from pathlib import Path
p=Path("patch.py")
s=Path('tmp/initial_patch.py').read_text()
bad="""\"\"\"Quarantined R3 negative controls, CPU-only, no assembly or apply entry points.\"\"\"
from textwrap import indent
from patch import _guard, _scope, _line


"""+s[s.index("def _zero"):s.index("def _runway")]+s[s.index("def _city"):s.index("def _generate")]
Path("negative.py").write_text(bad)
a=s.index('    body = _guard(c, body, "_e1254"')
b=s.index('    ridge = ',a)
s=s[:a]+s[b:]
a=s.index('def _shore')
b=s.index('def _runway')
s=s[:a]+'''def _shore(c, body):
    # RG8Unorm is nonnegative. For both possible lake levels retain the
    # exact subtraction and a superset of the original spatial predicate.
    # Leave wetline, west-first selection, tide, gravel and beach mixing intact.
    test = """((p_72.y > -2.5) && (p_72.y < 2.48)) || ((p_72.y < 5.9) && (dist_16 < 740.0)) ||
        ((p_72.y > 690.0) && (p_72.y < 1292.0) &&
         ((((p_72.y - 738.0) > -1.0) && ((p_72.y - 738.0) < 6.8)) ||
          (((p_72.y - 1264.0) > -1.0) && ((p_72.y - 1264.0) < 6.8))))"""
    body = _guard(c, body, "_e1395", test)
    return _guard(c, body, "_e1536", "(1.0 - metal::smoothstep(0.08, 0.41, footprint_1)) != 0.0")


def _life(c, body):
    # Keep both consumers of the wear/grain samples. Delay the independent
    # contact query until after the last neighbourhood/park sample.
    street = _line(c, body, "metal::float3 _e1685")
    mask = _line(c, body, "float _e1692")
    return c._edit(c._edit(body, street+"\\n", ""), mask, street+"\\n"+mask)


'''+s[b:]
a=s.index('def _city')
b=s.index('def _generate')
s=s[:a]+'''def _city(c, src):
    # Turf remains independent. 246 > 205*1.19 and 174 > 145*1.19.
    # Only cull the joint zero domain outside a conservative park rectangle.
    city = c._func(src, "neighbourhood")
    head = "    metal::float2 edge_4 ="
    guard = """    if (((p_38.y <= 7.0) || (p_38.y >= 78.0)) &&
        ((metal::abs(p_38.x - 2390.0) > 246.0) || (metal::abs(p_38.z + 3220.0) > 174.0))) {
        return c_18;
    }
"""
    return c._edit(src, city, c._edit(city, head, guard+head))


'''+s[b:]
p.write_text(s)
p=Path('check.py')
s=p.read_text().replace('assert slopes.count("float "+ident+" =")==2','assert slopes.count("float "+ident+" =")==1')
p.write_text(s)
p=Path('terrain.cpp')
s=p.read_text().replace('    for(int k=1;k<8;k++)assert(less[k] && (k==3 || !more[k]));','''    for(int k=1;k<8;k++)if(k!=3)assert(less[k] && !more[k]);
#ifndef NEGATIVE
    assert(!less[3] && !more[3]);
#endif''')
s=s.replace('        for(float x:{550.f', '''        for(float x:{-246.f,246.f})for(float z:{-174.f,174.f}) {
            run(v3(2390.f+edge(x,i),edge(7.f,k),-3220.f+edge(z,j)),v3(0,1,0),399,.7f);++cityEdges;
            run(v3(edge(2390.f+x,i),edge(78.f,k),edge(-3220.f+z,j)),v3(0,1,0),399,.7f);++cityEdges;
        }
        for(float x:{550.f''')
p.write_text(s)
p=Path("cpu.py")
s=p.read_text().replace('        code=source(lib,glass).encode()', '''        negative_mode="--negative" in sys.argv
        if negative_mode:
            import negative
            from unittest.mock import patch as override
            assert not glass
            with override.multiple(patch, **{key:getattr(negative,key) for key in ("_zero","_life","_shore","_city")}):
                code=("#define NEGATIVE 1\\n"+source(lib,False)).encode()
        else:
            code=source(lib,glass).encode()''').replace('print(lib,"glass" if glass else "terrain",key', 'print(lib,"negative" if negative_mode else "glass" if glass else "terrain",key')
p.write_text(s)
