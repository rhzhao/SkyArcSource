from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()))
s=Path('check.py').read_text().replace("J.parent/'V1/patch.py'","D/'jobs/05/R2/V1/patch.py'").replace("J.parent / 'V1')","D/'jobs/05/R2/V1')")
exec(compile(s,'R2 V1 adapter, R3 everything else','exec'))
