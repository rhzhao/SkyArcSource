"""Shared fixture writer. Offline tests. Mutated copies live only in jobs/C2/tmp. Source takes are read-only."""
import csv, io, json, tempfile, zlib
from pathlib import Path
import upload as u
HERE = Path(__file__).resolve().parent
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
SRC = O / 'runs/six2-1-F/data'

def make(root, name, edit=None, crc=True, meta=None):
    d = root / name / 'data'; d.mkdir(parents=True)
    m = json.loads((SRC / 'nora219.json').read_text())
    t = {f: list(csv.DictReader(io.StringIO((SRC / f).read_text()))) for f in u.FILES}
    if edit: edit(t)
    for f, rows in t.items():
        s = io.StringIO(newline=''); w = csv.DictWriter(s, rows[0].keys(), lineterminator='\n'); w.writeheader(); w.writerows(rows)
        b = s.getvalue().encode(); (d / f).write_bytes(b)
        if crc: m['files_crc32'][f] = f'{zlib.crc32(b):08x}'
    m['rows'] = len(t['nora.csv']); m['run'] = name; m.update(meta or {})
    (d / 'nora219.json').write_text(json.dumps(m)); return d

