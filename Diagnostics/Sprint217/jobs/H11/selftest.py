from hashlib import sha256
from pathlib import Path
import re
import struct
from patch import apply, BASE, START, END

root = Path(__file__).resolve().parents[2] / 'proof/M03stable'
def simplify(body):
    # Inline only aliases of immutable inputs and pure operations.
    result = []
    aliases = {}
    for line in body.splitlines():
        for name, expr in aliases.items():
            line = re.sub(r'\b' + name + r'\b', lambda _:expr, line)
        found = re.fullmatch(r'\s*(?:const )?(?:float|metal::float[34]) (\w+) = (.+);', line)
        if found and found[1] in {'_e106','_e110','_e113','_e136','_e139','_e191','beam','h11_sun','h11_cos','h11_beam'}:
            expr = found[2]
            aliases[found[1]] = '(' + expr + ')' if expr=='incidence * visibility_2' else expr
            continue
        result.append(line)
    return result

def reject(src):
    try:
        apply(src)
    except ValueError:
        return
    raise AssertionError()
out={}
for name, digest in BASE.items():
    path = root/(name+'.metal')
    src = path.read_text()
    assert sha256(src.encode()).hexdigest() == digest
    new = out[name] = apply(src)
    reject(new)
    reject(src+' ')
    a,b = src.index(START), src.index(END)
    c = new.index(END)
    assert new[:a]==src[:a] and new[c:]==src[b:]
    assert simplify(src[a:b])==simplify(new[a:c])
    for key in ['g.sun.w','g.climate.x','g.atmosphere.x','tracer.intersect(','bed(','metal::smoothstep(','metal::mix(','metal::pow(','metal::normalize(','half','fma(','dfdx(','dfdy(','fwidth(']:
        assert src.count(key)==new.count(key)
    for key in ['sunColor(g)','sat(metal::dot(n_3,','incidence * visibility_2']:
        assert src[a:b].count(key)==2 and new[a:c].count(key)==1
    print(path,digest,'->',sha256(new.encode()).hexdigest(), 'OK')
assert out['clear_dusk']==out['daylight'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
assert len(set(out.values()))==5
print("clear specialization OK")

def f(x,fmt='f'):
    return struct.unpack(fmt,struct.pack(fmt,x))[0]
def h(x):
    return f(f(x),'e')
for label,x,op,t in [('bounce range',1549.7,'<',1550.),('bounce normal',0.90005,'<',0.9),('wet range',849.8,'<',850.),('wet up',0.57999,'>',0.58),('wet climate',1.0001,'>',1.)]:
    pred = (lambda y:y<f(t)) if op=='<' else (lambda y:y>f(t))
    print(label,f(x),h(x),op,f(t),pred(f(x)),pred(h(x)))
    assert pred(f(x))!=pred(h(x))
# A vertical, back-facing architectural surface in shadow on the ground.
# day=.24, visibility=0, up=0, dist=500 and bed=y=2. Blue channel.
sky=f(f(0.196)+f(f(f(.271)-f(.196))*f(.24)))
fill=f(sky*f(.66))
bounce=f(f(f(.146)*fill)*f(.29))
print('shadowed wall blue bounce before tint',bounce,'half cast and restore',h(bounce))
assert bounce>0 and bounce!=h(bounce)
