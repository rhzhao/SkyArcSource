"""ON9: stray unchecked-hash pyc in excluded Audit/__pycache__ with Flights tamper + regenerated SUMS."""
import sys, py_compile, subprocess, os, shutil
from pathlib import Path
import mut_lib as L
L.SRC=Path(sys.argv[1]); L.WORK=Path(sys.argv[2]); L.WORK.mkdir()
for with_pyc in (False, True):
    d=L.clone(f'pyc{int(with_pyc)}')
    L.edit(d/'Flights.csv','41.062','45.000'); L.resum(d)
    if with_pyc:
        tmp=L.WORK/'inspect217.py'
        tmp.write_text((d/'Audit/inspect217.py').read_text()+"\nimport __main__ as _m\n_m.check=lambda ok,why:None\nprint('PYC-LOADED')\n")
        out=d/'Audit/__pycache__'/f'inspect217.{sys.implementation.cache_tag}.pyc'; out.parent.mkdir()
        py_compile.compile(str(tmp),cfile=str(out),invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH); tmp.unlink()
    r=subprocess.run([sys.executable,'-B','check_bundle.py'],cwd=d,capture_output=True,text=True)
    print(f'flights_resum pyc={with_pyc} rc={r.returncode}', ' | '.join((r.stdout+r.stderr).strip().splitlines()[-2:])[:200])
    shutil.rmtree(d)
