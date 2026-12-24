from pathlib import Path
import sys,os,json
from datetime import datetime
d=Path(os.environ["D"]);print(datetime.now().isoformat(timespec='seconds'))
for log in sorted((d/'logs').glob('*.log'),key=lambda p:p.stat().st_mtime)[-3:]:
 rows=log.read_text(errors='replace').splitlines()
 print(log.name,' '.join(rows[-1:])[:180])
