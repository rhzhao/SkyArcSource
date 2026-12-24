"""Reads the objects fix/run.sh left behind and prints the vector arithmetic at the end of facade_glass. Compiles and runs nothing."""
import hashlib, re, subprocess
from pathlib import Path
O = Path(__file__).resolve().parent.parent / 'fix/tmp/cpu'
for lib in ('daylight', 'clear_dusk'):
    for u in ('Ffma', 'x-fma'):
        p = O / f'{lib}_{u}.o'; t = subprocess.run(['xcrun', 'objdump', '-d', '--no-show-raw-insn', '--demangle', str(p)], capture_output=True, text=True, check=True).stdout
        body = re.search(r'<[FX]::facade_glass\(.*?>:\n(.*?)(?:\n\n|\Z)', t, re.S)[1]; ops = [re.sub(r'\s+', ' ', m[1]) for m in re.finditer(r'(?m)^\s*[0-9a-f]+:\s+(\S+\.4s.*?)\s*$', body)]
        print(f'{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}'); print('   ', ' | '.join(ops[-9:]))
