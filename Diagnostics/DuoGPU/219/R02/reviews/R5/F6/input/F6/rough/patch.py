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


# JF6-R4-01. Keep all derivatives and the A1 roughness priority.
ANCHORS = {
    'noise': '39d05c6125664070f7017d726bcfa7466fc320c9112fc609e54b6aed78027d77',
}


def _gate(base, src):
    for name, uv, painted, glass, rubber in (
        ('air_fs','uv_30','painted49_','glass_5','rubber_1'),
        ('skin_fs','uv_39','painted49_1','glass_6','rubber_2'),
    ):
        body=base.block(src,'f6_'+name)
        pair=(f'    float _e435 = noise(metal::floor({uv}) * 0.41, noise_tex, repeat_samp);\n'
              f'    float _e443 = noise(metal::float2({uv}.x * 96.0, {uv}.y * 13.0), noise_tex, repeat_samp);')
        # Base.validate also pins the entire original body per time of day.
        if (body.count(pair)!=1 or body.count('_e435')!=4 or body.count('_e443')!=2
                or body.rindex('metal::fwidth(')>body.index(pair)
                or f'{painted} ? _e664 : ({glass} ? 0.143 : ({rubber} ? 0.812 :' not in body):
            raise ValueError('material noise consumer drift: '+name)
        # Glass excludes panel and silver by flat part. Rubber and paint
        # exclude both by the disjoint per-fragment tag windows.
        gated=('    float _e435 = 0.0;\n    float _e443 = 0.0;\n'
               f'    if (!({painted} || {glass} || {rubber})) {{\n'
               + pair.replace('    float _e','        _e')+'\n    }')
        src=src.replace(body,body.replace(pair,gated),1)
    return src


def transform(src: str, mode='on') -> str:
    return _shared().run(src, mode, 'rough', _gate, ANCHORS)
