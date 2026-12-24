"""ON7: symlink mirror of Nora bundle + mutations; never writes to the bundle."""
import os, shutil, subprocess, sys, csv, io
from pathlib import Path
N=Path('/Volumes/SkyArcStorage/Deliveries/Sprint217/Nora'); T=Path(sys.argv[1])
def mirror(dst):
    if dst.exists(): shutil.rmtree(dst)
    for root,dirs,files in os.walk(N):
        r=Path(root); d=dst/r.relative_to(N); d.mkdir(parents=True,exist_ok=True)
        for f in files:
            if f=='check_bundle.py' or f.endswith('.py'): shutil.copy2(r/f,d/f)  # scripts copied (resolve() on __file__)
            else: os.symlink(r/f,d/f)
def real(p):  # replace symlink by private copy
    t=os.readlink(p); os.unlink(p); shutil.copy2(t,p)
def run(dst):
    p=subprocess.run([sys.executable,'-B',str(dst/'check_bundle.py')],capture_output=True,text=True,cwd=str(T))
    return p.returncode,(p.stdout+p.stderr).strip().splitlines()[-1]
cases={}
def case(name,fn):
    dst=T/('m_'+name); mirror(dst); fn(dst); cases[name]=run(dst); shutil.rmtree(dst)
case('baseline',lambda d:None)
def flights(d):
    p=d/'Flights.csv'; real(p); s=p.read_text().replace(',29,6.17721,',',30,6.17721,').replace('41.062','45.000'); p.write_text(s)
case('Flights_csv_fps_worst_edited',flights)
def trace(d):
    p=d/'Trace.csv'; real(p); s=p.read_text(); s=s.replace('cb63ab35','00000000'); p.write_text(s)
case('Trace_sha_corrupted',trace)
def report(d):
    p=d/'Report.md'; real(p); p.write_text(p.read_text().replace('**23 帧**','**30 帧**'))
case('Report_number_edited',report)
case('Mac_dir_removed',lambda d:shutil.rmtree(d/'Mac'))
case('Stages_dir_removed',lambda d:shutil.rmtree(d/'Stages'))
def win(d):
    p=d/'Audit/verified/windows.csv'; os.unlink(p); p.write_text('bogus\n')
case('Audit_windows_bogus',win)
def runjson(d):
    p=d/'Dusk/Flight1/run.json'; real(p); s=p.read_text(); p.write_text(s.replace('"217"','"216"',1))
case('Dusk_Flight1_run_json_build_edit',runjson)
for k,v in cases.items(): print(f'{k}\trc={v[0]}\t{v[1]}')
