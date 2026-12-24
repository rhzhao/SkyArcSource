"""CPU only. Runs x2.metal's own entry text through the round-1 shim, then judges the files with check.py,
then breaks the files on purpose to show check.py notices. Takes a few seconds."""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent; os.environ['TMPDIR'] = str(H/'tmp'); py = [sys.executable, '-B']
subprocess.run(py+[str(H/'make_fixture.py')], check=True, stdout=subprocess.DEVNULL)
t = (H/'x2.metal').read_text(); t = t[t.index('struct X2Params'):]
t = re.sub(r'\s*\[\[[^\]]*\]\]', '', t); t = re.sub(r'^(fragment|vertex) ', 'inline ', t, flags=re.M)
t = re.sub(r'const device ', 'const ', t).replace('constant ', 'const '); t = re.sub(r'\b(float|int|uint)([234])\(', r'mk\1\2(', t).replace('mkuint4(0u)', 'uint4{0,0,0,0}').replace('mkuint4(', 'x2u4(')
(H/'tmp/x2_cpu.inc').write_text('inline uint4 x2u4(uint a,uint b,uint c,uint d){return {a,b,c,d};}\n'+t)
subprocess.run(['clang++','-std=c++20','-O2','-ffp-contract=off','-Wall','-Wno-unused-function','-Wno-format','-Wno-missing-braces',str(H/'cpu/run.cpp'),'-o',str(H/'tmp/run')], check=True)
base = Path(tempfile.mkdtemp(prefix='self-', dir=H/'tmp')); good = base/'good'; good.mkdir()
subprocess.run([str(H/'tmp/run'),str(H/'fixture'),str(good),str(H/'x2.metal')], check=True)
def judge(d, out=None): return subprocess.run(py+[str(H/'check.py'),str(d)]+(['--json',str(out)] if out else []), capture_output=True, text=True)
g = judge(good, H/'cpu-check.json'); print(g.stdout or g.stderr)
def poke(name, at, val=99):
    def f(d):
        p = next(d.glob(f'*-{name}.raw')); b = bytearray(p.read_bytes()); b[at] ^= val; p.write_bytes(b)
    return f
mid = 4*(80*128+64)
def swap(d): shutil.copy(next(d.glob('*-later_f.raw')), next(d.glob('*-bad_stale60.raw')))
def cut(d): p = next(d.glob('*-x60.raw')); p.write_bytes(p.read_bytes()[:-4])
def status(d): (d/'status.txt').write_text('stopped: x60: code 10 (memoryless limit)\n')
def other_input(d): p = d/'platform.csv'; p.write_text(re.sub('vertices_fnv,.', 'vertices_fnv,z', p.read_text()))
cases = [('one x60 pixel',poke('x60',mid),1),('one attribute bit',poke('words_x60',4*mid+8,1),1),('later draw',poke('later_x60',mid),1),('mistake not caught',swap,1),
         ('F unstable',poke('f_again',mid),2),('short file',cut,2),('memoryless error',status,2),('wrong fixture',other_input,2)]
bad = 0
for n, f, want in cases:
    d = base/n.replace(' ','-'); shutil.copytree(good, d); f(d); got = judge(d).returncode; bad += got != want; print('OK' if got == want else 'WRONG', n, 'exit', got)
# timing reader, on made-up numbers written only under tmp: f = 100+2n, x60 = 130+1n must give ratio 2
d = base/'timing-made-up'; shutil.copytree(good, d); p = d/'platform.csv'; p.write_text(p.read_text().replace('mode,check','mode,time'))
(d/'pictures.csv').write_text('loops,arm,different_from_f_px,different_from_first_cell_px\n')
(d/'timing.csv').write_text('sequence,loops,round,arm,gpu_us\n'+''.join(f'0,{n},{k},{a},{b+c*n+(900 if k==0 else 0)}\n' for n in (0,16,64) for k in range(4) for a,b,c in (('f',100,2),('x60',130,1)) for _ in (0,1)))
q = json.loads(judge(d).stdout); good_time = q['us_per_loop']['ratio'] == 2 and q['timing_us']['0']['x60']['minus_f_median'] == 30 and q['timing_us']['64']['x60']['rounds_faster_than_f'] == 3
bad += not good_time; print('OK' if good_time else 'WRONG', 'timing reader')
# main.rs and x2.metal must name the same functions, and attachment formats must match the structs
rs = (H/'main.rs').read_text(); ms = (H/'x2.metal').read_text()
have = set(re.findall(r'^(?:fragment|vertex) \w+ (\w+)\(', ms, re.M)); used = set(re.findall(r'"(x2_\w+)"', rs))
names = used <= have; print('OK' if names else 'WRONG', 'entry names', len(used), 'used, unused:', sorted(have-used), sorted(used-have)); bad += not names
sys.exit(1 if bad or g.returncode else 0)
