"""Small symbolic check for the straight-line MSL subset used in the F1 cut.

Feed real A1 and candidate source. Resolve only branch conditions, aliases and
calls to the selected helpers. Check the ordered FP expression tree and
sampler inputs, without evaluating the shading math or assuming GPU rounding.
This is not an MSL compiler. Unhandled syntax or a missing local aborts.
"""
import math
import operator
import textwrap
import re

from patch import _function, _START
# Independent original 218 boundary for the reference interpreter.
_END = "                                } else {\n                                    float _e2577 = n_27.y;"


_PR = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4,
       "+": 5, "-": 5, "*": 6, "/": 6}
_TOK = re.compile(r"(?:metal::)?[a-zA-Z_]\w*|\d+(?:\.\d+)?f?|==|!=|>=|<=|&&|\|\||[^\s]")


class Reader:
    def __init__(self, s):
        self.tokens = _TOK.findall(re.sub(r'//[^\n]*', '', s))
        self.i = 0

    def take(self, token):
        if self.i < len(self.tokens) and self.tokens[self.i] == token:
            self.i += 1
            return True
        return False

    def get(self):
        self.i += 1
        return self.tokens[self.i - 1]

    def need(self, token):
        if not self.take(token):
            raise ValueError((token, self.tokens[self.i-5:self.i+8]))

    def expr(self, low=0):
        key = self.get()
        if key == '(':
            term = self.expr()
            self.need(')')
        elif key in ('!', '-'):
            term = ('unary' + key, self.expr(7))
        elif key == '{':
            self.need('}')
            term = ('empty',)
        elif key[0].isdigit():
            term = float(key.rstrip('f'))
        elif key in ('true', 'false'):
            term = key == 'true'
        elif self.tokens[self.i] in ('(', '{'):
            end = ')' if self.get() == '(' else '}'
            args = []
            if not self.take(end):
                args.append(self.expr())
                while self.take(','):
                    args.append(self.expr())
                self.need(end)
            term = (key, *args)
        else:
            term = key
        while True:
            if self.take('.'):
                term = ('.' + self.get(), term)
            elif self.take('['):
                term = ('index', term, self.expr())
                self.need(']')
            else:
                break
        while self.i < len(self.tokens) and _PR.get(self.tokens[self.i], -1) >= low:
            op = self.get()
            term = (op, term, self.expr(_PR[op] + 1))
        if low == 0 and self.take('?'):
            left = self.expr()
            self.need(':')
            return ('select', term, left, self.expr())
        return term

    def statement(self):
        if self.take('if'):
            self.need('(')
            test = self.expr()
            self.need(')')
            then = self.block()
            other = []
            if self.take('else'):
                other = self.block() if self.tokens[self.i] == '{' else [self.statement()]
            return ('if', test, then, other)
        if self.take('return'):
            result = ('return', self.expr())
        else:
            self.take('const')
            if self.tokens[self.i] in ('float', 'bool', 'metal::float2', 'metal::float3', 'metal::float4', 'CityHit', 'F1Surface'):
                self.get()
            name = self.get()
            swizzle = self.get() if self.take('.') else None
            self.need('=')
            result = ('set', name, swizzle, self.expr())
        self.need(';')
        return result

    def block(self):
        self.need('{')
        out = []
        while not self.take('}'):
            if self.tokens[self.i] == '{':
                out.extend(self.block())
            else:
                out.append(self.statement())
        return out

    def parse(self):
        result = self.block()
        if self.i != len(self.tokens):
            raise ValueError(self.tokens[self.i:])
        return result


def parts(source, signature):
    func = _function(source, signature)
    args, body = func.split('\n) ', 1)
    params = re.sub('<[^>]+>', '', args.partition('(\n')[2])
    return tuple(x.split()[-1] for x in params.split(',') if x.strip()), Reader(body).parse()


def member(x, field):
    return ('.' + field, x)


PAINT = member('s_22', 'paint')
RAW = member(PAINT, 'w')
NY = member('n_27', 'y')
VIEW = member(member('g', 'origin'), 'w')
_OPS = {'+': operator.add, '-': operator.sub, '*': operator.mul, '/': operator.truediv,
        'metal::abs': abs, 'metal::rint': lambda a: round(a) if math.isfinite(a) else a, 'unary-': operator.neg, 'unary!': operator.not_, 'sat': lambda x: min(1, max(0, x)),
        'architectural_surface': lambda tag: tag == 3.5}


class Flow:
    def known(self, val):
        if isinstance(val, (float, bool)):
            return val
        if isinstance(val, tuple) and val[0] in ('flight_sun','crown_sun','district_shadow','town_sun'):
            return 0.0 if self.blocked else 0.86
        if val in self.constants:
            return self.constants[val]
        if isinstance(val, tuple) and val[0] in _OPS:
            return _OPS[val[0]](*(self.known(arg) for arg in val[1:]))
        raise ValueError('unmodelled condition ' + str(val)[:140])

    def test(self, t, env):
        if isinstance(t, tuple) and t[0] == '&&':
            return self.test(t[1], env) and self.test(t[2], env)
        if isinstance(t, tuple) and t[0] == '||':
            return self.test(t[1], env) or self.test(t[2], env)
        if isinstance(t, tuple) and t[0] in ('==', '!=', '<=', '>=', '>', '<'):
            a, b = [self.known(self.value(x, env)) for x in t[1:]]
            return {'==': a == b, '!=': a != b, '<=': a <= b, '>=': a >= b, '>': a > b, '<': a < b}[t[0]]
        return bool(self.known(self.value(t, env)))

    def value(self, t, env):
        if isinstance(t, str):
            return t if t == 'PERIOD_LIT_WATER' else env[t]
        if not isinstance(t, tuple):
            return t
        op = t[0]
        if op == 'select':
            return self.value(t[2] if self.test(t[1], env) else t[3], env)
        if op in ('&&', '||', '==', '!=', '<=', '>=', '>', '<'):
            return self.test(t, env)
        args = tuple(self.value(x, env) for x in t[1:])
        if op in ('.complete','.color') and args[0][0] == 'F1Surface':
            return args[0][2 if op == '.complete' else 1]
        if op == '.xyz' and args[0][0] == 'metal::float4' and len(args[0]) == 3 and args[0][2] == 0.:
            return args[0][1]
        if op == 'f1_town_sun':
            # Independently round-tripped to the shadow-only half in verify.py.
            op, args = 'town_sun', (*args[:4], 'surfaceColors', *args[4:])
        if op in self.functions:
            params, body = self.functions[op]
            if len(params) != len(args):
                raise ValueError(('arity', op, params))
            self.calls.append(op)
            return self.run(body, dict(zip(params, args)))
        call = (op, *args)
        if op in ('district_normal', 'metal::fwidth', 'flight_sun', 'crown_sun',
                  'district_shadow', 'town_sun', 'building_eclipse', 'fbm', 'sun_visibility',
                  'water_radiance', 'lamp_irradiance', 'room_light', 'sky_from', 'noise', 'noise3_', 'bed', 'street_contact', 'window_sky', 'facade_glass', 'fog', 'tonemap'):
            self.samples.append(call)
        return call

    def run(self, body, env):
        for stmt in body:
            if stmt[0] == 'if':
                result = self.run(stmt[2] if self.test(stmt[1], env) else stmt[3], env)
                if result is not None:
                    return result
            elif stmt[0] == 'set':
                _, name, field, expr = stmt
                value = self.value(expr, env)
                if name == 'ray_11':
                    self.constants[member(value, 'y')] = 0.4
                if name == '_e308' and isinstance(value,tuple) and value[0] == 'city_ray':
                    self.constants[member(value, 'd')] = self.window_distance
                    self.constants[member(member(value, 'face'), 'y')] = 0.1
                    self.constants[member(member(value, 'color'), 'w')] = 1.
                if name == 'd_11':
                    self.constants[value] = self.window_distance
                if name == 'mask_1':
                    self.constants[value] = self.mask
                if name == 'p_72':
                    self.constants[member(value, 'z')] = 6400.0
                    self.constants[member(value, 'y')] = 27.0
                if name == 'runway_q' or name == 'q_23':
                    self.constants[member(value,'x')] = 0.0 if self.airport else 1500.0
                    self.constants[member(value,'y')] = 0.0
                env[name] = ('set.' + field, env[name], value) if field else value
            else:
                return self.value(stmt[1], env)

    def __init__(self, text, kind):
        """Execute the actual derivative/light prologue. Only prune the seven
        geometry branches whose tags cannot be 3.5 in A and split.
        """
        self.kind = kind
        names = ['metal::float3 ' + n for n in
                 ('district_paving', 'wall_finish', 'kovik_surface', 'land_radiance',
                  'ground_radiance', 'night_scene')]
        names.extend(('bool at_night','bool no_direct_sun'))
        if 'f1_at_night(' in text:
            raise ValueError('non-native time function')
        if kind in ('split', 'on'):
            names.append('inline F1Surface f1_forward')
        elif kind == 'page':
            names.append('metal::float3 f1_forward')
            names.append('metal::float3 f1_core_paving')
            if 'metal::float3 f1_page_night(' in text:
                names.append('metal::float3 f1_page_night')
        self.functions = {sig.split()[-1]: parts(text, sig) for sig in names}
        label = {'a': 'landscape', 'split': 'f1_landscape',
                 'on': 'f1_landscape', 'page': 'f1_opaque_core'}[kind]
        sig = ('inline ' if kind in ('split', 'on') else '') + 'metal::float4 ' + label
        func = _function(text, sig)
        if kind in ('a','split','on') and _START in func:
            prefix = func.split('    if (s_22.part == 7.0) {', 1)[0]
            cut = func.split(_START)[1].split(_END)[0]
            tail = func[func.index('    if (landing_1) {\n        float _e3030'):]
            assert all(x in func for x in ('if (s_22.part < 0.5)', 'if (s_22.part >= 90.0)',
                                          *('if (s_22.part == %d.0)' % n for n in (88,87,86,85))))
            func = prefix + textwrap.indent(textwrap.dedent(cut), '    ') + tail
        self.params, self.main = parts('\n' + func + '\n', sig)

    def shade(self, raw, mirror=False, normal=(.1, .2, .6), distance=740.,
              rt=1., wet=0., no_sun=False, night=False, flip=False, water=False,
              mask=.4, airport=False, blocked=False, gain=.24, override=None):
        self.mask, self.airport, self.blocked = mask, airport, blocked
        self.window_distance = distance
        n = ('district_normal', member('s_22', 'n'), member('s_22', 'local'), True, 'g')
        d = ('metal::length', ('-', member('s_22','p'), member(member('g','eye'),'xyz')))
        self.constants = {
            RAW: raw, member(member(PAINT,'xyz'),'z'): 8.5, VIEW: float(mirror), d: distance,
            member('s_22', 'part'): 3.5,
            member(member('g', 'optics'), 'x'): rt,
            member(member('g', 'climate'), 'x'): wet,
            member(member('g', 'sun'), 'w'): 0. if no_sun or night else gain,
            ('sunset', 'g'): no_sun and not night,
            ('period_has', 'PERIOD_LIT_WATER', 'g'): water,
            ('metal::dot', n, member('s_22', 'local')): 1. if flip else -1.,
        }
        if override is not None:
            strength, sunset = override
            self.constants[member(member('g','sun'),'w')] = strength
            self.constants[('sunset','g')] = sunset
        for nn, sign in ((n, 1.), (('unary-', n), -1.)):
            for field, v in zip('xyz', normal):
                self.constants[member(nn, field)] = sign * v
            self.constants[('metal::dot', nn, member(member('g','sun'), 'xyz'))] = sign
        self.calls, self.samples = [], []
        result = self.run(self.main, {k: k for k in self.params})
        return result, self.samples
