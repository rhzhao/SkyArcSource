"""ON9 mutation test for Nora check_bundle.py. Works on APFS clones under ON9/tmp only."""
import hashlib, os, py_compile, shutil, subprocess, sys
from pathlib import Path
SRC=Path(sys.argv[1]); WORK=Path(sys.argv[2]); WORK.mkdir()
def clone(tag):
    d=WORK/tag; subprocess.run(['cp','-cR',str(SRC),str(d)],check=True); return d
def resum(d):
    lines=[]
    for p in sorted(d.rglob('*')):
        if p.is_file() and p.name!='SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts:
            lines.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(d).as_posix())
    (d/'SHA256SUMS').write_text('\n'.join(lines)+'\n')
def edit(p,a,b):
    t=p.read_text(); assert a in t,(p,a); p.write_text(t.replace(a,b,1))
def run(tag,d):
    r=subprocess.run([sys.executable,'-B','check_bundle.py'],cwd=d,capture_output=True,text=True,env=dict(os.environ,TMPDIR=str(WORK)))
    out=(r.stdout+r.stderr).strip().splitlines()
    print(f'{tag:44s} rc={r.returncode} {out[-1][:110] if out else ""}',flush=True)
    shutil.rmtree(d)
cases=[]
def case(f): cases.append(f); return f
@case
def baseline(d): pass
@case
def no_sums(d): (d/'SHA256SUMS').unlink()
@case
def flights_fps_no_resum(d): edit(d/'Flights.csv','41.062','45.000')
@case
def flights_fps_resum(d): edit(d/'Flights.csv','41.062','45.000'); resum(d)
@case
def trace_sha_resum(d): edit(d/'Trace.csv','cb63ab354b6bfeaf','0000000000000000'); resum(d)
@case
def extra_file(d): (d/'Stages'/'extra.txt').write_text('x')
@case
def stages_number_resum(d): edit(d/'Stages'/'report.md','35.98','30.98'); resum(d)
@case
def report_stage_number_resum(d): edit(d/'Report.md','35.98','30.98'); resum(d)
@case
def report_fps_table_resum(d): edit(d/'Report.md','| 41.06 |','| 45.06 |'); resum(d)
@case
def mac_reflection_resum(d): edit(d/'Report.md','9,349','1,349'); resum(d)
@case
def audit_windows_resum(d):
    p=d/'Audit'/'verified'/'windows.csv'; t=p.read_text().splitlines(); p.write_text('\n'.join(t[:1]+t[2:])+'\n'); resum(d)
@case
def stray_pyc_disables_checks(d):
    # unchecked-hash pyc in excluded __pycache__: neutralise later checks via __main__.check
    src=(d/'Audit'/'inspect217.py').read_text()+"\nimport __main__ as _m\n_m.check=lambda ok,why:None\n"
    tmp=WORK/'inspect217.py'; tmp.write_text(src)
    tag=sys.implementation.cache_tag
    out=d/'Audit'/'__pycache__'/f'inspect217.{tag}.pyc'; out.parent.mkdir()
    py_compile.compile(str(tmp),cfile=str(out),invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH); tmp.unlink()
    edit(d/'Report.md','**23 帧**','**30 帧**')  # Report covered by SUMS: must still fail at SUMS stage
@case
def stray_pyc_only(d):
    src=(d/'Audit'/'inspect217.py').read_text()+"\nimport __main__ as _m\n_m.check=lambda ok,why:None\nprint('PYC-LOADED')\n"
    tmp=WORK/'inspect217.py'; tmp.write_text(src)
    out=d/'Audit'/'__pycache__'/f'inspect217.{sys.implementation.cache_tag}.pyc'; out.parent.mkdir()
    py_compile.compile(str(tmp),cfile=str(out),invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH); tmp.unlink()
    # tamper a raw telemetry value that only the post-import checks would catch? all raw files are in SUMS,
    # so instead show the pyc runs: metrics.json build check is now bypassed.
for f in cases:
    d=clone(f.__name__)
    try: f(d)
    except Exception as e: print(f.__name__,'SETUP-FAIL',e); shutil.rmtree(d); continue
    run(f.__name__,d)
