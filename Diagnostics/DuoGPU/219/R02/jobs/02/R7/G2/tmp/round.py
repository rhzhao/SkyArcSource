from pathlib import Path
from hashlib import sha256
import csv, difflib, subprocess, shutil, sys
p=Path(sys.argv[1])
def sha(f):
    return sha256(f.read_bytes()).hexdigest()
for old,new in [('gc3.json','gc3.json'),('fingerprints.json','receiver_hashes.json')]:
    assert (p.parent/'G1'/old).read_bytes()==Path(new).read_bytes()
d=(p.parent/'G1/decode.py').read_text()
h=Path('hit_pair.py').read_text()
for start, end in [('GROUPS = {','COUNTS = ('),('def check(ok, msg):','def summarize(')]:
    assert d[d.index(start):d.index(end)].rstrip() in h
gp=(p.parent/'G1/patch.py').read_text()
assert all(s in gp for s in ['gp.bits |= 1u << 16u; gp.winner = 2u;', 'gp.bits |= 1u << 17u;', 'gp.winner = 3u;'])
print('PASS frozen R6 G1 D/E/C registries, GROUPS + classify text and event markers 16,17,winner=3')
entries=list(csv.reader(Path('impact.csv').read_text().splitlines()))
assert len(entries)==36 and all(len(r)==12 for r in entries)
print('PASS impact 35 x 12')
def sources(root):
    return {f.relative_to(root) for f in root.rglob('*') if f.is_file() and 'tmp' not in f.relative_to(root).parts and (f.suffix in ('.py','.sh','.metal','.rs','.json') or f.name in ['replay.diff','G1-pair.diff']) and f.name!='vectors.json'}
before,after=sources(p),sources(Path())
out=Path('tmp/roundtrip')
out.mkdir()
for f in sorted(before):
    (out/f).parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p/f,out/f)
delta=''
for f in sorted(before|after):
    old,new=p/f,f
    if f in before and f in after and sha(new)==sha(old):
        print('UNCHANGED',f,sha(f))
        continue
    print('DELTA',f,sha(f) if f in after else 'withdrawn')
    delta+=''.join(difflib.unified_diff(old.read_text().splitlines(True) if f in before else [],new.read_text().splitlines(True) if f in after else [],'a/'+str(f) if f in before else '/dev/null','b/'+str(f) if f in after else '/dev/null'))
Path('minimal.diff').write_text(delta)
subprocess.run(['patch','-s','-E','-p1'],cwd=out,input=delta,text=True,check=True)
assert sources(out)==after,(sources(out)^after)
assert all((out/f).read_bytes()==f.read_bytes() for f in after)
print('PASS R6 -> R7',len(after),'sources all matched, no secondary comparator')
for opts,name in [([], 'bounds.log'),(['--vectors'],'vectors.json'),(['--against-r6'],'parent_cases.log')]:
    assert subprocess.check_output([sys.executable,'-B','bounds_cases.py',*opts],cwd=out)==Path(name).read_bytes()
    print('PASS identical',name,sha(Path(name)))
