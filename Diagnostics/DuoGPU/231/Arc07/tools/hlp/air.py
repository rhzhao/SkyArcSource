from pathlib import Path
import subprocess as sp,os,re,hashlib,csv
R=Path(__file__).resolve().parent/'r1'
os.environ['TMPDIR']=str(R.parents[2]/'tmp')
with (R/'body.csv').open('x') as f:
 rows=csv.writer(f)
 rows.writerow(['lib','arm','body','digest','length','helper','rt_linecount','target'])
 for a in sorted(R.glob('*.air')):
    ll=sp.check_output(['xcrun','--sdk','iphoneos','metal-objdump','--disassemble',str(a)]).decode()
    a.with_suffix('.ll').write_text(ll)
    target=re.search('target triple = "([^"]+)"',ll).group(1)
    for name,body in re.findall(r'^define [^@\n]+@([^\(]+)(\([^\n]*\n[\s\S]*?^})',ll,re.M):
        if 'facade_fs' not in name and 'facade_glass' not in name and not re.search('is_helper|is.helper|helper.thread',body):continue
        u=re.sub(r'!\d+','!hash',body)
        rows.writerow([*a.stem.split('-'),name[:55],hashlib.sha256(u.encode()).hexdigest(),len(u),len(re.findall(r'(?:is_helper|is.helper|helper.thread)',body)),sum('ray_query' in ln for ln in body.splitlines()),target])
