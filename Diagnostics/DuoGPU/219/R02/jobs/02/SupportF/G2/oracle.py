"""Bounded CPU oracles over the real A/FS/F text. No MSL execution or renderer imports."""
import ast
import operator
import re
import struct
import textwrap
from functools import lru_cache
from patch import require, once


def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]


def bits(x):
    return struct.unpack('<I',struct.pack('<f',x))[0]


def adjacent(x, delta):
    # Only for positive, finite normal thresholds in these fixtures.
    require(x>0 and delta in (-1,0,1),'invalid adjacent threshold')
    return struct.unpack('<f',struct.pack('<I',bits(x)+delta))[0]


def hex32(x):
    return f'{bits(x):08x}'


def threshold_neighbors(values):
    return [adjacent(x,i) for x in values for i in (-1,0,1)]


def fn(s,name):
    pattern=r'(?m)^[^\n;{}=]+ '+re.escape(name)+r'\(\n'
    starts=list(re.finditer(pattern,s))
    require(len(starts)==1,'missing or duplicate '+name)
    start=starts[0].start()
    return s[start:s.index('\n}',start)+2]


def active_land(s):
    return fn(s,'f1_landscape' if 'inline F1Surface f1_forward(' in s else 'landscape')


def material(s):
    if 'inline F1Surface f1_forward(' in s:
        forward=fn(s,'f1_forward')
        part=forward.split('metal::float3 finish = {};\n',1)[1].split(
            '    return F1Surface { metal::float4(c_23, 0.0), false };',1)[0]
        require('return F1Surface { metal::float4(c_23, 0.0), false };' in forward,'lost incomplete exit')
        part=re.sub(r'return F1Surface \{ (_e\d+), true \};',r'return \1;',part)
    else:
        land=active_land(s)
        before='                                if (s_22.part == 3.5) {\n'
        after='                                } else {\n                                    float _e2577 = n_27.y;'
        require(land.count(before)==land.count(after)==1,'unexpected part 3.5')
        part=land.split(before,1)[1].split(after,1)[0]
    return textwrap.dedent(part)


# Restricted syntax only. No Python evaluation of shader text. Only comparison
# operands, boolean gates and abs(normal.y) with FP32-rounded constants.
OPS={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Gt:operator.gt,ast.GtE:operator.ge,
     ast.Lt:operator.lt,ast.LtE:operator.le}


@lru_cache(None)
def predicate(expr):
    def build(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            v=f32(n.value)
            return lambda env:v
        if isinstance(n,ast.Name) and n.id in ('w','material_1','ny','distance','closest','candidate','index'):
            return lambda env:env[n.id]
        if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in OPS:
            op=OPS[type(n.ops[0])]
            l,r=build(n.left),build(n.comparators[0])
            return lambda env:op(l(env),r(env))
        if isinstance(n,ast.BoolOp) and isinstance(n.op,(ast.And,ast.Or)):
            tests=[build(v) for v in n.values]
            combine=all if isinstance(n.op,ast.And) else any
            return lambda env:combine(t(env) for t in tests)
        raise ValueError('unsupported predicate '+expr)
    normal=expr.replace('s_22.paint.w','w').replace('metal::abs(_e2559)','ny')
    return build(ast.parse(normal.replace('&&',' and ').replace('||',' or '),mode='eval').body)


def blocks(text):
    # Only match top-level ifs. Nested shader code remains part of its leaf.
    return list(re.finditer(r'(?ms)^if \(([^\n]+)\) \{\n(.*?)^\}\n',text))


EXITS={'_e2250':'ripple51','_e2276':'spray52','_e2300':'emissive47/53','_e2334':'sky49',
       '_e2350':'kovik','_e2368':'glass','_e2405':'wall','_e2524':'metal','_e2572':'paving_complete'}


class Dispatch:
    """Interpret guards in emitted order. Compare leaf text separately."""
    def __init__(self,s):
        text=material(s)
        self.tests=[]
        self.leaves={}
        self.prelude=[]
        require(text.count('float material_1 = metal::rint(s_22.paint.w);')==1,'rint drift')
        def collect(chunk,parent=()):
            pos=0
            for match in blocks(chunk):
                prefix=chunk[pos:match.start()]
                if prefix:
                    self.prelude.append(prefix)
                pos=match.end()
                expr,body=match.groups()
                cond=parent+(predicate(expr),)
                returns=re.findall(r'return (_e\d+);',body)
                if len(returns)>1:
                    require(not parent and len(returns)==4,'unexpected dispatch nesting')
                    collect(textwrap.dedent(body),cond)
                    continue
                if returns:
                    name=EXITS[returns[0]]
                else:
                    require('street_contact(' in body,'unsupported non-returning arm')
                    name='contact'
                require(name not in self.leaves,'duplicate leaf')
                self.leaves[name]=textwrap.dedent(body)
                self.tests.append((cond,name))
            require(not chunk[pos:].strip(),'unexpected tail')
        collect(text)
        require(set(self.leaves)==set(EXITS.values())|{'contact'},'missing leaf')

    def __call__(self,w,ny):
        env={'w':f32(w),'ny':abs(f32(ny)),'material_1':float(round(f32(w)))}
        actions=[]
        for tests,name in self.tests:
            if all(t(env) for t in tests):
                actions.append(name)
                if name!='contact':
                    return tuple(actions)
        return tuple(actions+['albedo_to_ground'])


def check_structure(a,s):
    # Reconstitute the original helper boundary; do not exempt code merely
    # because it lives outside the moved part-3.5 branch.
    before='                                if (s_22.part == 3.5) {\n'
    after='                                } else {\n                                    float _e2577 = n_27.y;'
    orig=active_land(a)
    new=active_land(s)
    middle=orig.split(before,1)[1].split(after,1)[0]
    alt=new.split(before,1)[1].split(after,1)[0]
    require('if (valueF1.complete) { return valueF1.color; }' in alt and
            'c_23 = valueF1.color.xyz;' in alt and 'dist_16, footprint_1, light_5, vis_3, c_23,' in alt,
            'handoff drift')
    rebuilt=once(orig,'    metal::float3 finish = {};\n','')
    rebuilt=once(rebuilt,'metal::float4 landscape(', 'inline metal::float4 f1_landscape(')
    require(once(rebuilt,middle,alt)==new,'landscape prelude or tail drift')
    require(fn(a,'facade_fs')==once(fn(s,'facade_fs'),'= f1_landscape(', '= landscape('),'facade route')
    require('paint [[user(loc2), center_perspective]]' in s and
            'f_2.part = 3.5;' in fn(s,'facade_fs'),'interpolation or tag drift')
    for name in ('landscape','land_fs','mirror_land_fs','facade_clip_fs','district_normal','lamp_irradiance','night_scene',
                 'town_sun','sun_visibility','building_eclipse','ground_radiance','district_paving',
                 'facade_glass','city_reflection','scene_ray','city_query','reflectedHit','reliefHit','flying'):
        require(fn(a,name)==fn(s,name),'helper drift '+name)
    x,y=Dispatch(a),Dispatch(s)
    require(x.leaves==y.leaves and x.prelude==y.prelude,'leaf operation order drift')
    return x,y


def boundary_grid():
    # Include interior quarter tags, representable tie points and immediate neighbors.
    paint=sorted(set([-1.,0.]+threshold_neighbors([n/2 for n in range(1,135)]+[1.3125,53.9,60.1])+
                     [i+.25 for i in range(67)]+[i+.75 for i in range(67)]))
    ny=[-1.,0.,1.]+threshold_neighbors([.58])+[-x for x in threshold_neighbors([.58])]
    return [(w,n) for w in paint for n in ny]


def scalar_gate(src,left,right,v):
    m=re.findall(re.escape(left)+r' (>=|<=|==|!=|>|<) '+re.escape(right)+r'(?![.\d])',src)
    require(len(m)==1,'ambiguous gate '+left)
    return {'>':operator.gt,'<':operator.lt,'>=':operator.ge,'<=':operator.le,
            '==':operator.eq,'!=':operator.ne}[m[0]](f32(v),f32(float(right)))


def winner(src,first,candidates):
    body=fn(src,'reflectedHit')
    require('forced_opacity::non_opaque' in body and 'query.commit' not in body,'query opacity')
    expr=re.findall(r'if \((distance [^\n]*)\) \{',body)
    require(len(expr)==1,'winner predicate')
    test=predicate(expr[0])
    closest,index=first
    lo=max(f32(.11),f32(closest-f32(.002)))
    hi=min(f32(500.),f32(closest+f32(.002)))
    require('hit.distance - 0.002f' in body and 'hit.distance + 0.002f' in body,'interval drift')
    for distance,candidate in candidates:
        if lo<=distance<=hi and test(dict(distance=distance,candidate=candidate,closest=closest,index=index)):
            closest,index=distance,candidate
    return index,hex32(closest)
