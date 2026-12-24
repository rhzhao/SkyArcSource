"""Small symbolic check for the straight-line MSL subset used in the F1 cut.

Feed real A1 and candidate source. Resolve only branch conditions, aliases and
calls to the selected helpers. Check the ordered FP expression tree and
sampler inputs, without evaluating the shading math or assuming GPU rounding.
This is not an MSL compiler. Unhandled syntax or a missing local aborts.
"""
import operator
import re

from patch import _function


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
        while self.take('.'):
            term = ('.' + self.get(), term)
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
            if self.tokens[self.i] in ('float', 'bool', 'metal::float2', 'metal::float3', 'metal::float4'):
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
    params = re.sub('<[^>]+>', '', args.split('(\n', 1)[1])
    return tuple(x.split()[-1] for x in params.split(',')), Reader(body).parse()


def member(x, field):
    return ('.' + field, x)


PAINT = member('s_22', 'paint')
RAW = member(PAINT, 'w')
NY = member('n_27', 'y')
VIEW = member(member('g', 'origin'), 'w')
_OPS = {'+': operator.add, '-': operator.sub, '*': operator.mul, '/': operator.truediv,
        'metal::abs': abs, 'metal::rint': round, 'sat': lambda x: min(1, max(0, x)),
        'architectural_surface': lambda tag: tag == 3.5}


class Flow:
    def __init__(self, text, variant):
        names = ['metal::float3 ' + name for name in
                 ('district_paving', 'wall_finish', 'kovik_surface', 'land_radiance', 'ground_radiance')]
        names.append('inline F1Surface f1_forward')
        if variant:
            names.extend('inline metal::float3 f1_' + name for name in
                         ('illumination', 'bond', 'brick', 'paving', 'roof', 'kovik'))
        self.functions = {name.split()[-1]: parts(text, name) for name in names}
        landscape = _function(text, 'metal::float4 landscape')
        tail = landscape[landscape.index('    if (landing_1) {\n        float _e3030'):]
        self.tail = Reader('{\n' + tail).parse()

    def known(self, val):
        if isinstance(val, (float, bool)):
            return val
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
        if op in self.functions:
            params, body = self.functions[op]
            if len(params) != len(args):
                raise ValueError(('arity', op, params))
            self.calls.append(op)
            return self.run(body, dict(zip(params, args)))
        call = (op, *args)
        if op in ('noise', 'noise3_', 'bed', 'street_contact', 'window_sky', 'facade_glass', 'fog', 'tonemap'):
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
                env[name] = ('set.' + field, env[name], value) if field else value
            else:
                return self.value(stmt[1], env)

    def shade(self, raw, mirror, ny, distance, rt, wet, no_sun):
        self.constants = {
            RAW: raw, VIEW: float(mirror), NY: ny, 'dist_16': distance,
            member('n_27', 'x'): 0.1 if ny < 0.5 else 0.6,
            member('n_27', 'z'): 0.6 if ny < 0.5 else 0.1,
            member('s_22', 'part'): 3.5,
            member(member('g', 'optics'), 'x'): rt,
            member(member('g', 'climate'), 'x'): wet,
            ('no_direct_sun', 'g'): no_sun,
            ('period_has', 'PERIOD_LIT_WATER', 'g'): False,
        }
        self.calls, self.samples = [], []
        params, body = self.functions['f1_forward']
        env = {k: k for k in params}
        env['c_23'] = member(PAINT, 'xyz')
        constructor, value, complete = self.run(body, env)
        if constructor != 'F1Surface':
            raise ValueError('wrong exit')
        if not complete:
            assert value[0] == 'metal::float4' and value[2] == 0.0
            env.update(c_23=value[1], landing_1=False, base_5=False, jet_1=1.0, contact_1=1.0)
            value = self.run(self.tail, env)
        return value, self.samples

