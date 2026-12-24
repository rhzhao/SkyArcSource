import os,sys,importlib.util,json
from pathlib import Path
h=Path(os.environ['H'])
src=h/'input'
root=h/'work'/'solar'
def mod(p):
    s=importlib.util.spec_from_file_location('m2p',p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    return m
m=mod(src/'M2/patch.py')
opt=dict(src=src,work=h/'work',d=h)
if 'verify' not in sys.argv:
    errors=m.preflight(root,**opt)
    if errors:print(errors);sys.exit(1)
    if 'check' in sys.argv:sys.exit()
    print(m.assemble(root,**opt))
print(m.verify(root).keys())
