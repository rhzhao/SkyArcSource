"""render030 · RF · Sprint217 Rust-GPU 组机械译文验收（只读，纯 CPU，标准库，不写文件）。

不编译、不碰 GPU/设备/git。结果打印到 stdout，自行重定向到本人 D/jobs/编号。
基线固定为 D/proof/M03stable 的五份含硬件求交的库，另报 apple。解析与逐记号比对复用
render025/RF/rf_check.py（Materials211 已自测的 functions/signature/canon），本文件只换基线与规则。

  python3 -B rf_check.py baseline                     核 SHA256SUMS、各预设窗口的跨库一致性与读数清单
  python3 -B rf_check.py graph [WINDOW]               窗口内各函数的调用者与可达入口（影响范围）
  python3 -B rf_check.py candidate WINDOW PATCH.py [--gen MECH.metal ...] [--prefix skyarc_rgpu_]
  python3 -B rf_check.py provenance DIR [--builder-lock FILE]
  python3 -B rf_check.py lint MECH.metal [...]        机械译文的等价界限静态标记
  python3 -B rf_check.py noise [CSV]                  ph0.csv 的同臂重复波动与玻璃/窗格/水面上限行
  python3 -B rf_check.py shared-audit                 共享 render013 工具链在 T0 后有无被写入
  python3 -B rf_check.py selftest

WINDOW 为预设名（见 PRESETS）或 `首函数..末函数` / 单个函数名。窗口 = 基线中首函数起到末函数止的连续文本。
退出码 0 = 无 FAIL；1 = 有 FAIL；2 = 用法或未挂载。WARN 须在交接单逐条说明。
"""
import csv
import hashlib
import importlib.util
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
BASE = D / 'proof/M03stable'
LIB = Path('/Volumes/SkyArcStorage/Library/render013')
OLD = Path(__file__).resolve().parents[2] / 'render025/RF/rf_check.py'
# replay.rs 的 exchange211 只交换前四份；night 是 iOS night_town 回退 PSO，Author.md 要求五库自测。
FIVE = ['hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night']
EXTRA = ['apple']
PRESETS = {
    'GLASS': 'facade_glass',
    'SKYGLASS': 'window_sky..facade_glass',
    'PANE': 'kovik_pane..kovik_rooms',
    'KOVIK': 'kovik_pane..kovik_surface',
    'WAVE': 'packet..swell',
    'SURF': 'surface_swell',
    'OCEAN': 'swell_fade..ocean',
    'WATER': 'water_radiance',
}
# 这些记号在窗口内的出现次数必须与基线相同（不得增删采样、求交、导数、Globals 读取）。
INVARIANTS = [
    (r'\.sample\(|\.sample_compare\(|\.read\(|\.gather\(|\.write\(', '纹理访问'),
    (r'\bintersect\w*\(|acceleration_structure|intersector', '求交'),
    (r'\bdfdx\(|\bdfdy\(|\bfwidth\(', '导数'),
    (r'\bdiscard_fragment\b', 'discard'),
]
GLOBAL_READ = r'(?<![\w.])g\.\w+(?:\.\w+|\[\d+\])*'
CLEAR = ['g.sun.w', 'g.climate.x', 'g.atmosphere.x']  # Author.md：三类 clear 读取计数必须保留
HELPER_BANNED = [
    (r'\bhalf[234]?(x[234])?\b|\bfloat16_t\b', '非 FP32 类型'),
    (r'\[\[', '属性/绑定'),
    (r'\.sample\(|\.sample_compare\(|\.read\(|\.gather\(|\.write\(', '纹理访问'),
    (r'intersect|acceleration_structure', '求交'),
    (r'\bdfdx\b|\bdfdy\b|\bfwidth\b', '导数（须留在原函数的统一控制流内）'),
    (r'\bdiscard', 'discard'),
    (r'^\s*#|using namespace', '预处理/命名空间指令'),
    (GLOBAL_READ, 'Globals 读取（会绕过时段专用化和 clear 计数）'),
]
LINT = [
    (r'\bfma\(', 'WARN', '显式 fma：基线乘加由 Metal 快速数学自行决定是否收缩，逐位结果可能不同'),
    (r'\bfast::', 'WARN', 'fast:: 内建：基线为 metal:: 默认版'),
    (r'\bprecise::', 'WARN', 'precise:: 内建：基线为默认版，耗时与精度都变'),
    (r'\bselect\(', 'INFO', 'select：两臂都求值，基线分支只求一臂；纯算术无副作用，但 NaN/inf 传播与耗时不同'),
    (r'\bfmod\(|\bmod\(', 'INFO', '取模：Rust `%` 为截断余数，与 WGSL `%` 同为 fmod；rem_euclid 或 GLSL mod 则不等价'),
    (r'\bpow\(|\bpowr\(', 'INFO', 'pow：负底数与 0^0 在两侧未定义行为可能不同'),
    (r'\b(for|while|do)\b', 'INFO', '循环：Rust-GPU 结构化后的循环形状可能不同，须核迭代次数与提前退出'),
    (r'\b(u?int|uint[234]|int[234])\(', 'INFO', '浮点转整数：Rust `as` 饱和，MSL 越界未定义'),
    (r'\bisnan\(|\bisinf\(', 'INFO', 'NaN/inf 判断在快速数学下可被消去'),
    (r'noinline', 'WARN', 'noinline 只为提取而设，候选须去除'),
    (r'\bhalf[234]?\b', 'FAIL', '非 FP32'),
]

spec = importlib.util.spec_from_file_location('rf025', OLD)
r25 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r25)
functions, signature, canon, sha = r25.functions, r25.signature, r25.canon, r25.sha

FAILS = []


def ok(msg):
    print('PASS', msg)


def warn(msg):
    print('WARN', msg)


def fail(msg):
    FAILS.append(msg)
    print('FAIL', msg)


def need(cond, msg):
    (ok if cond else fail)(msg)
    return bool(cond)


def load(name):
    return (BASE / f'{name}.metal').read_text()


def resolve(win):
    win = PRESETS.get(win, win)
    a, _, b = win.partition('..')
    return a, (b or a)


def window(text, win):
    a, b = resolve(win)
    fs = {}
    for name, s, e, _, _ in functions(text):
        if name in (a, b):
            assert name not in fs, f'{name} 定义不唯一'
            fs[name] = (s, e)
    assert set(fs) == {a, b}, f'{win}: 目标函数缺失，找到 {sorted(fs)}'
    assert fs[a][0] <= fs[b][0], f'{win}: 首末函数次序颠倒'
    return fs[a][0], fs[b][1]


def strip_comments(t):
    return re.sub(r'//[^\n]*', '', t)


def tally(pattern, text):
    out = {}
    for m in re.finditer(pattern, strip_comments(text), re.M):
        out[m.group(0)] = out.get(m.group(0), 0) + 1
    return out


def count_read(c, t):
    return len(re.findall(re.escape(c) + r'(?![\w])', t))


def cmd_baseline(_args=()):
    listed = dict(reversed(l.split()) for l in (BASE / 'SHA256SUMS').read_text().splitlines())
    for n in FIVE + EXTRA:
        need(sha((BASE / f'{n}.metal').read_bytes()) == listed[f'{n}.metal'], f'M03stable/{n}.metal 与 SHA256SUMS 一致')
    for n in FIVE:
        t = load(n)
        print(f'INFO {n}: tracer.intersect( {t.count("tracer.intersect(")} 处，clear 读取 ' +
              ' '.join(c + '=' + str(count_read(c, t)) for c in CLEAR))
    for key, spec_ in PRESETS.items():
        try:
            wins, inner = {}, None
            for n in FIVE + EXTRA:
                t = load(n)
                s, e = window(t, key)
                wins[n] = sha(t[s:e])[:16]
                if n == 'hardware':
                    w = t[s:e]
                    inner = [f[0] for f in functions(w)]
        except AssertionError as e:
            warn(f'{key} ({spec_}): {e}')
            continue
        same = len({wins[n] for n in FIVE}) == 1
        print(f'INFO {key} ({spec_}) 窗口函数 {inner}，{w.count(chr(10))} 行，sha256[:16] {wins}')
        (ok if same else warn)(f'{key}: 五库窗口{"逐字相同" if same else "不同（时段专用化落在窗口内，候选须对五库分别成立）"}')
        reads = tally(GLOBAL_READ, w)
        inv = {what: sum(tally(p, w).values()) for p, what in INVARIANTS}
        pure = not reads and not any(inv.values())
        print(f'INFO {key}: Globals 读取 {reads or "无"}；{inv}')
        (ok if pure else warn)(f'{key}: 窗口{"为纯算术（无 Globals、采样、求交、导数）" if pure else "含非纯算术项，只能提取其中的纯算术段，上列计数须原样保留"}')
    return 0


def graph(text):
    return r25.graph(text)


def cmd_graph(args=()):
    keys = list(args) or list(PRESETS)
    for key in keys:
        ref = None
        for n in FIVE + EXTRA:
            t = load(n)
            try:
                s, e = window(t, key)
            except AssertionError as ex:
                warn(f'{key}/{n}: {ex}')
                continue
            calls, entries = graph(t)
            rows = {f[0]: r25.reach(calls, entries, f[0]) for f in functions(t[s:e])}
            if ref is None:
                ref = rows
                for name, (direct, eps, mid) in rows.items():
                    vs = [x for x in eps if x.endswith('_vs')]
                    print(f'{key} · {name}\n  直接调用者: {direct}\n  中间函数: {mid}\n  可达入口({len(eps)}): {eps}')
                    if vs:
                        warn(f'{key} · {name}: 经顶点入口 {vs} 影响几何位置，不只是着色')
                    if any('mirror' in x for x in eps):
                        print(f'INFO {key} · {name}: 进入倒影入口 {[x for x in eps if "mirror" in x]}，主画面与倒影须同库同步替换')
            else:
                (ok if rows == ref else warn)(f'{key}/{n}: 调用图与 hardware {"相同" if rows == ref else "不同"}')
    return 0


def check_window(win, base, out, label, prefix, mechs):
    bs, be = window(base, win)
    pre, post = base[:bs], base[be:]
    if not need(out.startswith(pre) and out.endswith(post) and len(out) >= len(pre) + len(post),
                f'{label}: 窗口之外逐字不变（调用点、绑定、入口、求交、时段专用化、其余函数）'):
        return None
    w, bw = out[len(pre):len(out) - len(post)], base[bs:be]
    need(w != bw, f'{label}: 有实际代码变化')
    bf = {f[0]: f for f in functions(bw)}
    of = functions(w)
    onames = [f[0] for f in of]
    stray = w
    for f in of:
        stray = stray.replace(w[f[1]:f[2]], '', 1)
    stray = strip_comments(stray).strip()
    need(not stray, f'{label}: 窗口内除函数与注释外无其他顶层内容' + (f'（残留 {stray[:60]!r}）' if stray else ''))
    for t in bf:
        if need(onames.count(t) == 1, f'{label}: {t} 定义唯一且保留'):
            f = next(x for x in of if x[0] == t)
            need(f[3] == bf[t][3], f'{label}: {t} 签名逐字不变')
    helpers = [f for f in of if f[0] not in bf]
    need(bool(helpers) or any(w[f[1]:f[2]] != bw[bf[f[0]][1]:bf[f[0]][2]] for f in of if f[0] in bf),
         f'{label}: 变化落在函数内')
    for h in helpers:
        need(h[0].startswith(prefix), f'{label}: 辅助函数 {h[0]} 使用专用前缀 {prefix}')
        need(not re.search(r'(?<![\w])' + re.escape(h[0]) + r'(?![\w])', base), f'{label}: {h[0]} 不与基线标识符冲突')
        ht = strip_comments(w[h[1]:h[2]])
        for pat, what in HELPER_BANNED:
            hit = re.search(pat, ht, re.M)
            if hit:
                fail(f'{label}: 辅助函数 {h[0]} 含{what}：{hit.group(0)!r}（Rust-GPU 段只能是纯算术）')
    # 窗口级守恒：Globals 读取逐字段计数、采样、求交、导数次数不变。
    br, orr = tally(GLOBAL_READ, bw), tally(GLOBAL_READ, w)
    need(br == orr, f'{label}: 窗口内 Globals 读取逐字段计数不变' +
         ('' if br == orr else f'（差异 { {k: (br.get(k, 0), orr.get(k, 0)) for k in set(br) | set(orr) if br.get(k) != orr.get(k)} }）'))
    for c in CLEAR:
        need(count_read(c, out) == count_read(c, base),
             f'{label}: 整份 {c} 读取计数不变')
    for pat, what in INVARIANTS:
        a, b = sum(tally(pat, bw).values()), sum(tally(pat, w).values())
        need(a == b, f'{label}: 窗口内{what}次数不变（{a} → {b}）')
    need(out.count('tracer.intersect(') == base.count('tracer.intersect('), f'{label}: tracer.intersect( 次数不变')
    newlines = '\n'.join(strip_comments(l) for l in w.split('\n') if l not in set(bw.split('\n')))
    for pat, level, what in LINT:
        hit = re.findall(pat, newlines)
        if hit:
            {'FAIL': fail, 'WARN': warn}.get(level, lambda m: print('INFO', m))(f'{label}: 新增行含 {hit[0]!r} ×{len(hit)}：{what}')
    if mechs:
        mcanon = set()
        for mech in mechs:
            mfs = functions(mech)
            mnames = [f[0] for f in mfs]
            mcanon |= {canon(mech[f[1]:f[2]], mnames) for f in mfs}
        matched = 0
        for h in helpers:
            matched += need(canon(w[h[1]:h[2]], onames) in mcanon,
                            f'{label}: {h[0]} 与机械译文某函数逐记号一致（只许函数/参数改名、去 noinline/static、加 metal::）')
        for f in of:
            if f[0] in bf and w[f[1]:f[2]] != bw[bf[f[0]][1]:bf[f[0]][2]]:
                if canon(w[f[1]:f[2]], onames) in mcanon:
                    matched += 1
                    ok(f'{label}: {f[0]} 函数体即机械译文（仅签名适配）')
                else:
                    body = [l for l in f[4].split('\n')[1:-1] if l not in set(bw.split('\n'))]
                    gone = [l for l in bw[bf[f[0]][1]:bf[f[0]][2]].split('\n') if l not in set(w.split('\n'))]
                    print(f'INFO {label}: {f[0]} 手写胶水 +{len(body)} 行 / 原文 -{len(gone)} 行，须人工核对只做转调: ' +
                          ' | '.join(x.strip() for x in body)[:240])
                    if len(body) > 6:
                        warn(f'{label}: {f[0]} 胶水 {len(body)} 行超过 6 行，已不是单纯转调，逐行与 Rust 源对照后才可称机械译文')
        need(matched > 0, f'{label}: 至少一个函数来自机械译文')
    return sha(''.join(w[h[1]:h[2]] for h in helpers))[:16], sha(w)[:16]


def run_candidate(win, apply_fn, prefix, mechs, label=''):
    res = {}
    for n in FIVE + EXTRA:
        base, tag = load(n), f'{label}{win}/{n}'
        try:
            out = apply_fn(base)
        except Exception as e:  # noqa: BLE001
            if n in EXTRA:
                print(f'INFO {tag}: apply 拒绝（{type(e).__name__}: {str(e)[:80]}），apple 关 RT 库保持原路径，须在交接单写明')
                continue
            fail(f'{tag}: apply 抛出 {type(e).__name__}: {str(e)[:120]}')
            continue
        if not need(isinstance(out, str), f'{tag}: apply(src: str) -> str'):
            continue
        need(load(n) == base and sha((BASE / f'{n}.metal').read_bytes()) == sha(base.encode()), f'{tag}: 基线文件未被改写')
        need(apply_fn(base) == out, f'{tag}: 结果确定（同输入两次输出相同）')
        try:
            again = apply_fn(out)
            need(False, f'{tag}: 重复注入应被拒绝（第二次 apply 返回了{"相同" if again == out else "不同"}文本）')
        except Exception as e:  # noqa: BLE001
            ok(f'{tag}: 重复注入被拒绝（{type(e).__name__}）')
        r = check_window(win, base, out, tag, prefix, mechs if n in FIVE else None)
        if n in FIVE:
            res[n] = r
        else:
            print(f'INFO {tag}: 可应用 {r}，是否随五库接入由主线程决定')
    if len(res) == len(FIVE) and all(res.values()):
        need(len({r[0] for r in res.values()}) == 1, f'{label}{win}: 五库得到同一份辅助函数文本 {sorted({r[0] for r in res.values()})}')
        if len({r[1] for r in res.values()}) != 1:
            print(f'INFO {label}{win}: 五库窗口全文不同（时段专用化在窗口内），属预期')
    return res


def cmd_candidate(args):
    win, patch = args[0], Path(args[1]).resolve()
    prefix = args[args.index('--prefix') + 1] if '--prefix' in args else 'skyarc_rgpu_'
    mechs, i = [], 2
    while i < len(args):
        if args[i] == '--gen':
            i += 1
            while i < len(args) and not args[i].startswith('--'):
                mechs.append(Path(args[i]).read_text())
                i += 1
        else:
            i += 1
    if not mechs and prefix == 'skyarc_rgpu_':
        fail('未给 --gen 机械译文：Rust-GPU 候选的来源一致性无法核对，不得称为真实 Rust-GPU 译文')
    print(f'INFO patch.py sha256 {sha(patch.read_bytes())} 窗口 {win} = {"..".join(resolve(win))}')
    ptxt = patch.read_text()
    for pat, what in [(r'\bopen\([^)]*[\'"][wa]', '写文件'), (r'write_text|write_bytes', '写文件'),
                      (r'subprocess|os\.system', '起子进程'), (r'proof/', '引用 D/proof')]:
        if re.search(pat, ptxt):
            warn(f'patch.py 含{what}相关代码，Author.md 要求 apply 为纯函数且不碰 D/proof，人工核对')
    s = importlib.util.spec_from_file_location('rf_candidate', patch)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    run_candidate(win, mod.apply, prefix, mechs)
    return 0


def cmd_provenance(args):
    r25.FAILS = FAILS
    r25.ok, r25.warn, r25.fail, r25.need = ok, warn, fail, need
    r25.cmd_provenance(list(args))
    d = Path(args[0]).resolve()
    for p in sorted(d.rglob('*.metal')):
        lint_one(p)
    return 0


def lint_one(p):
    t = strip_comments(Path(p).read_text())
    for pat, level, what in LINT:
        hit = re.findall(pat, t)
        if hit:
            {'FAIL': fail, 'WARN': warn}.get(level, lambda m: print('INFO', m))(f'{Path(p).name}: {hit[0]!r} ×{len(hit)}：{what}')
    fs = functions(t)
    print(f'INFO {Path(p).name}: {len(fs)} 个函数 {[f[0] for f in fs][:12]}')


def cmd_lint(args):
    for a in args:
        lint_one(a)
    return 0


def cmd_noise(args=()):
    path = Path(args[0]) if args else D / 'ph0.csv'
    rows = list(csv.DictReader(path.open()))
    print(f'INFO {path} {len(rows)} 行，sha256 {sha(path.read_bytes())[:16]}')
    by = {}
    for r in rows:
        by.setdefault(r['id'], []).append(r)
    spread = {}
    for i, rs in sorted(by.items()):
        a = [float(r['main_f_A']) for r in rs]
        spread[i] = max(a) - min(a)
        hot = sum(r['heat'] not in ('0', '') for r in rs)
        print(f'INFO 机位 {i}: 同一 BB 臂 main_f_A 在 {len(a)} 个作业间 min {min(a):.2f} 中位 {statistics.median(a):.2f} '
              f'max {max(a):.2f} ms，跨作业极差 {spread[i]:.2f} ms（{spread[i] / statistics.median(a) * 100:.0f}%），非零热级 {hot} 行')
    for r in rows:
        if not re.search(r'glass|pane|water', r['job']):
            continue
        a, dlt, ends = float(r['main_f_A']), float(r['main_f_delta']), float(r['main_f_ends'])
        gate = max(0.03 * a, 0.5)
        name = re.search(r'Mix(\w+?)-', r['job']).group(1)
        verdict = '两端漂移≥10%，无效块' if ends >= 0.1 * a else ('低于 3%/0.5ms 门槛' if abs(dlt) < gate else
                                                      ('低于跨作业同臂极差' if abs(dlt) < spread[r['id']] else '高于门槛，仍仅单块'))
        print(f'INFO {name} 机位 {r["id"]} 热 {r["heat"]}: A {a:.2f} B {float(r["main_f_B"]):.2f} '
              f'Δ {dlt:+.2f} ms 两端 {ends:.2f}（{ends / a * 100:.0f}%），门槛 {gate:.2f}，同臂极差 {spread[r["id"]]:.2f} → {verdict}')
    warn('ph0 的 PH 行是整段关闭式上限探针（STATE.md：仅测上限，不能列入候选），且每格仅一块，未满足 ≥3 有效块与 A/A 最大值比较；'
         '不得据此给出 Rust-GPU 收益')
    return 0


def cmd_shared_audit(_args=()):
    ref = (D / 'T0.json').stat().st_mtime
    newer = []
    for p in LIB.rglob('*'):
        try:
            st = p.lstat()
        except OSError:
            continue
        if st.st_mtime > ref and not p.is_dir():
            newer.append(p)
    print(f'INFO 时间基准 {D / "T0.json"} mtime，共享工具链 {LIB}')
    need(sha((LIB / 'spirv-cross/bin/spirv-cross').read_bytes()) == r25.SPIRV_CROSS_SHA, '共享 SPIRV-Cross 二进制为 render013 锁定值')
    need((LIB / 'rustup/toolchains').is_dir() and any('nightly-2023-05-27' in x.name for x in (LIB / 'rustup/toolchains').iterdir()),
         '共享 rustup 含 nightly-2023-05-27')
    if newer:
        for p in newer[:40]:
            print('  ', p.relative_to(LIB))
        fail(f'共享工具链在 T0 后有 {len(newer)} 个文件被写入')
    else:
        ok('共享工具链在 T0 后无文件被写入')
    return 0


def wrap(src, fn, prefix='skyarc_rgpu_', where=None, mutate=None, reject=True):
    """自测用：把 fn 的原函数体改名成辅助函数放在其前，fn 改为单行转调。对任意纯函数都语义等价。"""
    helper = prefix + 'selftest_' + fn
    if reject:
        assert helper not in src, 'duplicate injection'
    elif helper in src:
        return src
    f = next(x for x in functions(src) if x[0] == fn)
    _, s, e, header, body = f
    _, params = signature(header)
    h = 'static ' + re.sub(r'(?<![\w])' + fn + r'(?=\s*\()', helper, header) + body + '\n\n'
    if mutate:
        h = mutate(h)
    glue = header + '{\n    return ' + helper + '(' + ', '.join(params) + ');\n}\n'
    out = src[:s] + (h if where is None else '') + glue + src[e:]
    if where is not None:
        g = next(x for x in functions(out) if x[0] == where)
        out = out[:g[1]] + h + out[g[1]:]
    return out


def cmd_selftest(_args=()):
    global FAILS
    results = []

    def expect(name, win, fn, prefix, want_fail):
        global FAILS
        FAILS = []
        print(f'--- {name}')
        run_candidate(win, fn, prefix, None, label=f'[{name}] ')
        results.append((name, bool(FAILS) == want_fail))

    def const_outside(src):
        s = wrap(src, 'packet')
        i = s.index('float water_reflection_visibility(')
        j = s.index('{', i)
        return s[:j + 1] + ' ' + s[j + 1:]

    def sig(src):
        s = wrap(src, 'packet')
        f = next(x for x in functions(s) if x[0] == 'packet')
        return s[:f[1]] + s[f[1]:f[2]].replace('packet(', 'packet( ', 1) + s[f[2]:]

    expect('合格样本 packet', 'WAVE', lambda s: wrap(s, 'packet'), 'skyarc_rgpu_', False)
    expect('合格样本 facade_glass 外的纯函数 swell', 'WAVE', lambda s: wrap(s, 'swell'), 'skyarc_rgpu_', False)
    expect('辅助函数放在窗口外', 'WAVE', lambda s: wrap(s, 'packet', where='water_reflection_visibility'), 'skyarc_rgpu_', True)
    expect('窗口外改动一个空格', 'WAVE', const_outside, 'skyarc_rgpu_', True)
    expect('辅助函数读取 Globals', 'WAVE',
           lambda s: wrap(s, 'packet', mutate=lambda h: h.replace('return ', 'return g.sun.w * ', 1)), 'skyarc_rgpu_', True)
    expect('重复注入不拒绝', 'WAVE', lambda s: wrap(s, 'packet', reject=False), 'skyarc_rgpu_', True)
    expect('混入 half', 'WAVE', lambda s: wrap(s, 'packet', mutate=lambda h: h.replace('float ', 'half ', 1)), 'skyarc_rgpu_', True)
    expect('前缀不符', 'WAVE', lambda s: wrap(s, 'packet'), 'skyarc_hand_', True)
    expect('改签名', 'WAVE', sig, 'skyarc_rgpu_', True)
    expect('辅助函数含导数', 'WAVE',
           lambda s: wrap(s, 'packet', mutate=lambda h: h.replace('return ', 'return metal::fwidth(1.0) + ', 1)), 'skyarc_rgpu_', True)
    FAILS = []
    print('--- 机械译文比对')
    base = load('hardware')
    good = wrap(base, 'packet')
    hf = next(x for x in functions(good) if x[0].startswith('skyarc_rgpu_'))
    mech = good[hf[1]:hf[2]].replace('static ', 'static inline __attribute__((noinline))\n').replace('metal::', '').replace(hf[0], 'fn_7')
    run_candidate('WAVE', lambda s: wrap(s, 'packet'), 'skyarc_rgpu_', [mech], label='[译文一致] ')
    results.append(('译文逐记号一致时通过', not FAILS))
    FAILS = []
    bad = re.sub(r'(\d)\.(\d)', lambda m: m.group(1) + '.' + str((int(m.group(2)) + 1) % 10), mech, count=1)
    if bad == mech:
        bad = mech.replace('*', '+', 1)
    run_candidate('WAVE', lambda s: wrap(s, 'packet'), 'skyarc_rgpu_', [bad], label='[译文被手改] ')
    results.append(('译文与候选差一个记号时拦截', bool(FAILS)))
    FAILS = []
    print('=== selftest')
    for name, good_ in results:
        need(good_, f'检查器对「{name}」判定符合预期')
    return 0


def main(argv):
    if not BASE.is_dir():
        print('SkyArcStorage 未挂载：先从工作区根运行 ./SkyArc-Mount.command', file=sys.stderr)
        return 2
    cmd, args = (argv[1] if len(argv) > 1 else ''), argv[2:]
    table = {'baseline': cmd_baseline, 'graph': cmd_graph, 'shared-audit': cmd_shared_audit, 'selftest': cmd_selftest,
             'noise': cmd_noise}
    if cmd in table:
        table[cmd](args)
    elif cmd == 'candidate' and len(args) >= 2:
        cmd_candidate(args)
    elif cmd == 'provenance' and args:
        cmd_provenance(args)
    elif cmd == 'lint' and args:
        cmd_lint(args)
    else:
        print(__doc__)
        return 2
    print(f'\n{"FAILED " + str(len(FAILS)) if FAILS else "OK"}')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
