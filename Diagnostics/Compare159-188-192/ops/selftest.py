import sys,os,subprocess
from pathlib import Path
root=Path(os.environ['D'])
def run(v,num,m,tag):
    quality={'native':2,'balanced':1}[m]
    dest=root/'raw'/str(v)/m/tag/'photos'
    if (dest/'valid.json').is_file():return
    assert not dest.exists()
    with (root/'logs'/f'{v}-{m}-{tag}.log').open('x') as f:
        subprocess.run([sys.executable,'-u',root/'ops/capture.py',str(v),str(num),f'{quality}-photos-{tag}'],check=True,stdout=f,stderr=subprocess.STDOUT)
if __name__=='__main__':
    for m in ['balanced','native']:run(int(sys.argv[1]),int(sys.argv[2]),m,'repeat')
