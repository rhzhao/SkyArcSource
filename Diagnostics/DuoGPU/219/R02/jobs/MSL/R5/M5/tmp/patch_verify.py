from pathlib import Path
import ast,hashlib
for n in Path("tmp/selected.txt").read_text().splitlines():
 p=Path(n)
 if p.suffix==".py":
    ast.parse(p.read_bytes())
 assert p.read_bytes()==(Path("tmp/rebuilt")/p).read_bytes(),n
 print(n,hashlib.sha256(p.read_bytes()).hexdigest(),"OK")
