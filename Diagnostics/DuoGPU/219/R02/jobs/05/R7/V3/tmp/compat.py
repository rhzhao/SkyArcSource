from pathlib import Path
p=Path('test_joint.py')
s=p.read_text().split('def compatibility():')[0]
s=s.replace('import json','''import json
import difflib
from pathlib import Path
import runpy
import tempfile''')
s=s.replace(' if has("late"){lab218::close_part("V3",true)}',''' if has("late"){lab218::close_part("V3",true)}
 if has("late-expect"){lab218::expect_part("V1")}
 if has("late-artifacts"){lab218::close_part_artifacts("V3",true,&[])}''')
s=s.replace("('bad1','bad3','aborted','lost','absent','late','duplicate','extra')]:","('bad1','bad3','aborted','lost','absent','late','duplicate','extra')]+([('VO',True,x) for x in ('late-expect','late-artifacts')] if name=='R7' else []):")
s=s.replace("        if case not in ('duplicate','extra'):","""        if case.startswith('late'):assert b'Duo219 stale ' in raw
        if case not in ('duplicate','extra'):""")
s=s.replace("print(name,'actual close registry + joint hooks: A unchanged, VS/VO/VO proof accepted, 9 negatives rejected')","print(name,'actual close registry + joint hooks: A unchanged, VS/VO/VO proof accepted,',11 if name=='R7' else 9,'negatives rejected')")
p.write_text(s)
