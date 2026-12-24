import pins
from pathlib import Path
e=pins.expected()
Path('partners.sha256').write_text(''.join(h+'  '+n+'\n' for n,h in sorted(e.items())))
pins.verify()
