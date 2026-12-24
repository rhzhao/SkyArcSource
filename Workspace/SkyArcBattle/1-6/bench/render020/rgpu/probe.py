"""Build 191 offline threshold witnesses. No compilation, Metal or device access.

python3 -B bench/render020/rgpu/probe.py --name cpu01
Requires NumPy and the platform C fmaf. Writes a fresh directory under the
mounted 7h rust/probe diagnostics. See review.md there for interpretation.
"""
import argparse
import ast
import csv
import ctypes
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
DIAG = Path('/Volumes/SkyArcStorage/Diagnostics')
LAB = DIAG / '0.10.20/metal'
RUST = DIAG / '7h-20261218/rust'
SEED = 191020
F = np.float32
fmaf = ctypes.CDLL(None).fmaf
fmaf.argtypes = [ctypes.c_float]*3
fmaf.restype = ctypes.c_float
fma_vec = np.frompyfunc(fmaf, 3, 1)


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function(src, marker):
    check(src.count(marker) == 1, marker)
    start = src.index('{',src.index(marker))+1
    return src[start:src.index('\n}',start)]


def arithmetic(text):
    return re.sub(r'//[^\n]*', '', text).strip().replace('metal::','').replace('fast::clamp', 'fast_clamp')


def sources():
    paths = {arm: LAB/'variants'/f'{arm}.metal' for arm in 'ARWUI'}
    manifest = {name:digest for digest,name in (line.split() for line in (LAB/'variants.sha256').read_text().splitlines())}
    check(manifest['A.metal']=='8f0121f1563b1a1d970a71c0248ed002c79ba7368d6a1673b580e500182d4b5b','expected frozen 191 A')
    src = {}
    for arm, path in paths.items():
        check(sha(path)==manifest[path.name], f'stale arm {arm}')
        if arm != 'A':
            check(path.read_bytes()==(LAB/'phone191/graphics/src/apple/lab020'/path.name).read_bytes(), f'lab copy {arm}')
        src[arm] = path.read_text()
    paths.update(cloud=HERE/'cloud/gen/cloud_tail_cs.metal', slope=HERE/'slope/slope_probe.spirv-cross.metal',
                 cloud_spv=RUST/'cloud/build-20261218T092842Z/cloud_tail.spv',
                 slope_spv=HERE/'slope/slope_albedo.spv', probe=Path(__file__).resolve())
    for name,folder,base in [('cloud','cloud/build-20261218T092842Z','cloud_tail_cs'),
                             ('slope','slope/build','slope_probe')]:
        for platform in ('ios','macos'):
            check(paths[name].read_bytes()==(RUST/folder/platform/(base+'.metal')).read_bytes(),name+' generator mismatch')
    check(sha(paths['cloud_spv'])=='2eabc3f3cfa0062ff6c6888cf802bc3ec74721400cbd3ab3ae35107e0e31c227','cloud SPV')
    check(sha(paths['slope_spv'])=='a9e4a6a3cc013e43fd011c88508c50bc510a90cb36e495769981d3560a580b0e','slope SPV')

    # Verify the lab fragments against the two unmodified SPIRV-Cross bodies.
    # Only map buffer slots and local names. No patch-module imports or eval.
    cloud = {}
    for arm in 'ARW':
        body = function(src[arm], 'float cloud_density(\n')
        tail = body[body.rindex('\n    }')+6:]
        if arm=='A':
            outer_cloud = src[arm].replace(tail,'<cloud tail>',1)
        check(src[arm].replace(tail,'<cloud tail>',1)==outer_cloud,arm+' modified cloud prefix or unrelated code')
        cloud[arm] = arithmetic(tail)
    raw = paths['cloud'].read_text()
    bindings = {int(n):symbol for symbol,n in re.findall(r'device _\d+& (_\d+) \[\[buffer\((\d)\)\]\]',raw)}
    body = function(raw,'kernel void cloud_tail_cs(').strip()
    for k,name in enumerate(('bulk','h_1','_e58','curl','grit','out')):
        body = body.replace(bindings[k]+'._m0[gl_GlobalInvocationID.x]',name)
    body = body.replace('out = ','return ').replace('_63','skyarc_rg_63').replace('_65','skyarc_rg_65')
    check(arithmetic(body)==cloud['R'] and cloud['R'].count('fma(')==5, 'R expression mismatch')

    call = 'float _e26 = snow_coverage(xz_3, height_2, noise_tex, repeat_samp);'
    base = function(src['A'],'metal::float3 slope_albedo(\n')
    slope = {'A':arithmetic(base.replace(call,''))}
    for arm,name in [('U','skyarc_rgpu_slope_mix'),('I','skyarc_hand_slope_mix')]:
        code = src[arm]
        wrapper = function(code,'metal::float3 slope_albedo(\n')
        check(wrapper.strip()==call+'\n    return '+name+'(height_2, _e26);',arm+' changed snow call')
        start = code.index('// render020 ',code.index('float snow_coverage(\n'))
        end = code.index('metal::float3 slope_albedo(\n')
        check(code[:start]+code[end:].replace(wrapper,base,1)==src['A'],arm+' changed unrelated code')
        slope[arm] = arithmetic(function(code,'float3 '+name+'('))
    helper = function(paths['slope'].read_text(),'float3 _9(float _73, float _74)')
    check(arithmetic(helper)==slope['U'], 'U expression mismatch')
    return cloud, slope, {str(p):sha(p) for p in paths.values()}


def smooth(a,b,x,reciprocal=False):
    a,b = F(a),F(b)
    z = (x-a)*(F(1)/(b-a)) if reciprocal else (x-a)/(b-a)
    u = np.clip(z,F(0),F(1))
    return (u*u)*(F(3)-F(2)*u)


def run(code, inputs, sensitivity=False):
    """Evaluate the emitted assignment/return subset using explicit float32 operations."""
    env = dict(inputs)
    def mix(x,y,t):
        if t.ndim == 1:
            t = t[:,None]
        return (F(1)-t)*x+t*y if sensitivity else x+(y-x)*t

    def expr(node):
        if isinstance(node,ast.Name):
            return env[node.id]
        if isinstance(node,ast.Constant):
            return F(node.value)
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
            return -expr(node.operand)
        if isinstance(node,ast.BinOp):
            op = {ast.Add:np.add,ast.Sub:np.subtract,ast.Mult:np.multiply}[type(node.op)]
            return op(expr(node.left),expr(node.right),dtype=F)
        check(isinstance(node,ast.Call) and isinstance(node.func,ast.Name), ast.dump(node))
        name = node.func.id
        args = [expr(v) for v in node.args]
        if name=='float3':
            return np.stack(args if len(args)==3 else args*3,axis=-1)
        if name=='mix':
            return mix(*args)
        if name=='smoothstep':
            return smooth(*args,reciprocal=sensitivity)
        if name=='fma':
            return np.asarray(fma_vec(*args),dtype=F)
        if name=='sat':
            return np.clip(args[0],F(0),F(1))
        check(name in ('clamp','fast_clamp'), name)
        return np.clip(*args)

    for statement in code.split(';'):
        statement = statement.strip()
        if statement.startswith('return '):
            result = expr(ast.parse(statement[7:],mode='eval').body)
            check(result.dtype == F and np.isfinite(result).all(), 'invalid result')
            return result
        key,value = statement.split(' = ')
        env[key.split()[1]] = expr(ast.parse(value,mode='eval').body)
    raise ValueError('missing return')


def around(x):
    a = np.asarray(x,dtype=F)
    return np.stack((np.nextafter(a,F(-np.inf)),a,np.nextafter(a,F(np.inf))),axis=-1).ravel()


def grid(*columns):
    return [a.ravel() for a in np.meshgrid(*(np.asarray(x,dtype=F) for x in columns),indexing='ij')]


def inputs(h,ds,n,c,g):
    curl = np.where(ds<F(360),c+(F(.5)-c)*smooth(96,360,ds),F(.5))
    grit = np.where(ds<F(172),g+(F(.5)-g)*smooth(48,172,ds),F(.5))
    return dict(h_1=h,_e58=n,curl=curl,grit=grit)


def cloud_cases(rng):
    # Independent finite noise samples. No claim that any actual texel has this tuple.
    h,ds,bulk,n,c,g = grid(around([0,.21,.27,.68,.69,.74,.98,1]),
                            np.r_[F(0),around([48,96,172,360])],
                            np.r_[around([-.174]),F(-.08),F(0),F(.15)],*[F([0,.5,1])]*3)
    yield 'edges', dict(inputs(h,ds,n,c,g),bulk=bulk), ds
    for case,target in [('noise',None),('zero',0.),('cloud',.0005),('wet',.002),
                        ('saturation',1.),('trans',-np.log(.009/.02)/(.00425*300))]:
        size = 32768 if target is None else 4096
        draw = lambda: rng.random(size,dtype=F)
        y = F(1660)+F(2100)*draw()
        h = (y-F(1660))/F(2100)
        ds = draw()*F(460)
        if case in ('wet','trans'):
            ds.fill(0 if case=='wet' else 300)
        env = inputs(h,ds,draw(),draw(),draw())
        night = draw() < F(.5)
        base = np.where(night,F(.536),F(.576))
        z = (y-F(2660))/F(958)
        penalty = F(.285)*(z*z)
        if target is None:
            mass = (F(.59)*draw()+F(.26)*draw())+F(.125)*draw()
        else:
            # Solve for the upstream noise mass, then test both adjacent f32
            # values. Restrict to the reachable mass range at weather=0.
            n,c,g = (env[k].astype(np.float64) for k in ('_e58','curl','grit'))
            pad = smooth(.27,.68,h)*(F(1)-smooth(.74,.98,h))
            fade = smooth(0,.21,h)*(F(1)-smooth(.69,1,h))
            bulk = (target/(7.8*np.maximum(fade.astype(np.float64),1e-10))
                    - (.085*n+.051*c+.027*g) + (1-pad)*.031*(1-n) - .021*pad*(c-.5))
            mass = around(bulk+base+penalty)
            mask = (mass>=0)&(mass<=F(.975))&(np.repeat(fade,3)>=target)
            repeat = lambda v: np.repeat(v,3)[mask]
            env = {k:repeat(v) for k,v in env.items()}
            ds,base,penalty = map(repeat,(ds,base,penalty))
            mass = mass[mask]
        env['bulk'] = (mass-base)-penalty
        yield case,env,ds


def slope_cases(rng):
    levels = [.2,1,19,720,970,1090,1340,1440,1540,1600,1660,1760,1860]
    noise = np.r_[F(0),around([.5-1/3.1,.5,.5+1/3.1]),F(1)]
    h,v = grid(around(levels),noise)
    for case, height, channels in [
        ('edges',h,(v,v,v)),
        ('noise',rng.uniform(-20,2660,32768).astype(F),rng.random((3,32768),dtype=F))
    ]:
        a,b,c = channels
        blend = (F(.58)*a+F(.28)*b)+F(.14)*c
        offset = F(100)*np.clip(F(3.1)*(blend-F(.5)),F(-1),F(1))
        snow = np.where(height<=F(1340),F(0),np.where(height>=F(1860),F(1),
                       smooth(-160,160,(height-F(1600))-offset)))
        yield 'indirect_'+case,height,snow
        # terrainReturn clamps ONLY the inner slope lookup. The separate
        # snow_coverage at the original elevation remains outside this probe.
        yield 'return_'+case,np.minimum(height,F(970)),np.zeros_like(snow)


def diff(case,arm,a,x):
    err = np.abs(x.astype(np.float64)-a)
    return dict(case=case,arm=arm,samples=len(a),different=int(np.count_nonzero(err.reshape(len(a),-1).max(axis=1))),
                max_abs=float(err.max()),mean_abs=float(err.mean()))


def alpha(density,ds):
    # One step only. The caller rejects density <= 0.0005 before exp().
    return np.where(density>F(.0005), F(1)-np.exp((-density*ds)*F(.00425)), F(0))


def cloud_result(code,case,env,ds,results,witnesses):
    active = env['bulk']>=F(-.174)
    def model(arm,stress=False):
        v = np.where(active,run(code[arm],env,stress),F(0))
        check(np.all((v>=0)&(v<=1)), 'cloud range')
        return v
    a = model('A')
    aa = alpha(a,ds)
    for arm,x in [('R',model('R')),('W',model('W')),('A_reciprocal',model('A',True))]:
        ax = alpha(x,ds)
        d_alpha = abs(ax-aa)
        metrics = diff(case,arm,a,x)
        metrics.update(active=int(active.sum()),max_alpha_delta=float(d_alpha.max()))
        # wet branch assumes the panel speed gate is saturated and no drizzle.
        # trans branch uses the same incoming transmittance in both models.
        inside = (env['h_1']>0)&(env['h_1']<1)
        gates = dict(zero=(a==0)!=(x==0), one=(a==1)!=(x==1),
            volume=(ds>0)&((a>F(.0005))!=(x>F(.0005))),
            wet=(ds==0)&inside&((a>F(.002))!=(x>F(.002))),
            trans=(F(.02)*(1-aa)<F(.009))!=(F(.02)*(1-ax)<F(.009)))
        for label,mask in gates.items():
            metrics[label+'_cross'] = int(mask.sum())
            if mask.any():
                ix = int(np.argmax(np.where(mask, d_alpha if label=='volume' else abs(x-a), -1)))
                witnesses.append(dict(case=case,arm=arm,gate=label,index=ix,
                    **{k:float(v[ix]) for k,v in env.items()},ds=float(ds[ix]),
                    density_A=float(a[ix]),density_X=float(x[ix]),
                    alpha_A=float(aa[ix]),alpha_X=float(ax[ix]),
                    trans_A=float(F(.02)*(F(1)-aa[ix])),trans_X=float(F(.02)*(F(1)-ax[ix]))))
        check(arm!='W' or metrics['different']==0, 'W control mismatch')
        results.append(metrics)


def slope_result(code,case,h,snow,results):
    env = dict(height_2=h,_e26=snow,h=h,snow=snow,_73=h,_74=snow)
    a = run(code['A'],env)
    for arm,x in [('U',run(code['U'],env)), ('I',run(code['I'],env)),
                  ('A_alt_mix_reciprocal',run(code['A'],env,True))]:
        check(x.shape==(len(h),3) and np.all((x>=0)&(x<=1)), 'slope range')
        metrics = diff(case,arm,a,x)
        metrics.update(no_snow=int((snow==0).sum()),partial_snow=int(((snow>0)&(snow<1)).sum()),
                       full_snow=int((snow==1).sum()))
        check(arm not in ('U','I') or metrics['different']==0, arm+' control mismatch')
        results.append(metrics)


REVIEW = """# 191 局部精度与待核画面

本表只核查 191 同包 A 的两处算术。输入来自 variants.sha256 对应的完整 MSL，R/W/U/I 另与 phone191 的 lab020 副本逐字对过。R 与 U 的有效语句分别还原到 iOS、macOS 同一份 SPIRV-Cross 源码。其余代码、纹理采样、绑定与求交调用逐字保留。没有编译、出图或性能测量。

## 数值边界

- CPU 按源码逐操作舍入为 binary32，R 的 5 个显式融合乘加调用系统 fmaf。普通 smoothstep 取钳位商再求三次多项式，mix 取 a+(b-a)t。快速钳位只对有限输入按常规钳位处理。A_reciprocal 与 A_alt_mix_reciprocal 是敏感性实验，改为倒数乘法，后者另改用 (1-t)a+tb。两者都不是候选。
- edges 取边界两侧相邻浮点数，noise 取固定种子的独立噪声。其余云组反求门限所需的 mass，再取相邻浮点数。高度、噪声分量和步长不对应真实纹理采样，定向跨越比例不能估算实际像素发生率。witnesses.csv 每组每种门限保存一个反例，前五项输入配合 ds 可直接重算。
- volume 以密度 >0.0005 入步，alpha 只算该步。trans 采用假设前序透射 0.02，退出判据 <0.009。wet 只在 ds=0、云层内、速度门已全开且无雨时考察挡风玻璃 >0.002 的条件。zero 与 one 仅指最终输出端点。编译器融合、重排、倒数与指数近似、次正规数刷新及实际采样均未模拟完整，差异可缩小亦可放大。不可据此声称 GPU 逐位一致。
- 坡面高度覆盖 0.2、1、19、720、970、1090 米和 1340 至 1860 米。原雪线中心 1600 米，偏移 ±100 米，半宽 160 米。indirect 传真实高度和模拟噪声生成的覆盖率。return 先将内层高度封顶 970 米，该支内层无雪，真实高度外层雪覆盖与岩面混合均保留。

## 原号与原天气复核清单

同包同模式、时段、机位和热级，先拍 AA，再比 R/W 或 U/I，尾部补 A 和候选重拍。用原图号和相同 pose 对齐，分别登记热 A 自差、候选超出热 A 逐通道范围的坐标、邻帧闪烁与是否重复。下列均待实图验证。

|图号|时段及对象|重点|
|---|---|---|
|09|白天高海拔山脊，机高 2620 米|云层内薄雾断边、天空和山脊交界、迎光云缘。检查 44/137 米采样的近坡间接光及雪线色带。|
|10|白天高山湖面，机高 816 米|分开看真实雪坡、湖面地形反射与岸线。检查反射内层 970 米封顶对外层雪色的影响。|
|23|黄昏同一山脊|对照 09 的原机位，低太阳云缘、暗坡反弹与雪线过渡逐帧跟踪。|
|24|黄昏高山湖面|复核亮雪暗岩交界与倒影露出的色阶跳变。|
|37|暮光高海拔山脊|原天气 climate.x=0 时 afterglow 跳过体积云，作为 R/W 负对照。仍检查 U/I 间接光。|
|38|暮光高山湖面|核查湖中反射命中和外层雪色，不引入额外云场。|
|51|夜间同一山脊|检查夜云下缘、城市上照与薄雾透射。terrain_irradiance 夜间早退，不作为该支正覆盖。|
|52|夜间高山湖面|只按实际地形反射命中核实 U/I 的夜间贡献。|

原外视角不能证明风挡 wet 分支，无舱内证据则保留未验。sun_visibility 直接取 mass，不沿用 cloud_density 末段。近坡间接光还受 optics、预览与移动端 3080 米距离限制。1 至 19 米岸线另查低海拔可见接收面。间接光与反射须按当前帧重算，不能跨变体复用画面。纹理、几何、加速结构输入未变，分析脚本不发布缓存。主线程负责核查主画面与光追同快照、过期任务丢弃和设备画面。Astra 负责本次数值复核。
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',default='cpu01',help='fresh report label under rust/probe')
    name = parser.parse_args().name
    check(re.fullmatch(r'[A-Za-z0-9_-]+',name), 'invalid report label')
    root = RUST/'probe'
    out = root/name
    check(root.resolve()==root and not out.exists(), 'expected a fresh probe report')
    cloud,slope,hashes = sources()
    rng = np.random.Generator(np.random.PCG64(SEED))
    clouds,slopes,witnesses = [],[],[]
    for case,env,ds in cloud_cases(rng):
        cloud_result(cloud,case,env,ds,clouds,witnesses)
    for case,h,snow in slope_cases(rng):
        slope_result(slope,case,h,snow,slopes)
    check(all(sha(Path(p))==v for p,v in hashes.items()),'superseded input')
    out.mkdir(parents=True,exist_ok=False)
    for label,rows in [('cloud',clouds),('slope',slopes),('witnesses',witnesses)]:
        with (out/(label+'.csv')).open('x',newline='',encoding='utf-8') as f:
            writer = csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    info = dict(seed=SEED, numpy=np.__version__, python=sys.version, sha256=hashes)
    (out/'inputs.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    (out/'review.md').write_text(REVIEW)
    for arm,rows in [('R',clouds),('W',clouds),('U',slopes),('I',slopes)]:
        group = [r for r in rows if r['arm']==arm]
        print(arm, 'samples',sum(r['samples'] for r in group),'different',sum(r['different'] for r in group),
              'max abs',max(r['max_abs'] for r in group))
    print(out)


if __name__ == '__main__':
    main()
