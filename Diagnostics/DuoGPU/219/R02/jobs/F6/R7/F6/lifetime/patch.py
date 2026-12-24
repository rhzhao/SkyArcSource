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


# JF6-R2-02. Keep the original sky, RT query, light sources and arithmetic.
# End the query scope before creating the local metal material values.
ANCHORS = {
    'noise': '39d05c6125664070f7017d726bcfa7466fc320c9112fc609e54b6aed78027d77',
    'skyBase': 'b61434052b7ece75cdbfdfa5255815f7f5cd39fc76ead120bc6ec30ac1a241fc',
    'city_ray': 'a1ba3a5fb71feae29855e5d18ff46227eed8009c08a0c2fa85477dab0b6f569b',
    'night_air_reflection': '6c537f8ed2f86d3f5a022bed188d92c41cdf7cb57078c5f9f364586043218658',
    'deck_light': '4352189fcf098748d356e94b05f90fef2a1a37170946a60171700207ea4f8676',
}


def _defer(base, src):
    body = base.block(src, 'f6_deck_fs')
    # The five display exits and the physical material's brush derivative
    # remain in place. Only independent read-only material work moves.
    def span(a,b):
        i = body.index('    '+a)
        return body[i:body.index('    '+b, i)]
    half = span('metal::float4 _e14 =','if (((id_8')
    surface = span('metal::float2 _e273 =','bool _e323 =')
    direct = span('if (!(_e323))','float _e337 =')
    coat = span('float lacquer =','env_1 = _e344;')
    tail = '    metal::float3 _e473 = env_1;'
    moved = half + surface + direct + coat
    if (moved.count('noise(')!=2 or moved.count('deck_light(')!=1 or
            any(t in moved for t in ('fwidth(', 'return ', 'skyBase(', 'city_ray(', 'night_air_reflection('))):
        raise ValueError('material schedule drift')
    reordered = body
    for part in (half, surface, direct, coat):
        if not part or reordered.count(part)!=1:
            raise ValueError('ambiguous deck anchor')
        reordered = reordered.replace(part,'',1)
    start = reordered.index('    metal::float3 environment_1 =')
    end = reordered.index(tail,start)
    rt = reordered[start:end]
    if rt.count('city_ray(')!=1 or rt.count('night_air_reflection(')!=1 or rt.count('skyBase(')!=1:
        raise ValueError('RT schedule drift')
    scope = '    {\n' + ''.join('    '+line for line in rt.splitlines(True)) + '    }\n'
    return src.replace(body, reordered[:start]+scope+moved+reordered[end:], 1)


def transform(src: str, mode='on') -> str:
    return _shared().run(src, mode, 'deck', _defer, ANCHORS)
