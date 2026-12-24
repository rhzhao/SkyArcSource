"""Optional, standalone JF6-R1-01 draft. Never called by the main transform."""
from hashlib import sha256
import importlib.util
import re
from pathlib import Path

# Only a dedicated library may contain this required constant. No missing-value
# operation and no default-function lookup: explicit 0 is the split control.
DECL = """constant uint f6AirProfile [[function_constant(0)]];
constant bool f6Jet07 = f6AirProfile == 1u;
constant bool f6Jet49 = f6AirProfile == 2u;
constant bool f6Jet = f6Jet07 || f6Jet49;
constant bool f6Quad = f6AirProfile == 3u;
"""


def _scope():
    spec = importlib.util.spec_from_file_location('f6_scope', Path(__file__).resolve().parents[1]/'patch.py')
    scope = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scope)
    return scope


def apply(root: Path):
    return _scope().assemble(root, transform)


def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    if mode not in ('on', 'split'):
        raise ValueError('profile requires its own unspecialized A library')
    scope = _scope()
    if sha256(src.encode()).hexdigest() in scope.FROZEN:
        return src
    code = scope._mask(src)
    if re.search(r'\b(?:f6AirProfile|f6Jet07|f6Jet49|f6Jet|f6Quad)\b|'
                 r'\bfunction_constant\s*\(', code):
        raise ValueError('specialized library collision')
    data, _ = scope.validate(src)
    air = data['air_fs']
    # Exact A body, no R2 arithmetic rewrite. Do not remove either discard,
    # any input resource, or change the articulated vertex function.
    edits = (
        ('    if (s_2.part >= 20.0) {',
         '    if (f6Quad || (!f6Jet && s_2.part >= 20.0)) {'),
        ('bool glass_5 = s_2.part == 2.0;', 'bool glass_5 = !f6Jet && (s_2.part == 2.0);'),
        ('if ((x_8 > 3.8) && (s_2.occlusion.x < 0.5))',
         'if (!f6Jet49 && (x_8 > 3.8) && (s_2.occlusion.x < 0.5))'),
        ('bool panel = (s_2.part == 0.0)', 'bool panel = !f6Jet49 && (s_2.part == 0.0)'),
        ('bool painted49_ = ((_e235 < -5.0)', 'bool painted49_ = !f6Jet07 && ((_e235 < -5.0)'),
        ('bool aft = (s_2.part == 9.0) || (s_2.part == 14.0);',
         'bool aft = !f6Jet && ((s_2.part == 9.0) || (s_2.part == 14.0));'),
        ('if ((s_2.part == 9.0) && ((s_2.paint.w == 9.0)',
         'if (!f6Jet && (s_2.part == 9.0) && ((s_2.paint.w == 9.0)'),
    )
    for old, new in edits:
        if air.count(old) != 1:
            raise ValueError('profile anchor drift: ' + old)
        air = air.replace(old, new)
    if air.count('metal::discard_fragment();') != 2 or src.count(data['air_fs']) != 1:
        raise ValueError('invalid air_fs')
    # Split and on share *one* library. The host supplies 0 versus a proven
    # profile when specializing air_fs. No other entry reads the constant.
    return src.replace(data['air_fs'], DECL + air)
