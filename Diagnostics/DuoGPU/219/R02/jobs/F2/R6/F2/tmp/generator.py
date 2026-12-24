from pathlib import Path
import os
p=Path('patch.py')
s=p.read_text().replace("F2 R5","F2 R6")
s=s.replace('        "b3300a8f0614dba463daf955b247e7c93c931691a42acd7fbc404ac640f36ad4",  # M1 in-memory chain\n','')
s=s.replace('def _build(src, mode, variant, *, m1_chain=False):','def _build(src, mode, variant):').replace('if not m1_chain and variant','if variant')
i=s.index('        direct += _between(a,"    float _e226 = fbm(",')
j=s.index('        entry += a[a.index(',i)
s=s[:i]+'''        # Preserve the active mask of every direct-light comparison and
        # the original noise/visibility chain before any paint-dependent exit.
        direct += _between(a,"    c_23 = s_22.paint.xyz;", "    if (s_22.part == 7.0)")
        entry += direct + "".join(l[32:] for l in arm.splitlines(True))
''' +s[j:]
p.write_text(s)
p=Path("verify.py")
s=p.read_text().replace('import m1_entry\nimport m1_fog\n','')
s=s.replace('    adapter=m1_entry if v=="entry" else m1_fog\n','').replace('        assert adapter.transform(a[lib],mode)==z[lib]\n','')
i=s.index('    # Only the M1 pre-policy')
j=s.index('    for lib,expected in (("daylight"',i)
s=s[:i]+s[j:]
p.write_text(s)
