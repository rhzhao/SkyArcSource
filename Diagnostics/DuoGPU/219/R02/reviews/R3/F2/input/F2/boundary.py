"""CPU arithmetic probes. Round each elementary operation to binary32.
These are not predictions of Metal fast-math, texture filtering or pixel values.
"""
from itertools import product
from math import floor
from struct import pack, unpack


def f(x):
    return unpack("=f", pack("=f", x))[0]


def bits(x):
    return unpack("=I", pack("=f", x))[0]


def adjacent(x):
    return tuple(unpack("=f", pack("=I", bits(x) + i))[0] for i in (-1, 0, 1))


def mul(a, b):
    return f(f(a) * f(b))


def add(a, b):
    return f(f(a) + f(b))


def sub(a, b):
    return f(f(a) - f(b))


def div(a, b):
    return f(f(a) / f(b))


def smooth(a, b, x):
    t = max(0., min(1., div(sub(x,a), sub(b,a))))
    return mul(mul(t,t), sub(3.,mul(2.,t)))


def mask(k, fp, u, y):
    # u is the already projected tangent coordinate. Model the coverage
    # arithmetic only. The dot and the footprint are compared as source.
    w = ((.355,.313),(.332,.31),(.211,.246),(.286,.32),(.401,.362))[k-1]
    pitch = (4.25,3.19) if k == 3 else (2.45,3.63)
    band = []
    for v, scale, width in zip((u,y),pitch,w):
        cell = div(v,scale)
        pane = abs(sub(sub(cell, floor(cell)),.5))
        aa = min(f(.45), max(f(.005),div(mul(.55,fp),scale)))
        band.append(sub(1., smooth(sub(width,aa),add(width,aa),pane)))
    fade = smooth(.75,3.8,fp)
    front = mul(*band)
    mean = mul(mul(*w),4.)
    return add(front,mul(sub(mean,front),fade))


def gate_samples(z):
    # Check the predicates themselves before running the scalar model. An
    # accidental >=, != 2, altered tag computation or abs change must fail.
    for expr in (
        "float k_6 = metal::rint(a_8.w);",
        "if (((k_6 >= 1.0) && (k_6 <= 5.0)) && (metal::abs(n_12.y) < 0.58)) {",
        "if ((a_8.w - k_6) > 0.3125) {",
        "float _e622 = g.optics.x;",
        "if (((_e622 > 0.5) && (mask_1 > 0.025)) && (k_6 != 3.0)) {",
        "float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_1);",
    ):
        assert z.count(expr) == 1, expr

    def fires(tag, normal, optics, value):
        k = round(f(tag))
        return (1 <= k <= 5 and abs(f(normal)) < f(.58)
                and not (sub(tag,k) > f(.3125)) and f(optics) > f(.5)
                and f(value) > f(.025) and k != 3)

    for k in range(6):
        low, tie, high = adjacent(k+.5)
        assert [round(x) for x in (low,tie,high)] == [k,k+(k%2),k+1]
        # The new k can be one above the label, so a negative delta is valid.
        for x, expected in zip((low,tie,high), (k,k+k%2,k+1)):
            assert fires(x,0.,1.,1.) == (1 <= expected <= 5 and expected != 3 and x < expected)
    tests = calls = 0
    for k,i,j,h,q,sign in product(range(1,6),range(3),range(3),range(3),range(3),(-1,1)):
        result = fires(adjacent(k+.3125)[i],sign*adjacent(.58)[q],
                       adjacent(.5)[j],adjacent(.025)[h])
        assert result == (q == 0 and i < 2 and j == 2 and h == 2 and k != 3)
        tests += 1
        calls += int(result)
    samples = 0
    edges = []
    for k in range(1,6):
        x,y = (4.25,3.19) if k == 3 else (2.45,3.63)
        for fp, u in product((.01,.15,*adjacent(.75),1.4,*adjacent(3.8),5.0),
                             (0., -x, -.5*x, .11*x, .32*x, .5*x, x, 2*x)):
            value = mask(k,fp,u,y*.5)
            assert 0 <= value <= 1
            assert fires(k,0.,1.,value) == (k != 3 and value > f(.025))
            samples += 1
        # Bracket the continuous mask threshold with adjacent *input* values.
        lo,hi = bits(.00001),bits(.5*x)
        while hi-lo > 1:
            mid = (hi+lo)//2
            if mask(k,.15,unpack("=f",pack("=I",mid))[0],y*.5) > f(.025):
                hi = mid
            else:
                lo = mid
        pair = [mask(k,.15,unpack("=f",pack("=I",i))[0],y*.5) for i in (lo,hi)]
        assert pair[0] <= f(.025) < pair[1]
        assert [fires(k,0.,1.,v) for v in pair] == [False,k != 3]
        edges.append([bits(v) for v in pair])
    return dict(strict_cases=tests, film_calls=calls, rint_cases=18,
                coverage_cases=samples, mask_brackets_u32=edges)


def affine_counterexample():
    # Exact dyadic example search. Multiplication + addition in Python double
    # is exact for these bounded binary32 terms before the one final rounding.
    for a,b,t in product((.035,.065,.12,.25),(.085,.55,.73,.91),(.42,.69,.955)):
        a,b,t = map(f,(a,b,t))
        original = add(a,mul(sub(b,a),t))
        rewritten = f(t*b + mul(a,sub(1.,t)))
        if original != rewritten:
            return dict(a=a,b=b,t=t, mix_bits=bits(original),affine_bits=bits(rewritten))
    raise AssertionError("missing counterexample")


def lobby(a):
    assert "float lobby = (((1.0 - metal::smoothstep(25.0, 38.0, p_42.y)) * mask_1) * near_2) * _e727;" in a
    cases = 0
    for y,coverage,near,noise in product((38.,adjacent(38.)[2],40.,100.,1.e6,3.4028234e38),
                                            (0.,.025,.5,1.),(0.,.25,1.),(0.,.0625,.8125,1.)):
        result = mul(mul(mul(sub(1.,smooth(25.,38.,y)),coverage),near),noise)
        assert bits(result) == 0
        cases += 1
    return {"positive_zero_cases":cases,"shader_shortcut":False}


def probe():
    # Exercise both sides of the exact gate and nontrivial weights. No RT simulation.
    cases = early = partial = 0
    for optics,mirror,distance,weight in product(adjacent(.5),adjacent(.5),
                adjacent(2350.)+adjacent(3200.)+(2700.,),(0.,.25,.99,1.)):
        cases += 1
        active = not ((optics < .5 or mirror > .5) or distance >= 3200.)
        factor = mul(weight,sub(1.,smooth(2350.,3200.,distance)))
        background,hit = f(.12),f(.68)
        def mix(x,y,w):
            return add(x,mul(sub(y,x),w))
        old = background if not active else mix(background,hit,factor)
        record = (hit,factor,True) if active else (0.,0.,False)
        new = mix(background,*record[:2]) if record[2] else background
        assert bits(old)==bits(new)
        if not active:
            early += 1
        if active and 0. < factor < 1. and bits(old) != bits(hit):
            partial += 1
    assert early and partial
    return dict(cases=cases,gate_returns=early,must_keep_background_examples=partial)
