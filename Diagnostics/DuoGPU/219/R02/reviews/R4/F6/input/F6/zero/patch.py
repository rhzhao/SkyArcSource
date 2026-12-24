from pathlib import Path
import importlib.util


def _shared():
    path = Path(__file__).resolve().parents[1] / 'trial.py'
    spec = importlib.util.spec_from_file_location('f6_trials', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply(root: Path):
    return _shared().main_module().assemble(root, transform)


# JF6-R2-01. Both noise calls sample level 0 and only feed the cloud
# emission term. Keep the multiply and final add even at exactly zero.
ANCHORS = {
    'noise': '39d05c6125664070f7017d726bcfa7466fc320c9112fc609e54b6aed78027d77',
    'marine_drift': '5ca7552639c03ccbc62fa6806dbed050bd742d1f269f93f3d6f1e972388eec57',
    'sat': '86deeae18f831ddfc1ffdc704fb18f4be86f1a76f5a58379d1a516362cbe88ec',
}


def _gate(base, src):
    for name, r, drift, distant in (('air_fs','r_15','drift_1','distant_1'),
                                    ('skin_fs','r_24','drift_4','distant_2')):
        body = base.block(src, 'f6_'+name)
        weight = f'    float _e703 = sat({r}.y * 12.0);'
        start = body.index('    metal::float2 _e677 = marine_drift(g);')
        end = body.index(weight, start)
        work = body[start:end]
        if (work.count('noise(') != 2 or work.count(distant) != 1 or
                work.count(drift) != 3 or 'fwidth(' in work or
                body.count(distant) != 2 or body.count(weight) != 1):
            raise ValueError('cloud weight drift')
        work = work.replace('float '+distant+' = ',distant+' = ')
        gated = (weight + f'\n    float {distant} = 0.0;\n'
                 + '    if (_e703 != 0.0) {\n'
                 + ''.join('    '+line for line in work.splitlines(True))
                 + '    }')
        src = src.replace(body, body[:start] + gated + body[end+len(weight):], 1)
    return src


def transform(src: str, mode='on') -> str:
    return _shared().run(src, mode, 'cloud', _gate, ANCHORS)
