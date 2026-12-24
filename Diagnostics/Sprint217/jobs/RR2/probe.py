from pathlib import Path
import ast,struct,math,re,hashlib
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
def read(path):
    s=path.read_bytes()
    print(path,hashlib.sha256(s).hexdigest())
    return s.decode()
def f(x):return struct.unpack('f',struct.pack('f',x))[0]
def norm(v):
    a,b,c=map(f,v)
    l=f(1/f(math.sqrt(f(f(f(a*a)+f(b*b))+f(c*c)))))
    return tuple(f(x*l) for x in [a,b,c])
sun=norm([-.46,.162,-1])
fp=f(.1)
power=f(1650/f(1+f(2*fp)))
for i in range(-2000,2001):
    ray=norm([-.46+i/1e6,.162,-1])
    x,y,z=[a*b for a,b in zip(ray,sun)]
    b=min(1.,f(f(f(x)+f(y))+f(z)))
    a=min(1.,f(z+f(x+f(y))))
    if b!=a:
        print('LOW_SUN',sun,'ray',ray,'fp',fp,'power',power,'unfused',b,'fma',a,'pow reference',f(b**power),f(a**power),'delta',abs(f(b**power)-f(a**power)))
        break
def fn(s,name):
    return re.search(r'^(?:metal::)?(?:float3|bool) '+name+r'\(.*?^\}',s,re.S|re.M)[0]
def tree(s):
    sig,body=s.replace('metal::','').split('{')
    args=sig.split('(')[1].split(')')[0].split(',')
    env={arg.split()[-1]:('param',i) for i,arg in enumerate(args)}
    def rec(x):
        if isinstance(x,ast.Name):return env[x.id]
        if isinstance(x,ast.Constant):return ('constant',f(x.value))
        if isinstance(x,ast.UnaryOp):return ('negative',rec(x.operand))
        if isinstance(x,ast.Attribute):return ('field',rec(x.value),x.attr)
        if isinstance(x,ast.BinOp):
            parts=(rec(x.left),rec(x.right))
            if isinstance(x.op,ast.Mult):parts=tuple(sorted(parts,key=repr))
            return type(x.op).__name__,parts
        if isinstance(x,ast.Call):return x.func.id.replace('q_wave_',''),tuple(rec(n) for n in x.args)
        raise ValueError(x)
    for line in body.strip().splitlines():
        line=line.strip().rstrip(';')
        if line.startswith('return '):return rec(ast.parse(line[7:],mode='eval').body)
        var,expr=line.split(' = ')
        env[var.split()[-1]]=rec(ast.parse(expr,mode='eval').body)
def collapse(s):
    return re.sub(r'\b_e\d+\b','_e',s)
ra=read(K/'RA/gen/fglass_probe.macos.metal').split('kernel void')[0]
rb=read(K/'RB/gen/q_probe.metal').split('kernel void')[0]
print('RA FMA/powr/fast',ra.count('fma('),ra.count('powr('),ra.count('fast::'))
print('RB FMA',rb.count('fma('))
for group in ('RA','RB'):read(K/group/'patch.py')
for lib in ('hardware','daylight','clear_dusk','nocturnal','night'):
    s=read(D/'proof/M03stable'/(lib+'.metal'))
    old=read(D/'baseline'/(lib+'.metal'))
    for name in ('packet','swell','facade_glass','no_direct_sun'):
        print(name,'A and B identical',fn(old,name)==fn(s,name))
    print('clear read counts',*[s.count(t) for t in ['g.sun.w','g.climate.x','g.atmosphere.x']],'seat',re.findall(r' = g[.]seat[^;]*;',s))
    for name in ('packet','swell'):
        assert tree(fn(s,name))==tree(fn(old,name))
        print('A vs B AST same',name)
        orig=fn(s,name)
        gen=fn(rb,'q_wave_'+name)
        print(name,'RB AST identical modulo multiplication operand order',tree(orig)==tree(gen))
        assert tree(orig)==tree(gen)
    p=fn(s,'swell')
    q=p.replace('h = _e52 + _e73','h = _e52 + _e52')
    assert tree(p)!=tree(q) and collapse(p)==collapse(q)
    g=fn(s,'facade_glass')
    h=g.replace('tint_3.x) * _e279;', 'tint_3.x) * _e276;')
    assert g!=h and collapse(g)==collapse(h)
    print('RB and RA distinct mutations same normalized tokens',re.findall(r'_e(?:198|276) = (.*?);',g),fn(s,'no_direct_sun').split('{')[-1].strip())
def anchor(group,name):
    mod=ast.parse((K/group/'patch.py').read_text())
    return next(n.value.value for n in mod.body if isinstance(n,ast.Assign) and n.targets[0].id==name)
def verify(s):
    return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b',r'\1',collapse(s))
def normalized(g):
    tail=g[g.index('    float _e169 = sat(metal::abs(metal::dot(eyeRay, '):]
    return re.sub(r'= (?:g\.sun\.w|\d+\.\d+f);','= <S>;',verify(tail))
for lib in ('hardware','daylight','clear_dusk','nocturnal','night'):
    t=read(D/'target/release/build/sky-arc/43fc1ceebe20abd7/out'/(lib+'.metal'))
    b=(D/'proof/M03stable'/(lib+'.metal')).read_text()
    for kind,s in [('B',b),('T',t)]:
        glass=fn(s,'facade_glass')
        mut=glass.replace('tint_3.x) * _e279;', 'tint_3.x) * _e276;')
        assert glass!=mut and normalized(glass)==normalized(mut)==anchor('RA','FROZEN_TAIL')
        wave=fn(s,'swell')
        mut2=wave.replace('h = _e52 + _e73','h = _e52 + _e52')
        assert wave!=mut2 and verify(wave)==verify(mut2)==anchor('RB','FROZEN_SWELL')
        assert verify(fn(s,'packet'))==anchor('RB','FROZEN_PACKET')
        for name in ('packet','swell'):assert tree(fn(s,name))==tree(fn(rb,'q_wave_'+name))
        print(kind,lib,'both mutation anchors match literal frozen values','facade vs B exact',glass==fn(b,'facade_glass'))
