"""Optional, standalone JF6-R1-01 draft. Never called by the main transform."""
from hashlib import sha256
import importlib.util
from pathlib import Path

DECL = 'constant uint f6AirProfile [[function_constant(0)]];\n'
# Zero (also undefined/unrecognised) keeps the original per-fragment dispatch.
# The other three values are *draw certificates*, not session indices.
SELECT = """    const uint f6Role = metal::is_function_constant_defined(f6AirProfile) ? f6AirProfile : 0u;
    const bool f6Jet07 = f6Role == 1u;
    const bool f6Jet49 = f6Role == 2u;
    const bool f6Jet = f6Jet07 || f6Jet49;
    const bool f6Quad = f6Role == 3u;
"""


def transform(src: str, mode='off') -> str:
    if mode == 'off':
        return src
    if mode not in ('on', 'split') or 'function_constant' in src or 'f6_air_fs(' in src:
        raise ValueError('profile requires its own unspecialized A library')
    spec = importlib.util.spec_from_file_location('f6_scope', Path(__file__).resolve().parents[1]/'patch.py')
    scope = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scope)
    if sha256(src.encode()).hexdigest() in scope.FROZEN:
        return src
    data, _ = scope.validate(src)
    air = data['air_fs']
    # Exact A body, no R2 arithmetic rewrite. Do not remove either discard,
    # any input resource, or change the articulated vertex function.
    edits = (
        ('    if (s_2.part >= 20.0) {',
         SELECT + '    if (f6Quad || (!f6Jet && s_2.part >= 20.0)) {'),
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
