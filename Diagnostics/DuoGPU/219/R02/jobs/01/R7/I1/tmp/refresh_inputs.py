from pathlib import Path
from hashlib import sha256
import sys
p=Path('inputs.sha256')
names=[Path(line.split('  ',1)[1]) for line in p.read_text().splitlines()]
change={Path(x).resolve() for x in sys.argv[1:]}
changed={name for name,line in zip(names,p.read_text().splitlines()) if sha256(name.read_bytes()).hexdigest()!=line.split('  ',1)[0]}
assert change==changed, changed
p.write_text(''.join(sha256(name.read_bytes()).hexdigest()+'  '+str(name)+'\n' for name in names))
