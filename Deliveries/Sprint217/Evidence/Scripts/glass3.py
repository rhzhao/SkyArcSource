"""Separate single-key MA sky and FGL lazy tests from the all-on MA experiment."""
from run import D, ROOT
from pathlib import Path
import subprocess,sys,time
assert ROOT!=D
def submit(exe,spec):
    a=spec.split(":")
    folder=D/('run' if exe=='run' else 'nora')/'-'.join(a[:3]+a[4:] if exe=='run' else a)
    if not (folder/'ok').exists():
        subprocess.run([sys.executable,'-B',exe+'.py',spec],check=True)
for m in ['MixMAsky','MixFGLlazy']:
    submit('run',f'BBXvsX{m}:photo:1:27,20,21,28,06,07,13,14,49:glass3')
    if m=='MixMAsky':submit('run',f'BBXvsX{m}:photo:2:27,20,21,28,06,07,13,14,49:glass3')
for j,m in enumerate(['B','MixFGLlazy','MixMAsky','B','B','MixMAsky','MixFGLlazy','B']):
    submit('nora',f'{m}:1:1:stages:g3{j}')
for q in [1,2]:
    for j,m in enumerate(['BB','MixFGLlazy','MixMAsky','BB','MixMAsky','MixFGLlazy']):
        key='BBXvsX'+m if j<3 else m+'XvsXBB'
        submit('run',f'{key}:time:{q}:27,20,21,13,06,07:glass3{j}')
