import replay
from pathlib import Path
Path('from-r6.patch').write_bytes(replay.delta())
