"""Two intentional CPU mutations. Require an actual differential mismatch."""
from pathlib import Path
import subprocess
import check

def run():
    originals={n:(check.BASE/'A1'/(n+'.metal')).read_text() for n in check.LIBS}
    for trial,before,after in [('zero','if (_e703 != 0.0)','if (_e703 > 0.0001)'),
                               ('lifetime','city_ray(origin_1, environment_1, 620.0',
                                'city_ray(origin_1, environment_1, 619.0')]:
        outputs={n:(check.HERE/trial/'libraries/on'/(n+'.metal')).read_text() for n in check.LIBS}
        assert before in outputs['hardware']
        outputs['hardware']=outputs['hardware'].replace(before,after,1)
        try:
            check.cpu(originals,outputs,'off',trial)
        except subprocess.CalledProcessError as exc:
            # Never accept an adaptation/compiler failure as a mismatch.
            if exc.returncode!=1 or not Path(exc.cmd[0]).name.startswith('fixture-'):
                raise
            print('expected differential rejection:',trial,before,'->',after,flush=True)
        else:
            raise AssertionError('mutation escaped '+trial)
if __name__=='__main__':
    run()
