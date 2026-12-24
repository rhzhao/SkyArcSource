"""Small symbolic check for the straight-line MSL subset used in the F1 cut.

Feed real A1 and candidate source. Resolve only branch conditions, aliases and
calls to the selected helpers. Check the ordered FP expression tree and
sampler inputs, without evaluating the shading math or assuming GPU rounding.
This is not an MSL compiler. Unhandled syntax or a missing local aborts.
"""
import struct
import math
import operator
import textwrap
import re

from patch import _function, _START, _END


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


# Stable return IDs in the frozen 3.5 arm. Record executed predicates separately
# from the output tree. A change in predicate count is not a change in shading.
EXIT = dict(zip(('_e2250','_e2276','_e2300','_e2334','_e2350','_e2368','_e2405','_e2524','_e2572'),
                ('51','52','47/53','49','kovik','glass','wall','metal','water/window')))
GUARDS = {('&&',('>=',RAW,47.),('<=',RAW,53.)): 'raw-range',
          ('>=','material_1',32.): 'rounded-range'}


def exit_id(expr):
    if isinstance(expr,tuple) and expr[0]=='F1Surface':
        expr=expr[1]
    return EXIT.get(expr) if isinstance(expr,str) else None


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
                end = stmt[2][-1] if stmt[2] else None
                label = exit_id(end[1]) if end and end[0]=='return' else GUARDS.get(stmt[1])
                if label:
                    self.visits.append(label)
                result = self.run(stmt[2] if self.test(stmt[1], env) else stmt[3], env)
                if result is not None:
                    return result
            elif stmt[0] == 'set':
                _, name, field, expr = stmt
                value = self.value(expr, env)
                if name == 'material_1':
                    self.visits.append('rint')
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
                selected = exit_id(stmt[1])
                if selected:
                    self.leaf = selected
                return self.value(stmt[1], env)

    def __init__(self, text, kind):
        """Execute the actual derivative/light prologue. Only prune the seven
        geometry branches whose tags cannot be 3.5 in A and split.
        """
        self.kind = kind
        names = ['metal::float3 ' + n for n in
                 ('district_paving', 'wall_finish', 'kovik_surface', 'land_radiance',
                  'ground_radiance', 'night_scene')]
        names.append('bool at_night')
        if kind == 'forward':
            names.append('inline F1Surface f1_forward')
        self.functions = {sig.split()[-1]: parts(text, sig) for sig in names}
        sig = 'metal::float4 landscape' if kind == 'a' else 'inline metal::float4 f1_landscape'
        func = _function(text, sig)
        if kind in ('a','clone','forward'):
            prefix = func.split('    if (s_22.part == 7.0) {', 1)[0]
            cut = func.split(_START)[1].split(_END)[0]
            tail = func[func.index('    if (landing_1) {\n        float _e3030'):]
            assert all(x in func for x in ('if (s_22.part < 0.5)', 'if (s_22.part >= 90.0)',
                                          *('if (s_22.part == %d.0)' % n for n in (88,87,86,85))))
            func = prefix + textwrap.indent(textwrap.dedent(cut), '    ') + tail
        self.params, self.main = parts('\n' + func + '\n', sig)

    def shade(self, raw, mirror=False, normal=(.1, .2, .6), distance=740.,
              rt=1., wet=0., no_sun=False, night=False, flip=False, water=False,
              mask=.4, airport=False, blocked=False, gain=.24):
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
            ('no_direct_sun', 'g'): no_sun or night,
            ('sunset', 'g'): no_sun and not night,
            ('period_has', 'PERIOD_LIT_WATER', 'g'): water,
            ('metal::dot', n, member('s_22', 'local')): 1. if flip else -1.,
        }
        for nn, sign in ((n, 1.), (('unary-', n), -1.)):
            for field, v in zip('xyz', normal):
                self.constants[member(nn, field)] = sign * v
            self.constants[('metal::dot', nn, member(member('g','sun'), 'xyz'))] = sign
        self.leaf, self.visits = 'tail', []
        self.calls, self.samples = [], []
        result = self.run(self.main, {k: k for k in self.params})
        if 'night_scene' in self.calls:
            self.leaf = 'night'
        return result, self.samples


def around(x):
    bits, = struct.unpack('<I', struct.pack('<f', x))
    return [struct.unpack('<f', struct.pack('<I', bits + d))[0] for d in (-1, 0, 1)]



def cases(lib):
    if lib in ('night','nocturnal'):
        for k in range(69):
            yield dict(raw=float(k), night=True, mirror=bool(k%2), airport=k in (46,48))
        return
    for k in range(-128,128):
        yield dict(raw=float(k), mirror=bool(k%2), rt=float(k%2))
    for raw in (-0.,float('inf'),float('-inf'),float('nan')):
        yield dict(raw=raw)
    for k in range(1,69):
        for point in (k-0.5,float(k)):
            for raw in around(point):
                yield dict(raw=raw,rt=1.,wet=2.,flip=True)
    for raw in around(53.9)+around(60.1):
        yield dict(raw=raw,normal=(0.,-1.,0.),flip=True)
    normals = [(0.,1.,0.),(0.,-1.,0.),(.6,.1,-.6),(-.6,-.1,.6),
               (.58,.71,.41),(.41,.85,.58),(.41,.85001,.58),(.7,-.58,.1)]
    for k in range(69):
        for i,n in enumerate(normals):
            yield dict(raw=float(k),normal=n,distance=(.01,180,619,620,849,850,1549,1550)[i],
                       mirror=i in (0,3),flip=i%2==0,wet=i%3,blocked=i==5,
                       airport=i==4,rt=1.,no_sun=(lib=='hardware' and i==2))
    for k in range(1,6):
        for alpha in (.02499,.025,.02501,.99):
            for frac in (0.,.3125,.375):
                yield dict(raw=k+frac,mask=alpha,rt=1.,normal=(.7,-.01,.7))
    if lib in ('hardware','daylight'):
        # Match the live full-sun gain as well as dusk. Mirrors use their
        # own inputs. Sweep both sides of tree/contact/shadow transitions.
        for k in (0, 6, 32, 33, 34, 35, 37, 38, 40, 45, 46, 47, 48, 53, 57, 59, 61, 64, 67):
            for i,d in enumerate((619.99, 620., 620.01, 2249.99, 2250., 2399.99, 2400., 2400.01, 3249.99, 3250., 3250.01)):
                yield dict(raw=float(k),gain=1.,rt=1.,distance=d,mirror=i%3==0,blocked=i%4==2)
    if lib == 'hardware':
        for water in (False,True):
            for no_sun in (False,True):
                yield dict(raw=31.,rt=1.,water=water,no_sun=no_sun)
        for k in range(69):
            for airport in (False, True):
                yield dict(raw=float(k),night=True,airport=airport,normal=(0.,.15,1.))


