from pathlib import Path
import hashlib
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
ROOT=D/'bin'
T=Path('/Volumes/SkyArcStorage/Temp/Metal217')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
