"""Run authored static and CPU fixtures only. Emit a log on stdout, never run the app."""
from pathlib import Path
import os
import re
import subprocess
import sys
from proof import verify_manifest
from selfcheck import HERE, BIN, check


def main():
    check(HERE==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/01/R8/I1'),
          'wrong offline root')
    tmp=HERE/'tmp'
    tmp.mkdir(exist_ok=True)
    check(tmp.resolve()==tmp,'linked fixture output')
    os.chdir(HERE)
    os.environ.update(TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/'clang'),
                      PYTHONDONTWRITEBYTECODE='1')
    verify_manifest(Path('/'),HERE/'inputs.sha256')
    verify_manifest(HERE,HERE/'lean/runtime.sha256')
    subprocess.run([BIN/'rustfmt','--edition','2021','--check','meter.rs',
                    'lean/full/graphics/src/apple/meter.rs','lean/full/graphics/src/apple/meter/panel.rs',
                    'lean_cpu.rs','cpu_menu.rs','isolation_cases.rs'],check=True)
    for name in ('proof','selfcheck','cpu_export','isolation_check','menu_budget_proof','lean_cpu',
                 'v4_check','close_cpu','overlay_check','residency_check'):
        print('===',name+'.py','===',flush=True)
        result=subprocess.run([sys.executable,'-B',name+'.py'],text=True,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=re.sub(r'; finished in [0-9.]+s','',result.stdout)
        print(re.sub(r'Ran ([0-9]+) tests in [0-9.]+s',r'Ran \1 tests',log),end='',flush=True)
        result.check_returncode()
    verify_manifest(Path('/'),HERE/'inputs.sha256')
    print('R8 I1 offline OK. No app build, GPU, device, timing or performance claim.')


if __name__=='__main__':
    main()
