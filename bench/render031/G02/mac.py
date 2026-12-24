"""Desktop budget, primary winners. No block skips or alternate materials."""
import os,sys,subprocess
from pathlib import Path
K=Path(os.environ['K']);sys.path.insert(0,str(K))
from SS07.desktop import use
import spatial31
root=Path(os.environ['D']);r=root/sys.argv[1];assert r.parent==root and r.name.startswith('glassDesk')and not r.exists()
subprocess.run(['cp','-cR',str(root/'glass4'),str(r)],check=True)
use(r)
spatial31.apply(r)
