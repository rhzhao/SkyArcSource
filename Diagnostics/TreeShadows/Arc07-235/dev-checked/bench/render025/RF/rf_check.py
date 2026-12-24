"""render025 · RF · Rust-GPU 组契约检查（只读，纯 CPU，标准库）。

不编译 Metal、不碰 GPU/设备/git，不写任何文件（结果打印到 stdout，自行重定向到本人目录）。

  python3 -B rf_check.py baseline                 核对 A1 基线哈希、P/Q 窗口、跨时段一致性
  python3 -B rf_check.py graph                    P/Q 目标函数的调用者与可达入口（影响范围）
  python3 -B rf_check.py candidate P|Q PATCH.py [--gen MECH.metal] [--prefix skyarc_rgpu_]
                                                  对四份（另报 night/apple）基线执行 apply 并核边界
  python3 -B rf_check.py provenance DIR [--builder-lock FILE]
                                                  核 SHA256SUMS、SPIR-V 头、provenance.txt 锁定项
  python3 -B rf_check.py shared-audit             共享工具链在冻结后有无被写入
  python3 -B rf_check.py selftest                 用内存里的合格/违规样本验证本检查器

退出码 0 = 全部硬性项通过；1 = 有 FAIL。WARN 不改变退出码，但须在交接单说明。
"""
import hashlib
import importlib.util
import re
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
D = Path('/Volumes/SkyArcStorage/Diagnostics/Materials211')
LIB = Path('/Volumes/SkyArcStorage/Library/render013')
BASE = D / 'baseline'
# 主线程 integrate.py exchange211 只交换这四份；night 是 iOS night_town 回退 PSO，apple 是关 RT 库。
FOUR = ['hardware', 'clear_dusk', 'daylight', 'nocturnal']
EXTRA = ['night', 'apple']
GROUPS = {
    'P': ('kovik_pane', 'kovik_rooms'),
    'Q': ('packet', 'swell'),
}
# 冻结窗口（首个目标函数起，到第二个目标函数结束）在四份 + night 中逐字相同。
WINDOW_SHA = {
    'P': 'd29cbe917e58e68c',
    'Q': 'a88bc14ff1ee250b',
}
SPIRV_CROSS_SHA = 'aa02be3ae4e25f0146fded99c1bc4b58c229501cb3fed5670975fdae685768d7'
RGPU_GENERATOR = 0x000F0000  # rspirv (tool id 15), as in render020 slope_albedo.spv built by Rust-GPU 0.9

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
    return cond


def sha(b):
    if isinstance(b, str):
        b = b.encode()
    return hashlib.sha256(b).hexdigest()


def functions(text):
    """Top-level function definitions by brace matching. Yields (name, start, end, header, body).

    Handles Naga (`) {`) and SPIRV-Cross (Allman, optional `static ...` line) styles.
    Structs, constants and preprocessor lines are skipped.
    """
    out = []
    i, n = 0, len(text)
    while i < n:
        j = text.find('\n', i)
        j = n if j < 0 else j
        line = text[i:j]
        if (not line or line[0] in ' \t}#/' or line.startswith(('struct ', 'constant ', 'using ', 'typedef ', 'template'))
                or line.rstrip().endswith(';')):
            i = j + 1
            continue
        brace = text.find('{', i)
        semi = text.find(';', i)
        paren = text.find('(', i)
        if brace < 0 or paren < 0 or paren > brace or (0 <= semi < paren):
            i = j + 1
            continue
        header = text[i:brace]
        if header.count('(') != header.count(')'):
            i = j + 1
            continue
        depth, k = 0, brace
        while k < n:
            c = text[k]
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        end = k + 1
        if text[end:end + 1] == '\n':
            end += 1
        name, _ = signature(header)
        if name:
            out.append((name, i, end, header, text[brace:k + 1]))
        i = end
    return out


def signature(header):
    """(name, [param names]) from a definition header; the parameter list is the last (...) group."""
    h = re.sub(r'__attribute__\(\([^)]*\)\)', '', header).rstrip()
    if not h.endswith(')'):
        return None, []
    depth, k = 0, len(h) - 1
    while k >= 0:
        depth += (h[k] == ')') - (h[k] == '(')
        if depth == 0:
            break
        k -= 1
    m = re.search(r'([A-Za-z_]\w*)\s*$', h[:k])
    if not m:
        return None, []
    params, depth, cur = [], 0, ''
    for c in h[k + 1:-1]:
        depth += (c in '(<[') - (c in ')>]')
        if c == ',' and depth == 0:
            params.append(cur)
            cur = ''
        else:
            cur += c
    params.append(cur)
    names = [re.search(r'([A-Za-z_]\w*)\s*(?:\[\[.*)?$', x.strip()) for x in params if x.strip()]
    return m.group(1), [n.group(1) for n in names if n]


def window(text, group):
    a, b = GROUPS[group]
    fs = {name: (s, e) for name, s, e, _, _ in functions(text) if name in (a, b)}
    assert set(fs) == {a, b}, f'{group}: 目标函数缺失 {sorted(fs)}'
    assert fs[a][0] < fs[b][0], f'{group}: 目标函数次序变化'
    return fs[a][0], fs[b][1]


def load(name):
    return (BASE / f'{name}.metal').read_text()


def cmd_baseline():
    listed = dict(reversed(l.split()) for l in (D / 'A1.sha256').read_text().splitlines())
    for n in FOUR + EXTRA:
        need(sha((BASE / f'{n}.metal').read_bytes()) == listed[f'{n}.metal'], f'baseline/{n}.metal 与 A1.sha256 一致')
    for g in GROUPS:
        wins = {}
        for n in FOUR + EXTRA:
            t = load(n)
            s, e = window(t, g)
            wins[n] = sha(t[s:e])[:16]
            inner = [f[0] for f in functions(t[s:e])]
            if inner != list(GROUPS[g]):
                fail(f'{g}/{n}: 窗口内应只有 {GROUPS[g]}，实得 {inner}')
        print(f'INFO {g} 窗口 sha256[:16] {wins}')
        need(len({wins[n] for n in FOUR + ["night"]}) == 1, f'{g}: 四份 + night 的目标窗口逐字相同（时段专用化未触及）')
        need(wins['hardware'] == WINDOW_SHA[g], f'{g}: 窗口哈希等于冻结值 {WINDOW_SHA[g]}')
        if wins['apple'] != wins['hardware']:
            warn(f'{g}: apple.metal 窗口文本不同（仅 Naga 后缀编号），按 Contract 不在语言组范围，关 RT 走原路径')
        t = load('hardware')
        s, e = window(t, g)
        w = t[s:e]
        need(' g.' not in w and '(g' not in w and ', g' not in w, f'{g}: 窗口不读 Globals，时段常量替换计数（35/40/7）不受影响')
        need('.sample(' not in w and 'intersect' not in w and 'dfdx' not in w and 'fwidth' not in w,
             f'{g}: 窗口内无直接采样、求交、导数调用')
        print(f'INFO {g} noise( 次数 {w.count("noise(")}，行数 {w.count(chr(10))}')
    t = load('hardware')
    need(t.count('tracer.intersect(') == 5, 'hardware: tracer.intersect( = 5（pipeline.rs experiment 断言值）')
    return 0


def graph(text):
    fs = functions(text)
    names = {f[0] for f in fs}
    calls = {}
    entries = set()
    for name, _, _, header, body in fs:
        calls[name] = {c for c in re.findall(r'\b([A-Za-z_]\w*)\(', body) if c in names and c != name}
        if '[[' in header:
            entries.add(name)
    return calls, entries


def reach(calls, entries, target):
    callers = {}
    for f, cs in calls.items():
        for c in cs:
            callers.setdefault(c, set()).add(f)
    seen, todo = set(), [target]
    while todo:
        x = todo.pop()
        for c in callers.get(x, ()):
            if c not in seen:
                seen.add(c)
                todo.append(c)
    return sorted(callers.get(target, ())), sorted(seen & entries), sorted(seen - entries)


def cmd_graph():
    ref = None
    for n in FOUR + EXTRA:
        calls, entries = graph(load(n))
        rows = {}
        for g, targets in GROUPS.items():
            for t in targets:
                direct, eps, mid = reach(calls, entries, t)
                rows[t] = (direct, eps, mid)
        if n == 'hardware':
            ref = rows
            for t, (direct, eps, mid) in rows.items():
                print(f'{t}\n  直接调用者: {direct}\n  中间函数: {mid}\n  可达入口: {eps}')
        else:
            (ok if rows == ref else warn)(f'{n}: 调用图与 hardware {"相同" if rows == ref else "不同"}')
    return 0


BANNED = [
    (r'\bhalf[234]?\b|\bfloat16_t\b|\bshort\b', 'FAIL', '非 FP32 类型（语言组仅 FP32）'),
    (r'\[\[', 'FAIL', '新增属性/绑定'),
    (r'\.sample\(|\.read\(|\.gather\(', 'FAIL', '直接纹理访问'),
    (r'intersect|acceleration_structure', 'FAIL', '求交'),
    (r'\bdfdx\b|\bdfdy\b|\bfwidth\b', 'FAIL', '导数'),
    (r'\bdiscard', 'FAIL', 'discard'),
    (r'^\s*#|using namespace', 'FAIL', '预处理/命名空间指令（Naga 整份文本无 using namespace metal）'),
    (r'(?<![\w.])g\.', 'FAIL', '读取 Globals（会绕过时段专用化）'),
    (r'\bfast::', 'WARN', 'fast:: 内建（基线用 metal:: 精确版，属精度变化，须逐项说明）'),
    (r'\bfma\(', 'WARN', '显式 fma（基线由编译器决定是否收缩，结果可能差 1 ULP 以上，须说明）'),
    (r'noinline', 'WARN', 'noinline 仅为机械提取而设，生产候选应去除'),
    (r'\bprecise::', 'WARN', 'precise:: 内建与基线默认不同，须说明'),
]


def canon(fn_text, fnames):
    """Token form that ignores exactly the permitted ABI adaptation: function and parameter
    names, metal:: qualification, static/inline/noinline, whitespace and comments."""
    t = re.sub(r'//[^\n]*', '', fn_text)
    _, params = signature(t[:t.index('{')])
    for i, p_ in enumerate(params):
        t = re.sub(r'(?<![\w.])' + re.escape(p_) + r'(?!\w)', f'\x01{i}\x02', t)
    t = t.replace('metal::', '')
    t = re.sub(r'__attribute__\(\(noinline\)\)', '', t)
    t = re.sub(r'\b(static|inline)\b', '', t)
    for f in sorted(fnames, key=len, reverse=True):
        t = re.sub(r'(?<![\w])' + re.escape(f) + r'(?=\()', 'F', t)
    return re.sub(r'\s+', '', t)


def check_window(group, base, out, label, prefix, mech):
    bs, be = window(base, group)
    pre, post = base[:bs], base[be:]
    if not need(out.startswith(pre) and out.endswith(post) and len(out) >= len(pre) + len(post),
                f'{label}: 目标窗口之外逐字不变（含全部调用点、绑定、入口、求交、时段专用化）'):
        return None
    w = out[len(pre):len(out) - len(post)]
    bw = base[bs:be]
    need(w != bw, f'{label}: 有实际代码变化')
    bf = {f[0]: f for f in functions(bw)}
    of = functions(w)
    onames = [f[0] for f in of]
    covered = ''.join(w[f[1]:f[2]] for f in of)
    stray = w
    for f in of:
        stray = stray.replace(w[f[1]:f[2]], '', 1)
    stray = re.sub(r'//[^\n]*', '', stray).strip()
    need(not stray, f'{label}: 窗口内除函数与注释外无其他顶层内容' + (f'（残留 {stray[:60]!r}）' if stray else ''))
    for t in GROUPS[group]:
        if not need(onames.count(t) == 1, f'{label}: {t} 定义唯一'):
            continue
        f = next(x for x in of if x[0] == t)
        need(f[3] == bf[t][3], f'{label}: {t} 签名逐字不变')
    helpers = [f for f in of if f[0] not in GROUPS[group]]
    for h in helpers:
        need(h[0].startswith(prefix), f'{label}: 辅助函数 {h[0]} 使用专用前缀 {prefix}')
        need(not re.search(r'(?<![\w])' + re.escape(h[0]) + r'(?![\w])', base), f'{label}: {h[0]} 不与基线标识符冲突')
    if group == 'P':
        cut = '\n    float level = '
        b_rooms = bw[bf['kovik_rooms'][1]:bf['kovik_rooms'][2]]
        o = [x for x in of if x[0] == 'kovik_rooms']
        if o:
            o_rooms = w[o[0][1]:o[0][2]]
            head = b_rooms.split(cut)[0]
            need(b_rooms.count(cut) == 1 and o_rooms.startswith(head + '\n'),
                 f'{label}: kovik_rooms 自函数头至第二次 noise 逐字不变（UV、窗格 aa、cover、两次噪声保持原样）')
            need(o_rooms.count('noise(') == 2, f'{label}: kovik_rooms 内 noise( 仍为 2 次')
        need(sum(w[x[1]:x[2]].count('noise(') for x in helpers) == 0, f'{label}: 辅助函数不调用 noise')
    if group == 'Q':
        calls = re.findall(r'\bpacket\(', ''.join(x[4] for x in of))
        print(f'INFO {label}: 窗口内 packet( 调用 {len(calls)} 次（基线 2）；窗口外 landscape 另有 1 次直接调用 packet，'
              '因此 packet 必须保持可独立调用且语义不变')
    changed = '\n'.join(re.sub(r'//.*', '', l) for l in w.split('\n') if l not in set(bw.split('\n')))
    for pat, level, what in BANNED:
        hit = re.search(pat, changed, re.M)
        if hit:
            (fail if level == 'FAIL' else warn)(f'{label}: 新增代码含{what}：{hit.group(0)!r}')
    if mech is not None:
        mfs = functions(mech)
        mnames = [f[0] for f in mfs]
        mcanon = {canon(mech[f[1]:f[2]], mnames) for f in mfs}
        hn = [f[0] for f in of]
        matched = 0
        for h in helpers:
            matched += need(canon(w[h[1]:h[2]], hn) in mcanon,
                            f'{label}: {h[0]} 与机械译文中的某函数逐记号一致（仅函数/参数改名、去 noinline/static、加 metal::）')
        for f in of:
            if f[0] in GROUPS[group] and w[f[1]:f[2]] != bw[bf[f[0]][1]:bf[f[0]][2]]:
                if canon(w[f[1]:f[2]], hn) in mcanon:
                    matched += 1
                    ok(f'{label}: {f[0]} 函数体即机械译文（仅签名适配）')
                else:
                    body = [l for l in f[4].split('\n')[1:-1] if l not in set(bw.split('\n'))]
                    print(f'INFO {label}: {f[0]} 含 {len(body)} 行手写胶水，须人工核对只做转调: ' + ' | '.join(x.strip() for x in body)[:200])
        need(matched > 0, f'{label}: Rust-GPU 候选至少有一个函数来自机械译文')
    return sha(w)[:16]


def run_candidate(group, apply_fn, prefix, mech, label=''):
    win = {}
    for n in FOUR + EXTRA:
        base = load(n)
        tag = f'{label}{group}/{n}'
        try:
            out = apply_fn(base)
        except Exception as e:  # noqa: BLE001
            if n in EXTRA:
                print(f'INFO {tag}: apply 拒绝（{type(e).__name__}: {str(e)[:80]}）。{n} 不在四份范围，'
                      '保持原路径即可，须在交接单写明')
                continue
            fail(f'{tag}: apply 抛出 {type(e).__name__}: {str(e)[:120]}')
            continue
        if not need(isinstance(out, str), f'{tag}: apply(src: str) -> str'):
            continue
        need(apply_fn(base) == out, f'{tag}: 结果确定（同输入两次输出相同）')
        try:
            again = apply_fn(out)
            need(False, f'{tag}: 重复注入应被拒绝（第二次 apply 返回了{"相同" if again == out else "不同"}文本）')
        except Exception as e:  # noqa: BLE001
            ok(f'{tag}: 重复注入被拒绝（{type(e).__name__}）')
        if n in FOUR:
            win[n] = check_window(group, base, out, tag, prefix, mech)
        else:
            h = check_window(group, base, out, tag, prefix, None)
            print(f'INFO {tag}: 可应用，窗口 {h}。是否随四份一并接入由主线程决定')
    if len(win) == len(FOUR) and all(win.values()):
        need(len(set(win.values())) == 1, f'{label}{group}: 四份独立基线得到同一份窗口文本 {sorted(set(win.values()))}')
    return win


def cmd_candidate(args):
    group, patch = args[0], Path(args[1]).resolve()
    prefix = args[args.index('--prefix') + 1] if '--prefix' in args else 'skyarc_rgpu_'
    mech = Path(args[args.index('--gen') + 1]).read_text() if '--gen' in args else None
    if mech is None and prefix == 'skyarc_rgpu_':
        warn('未给 --gen 机械译文，来源一致性未核')
    print(f'INFO patch.py sha256 {sha(patch.read_bytes())}')
    spec = importlib.util.spec_from_file_location('rf_candidate_' + group, patch)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    run_candidate(group, mod.apply, prefix, mech)
    return 0


def cmd_provenance(args):
    d = Path(args[0]).resolve()
    sums = d / 'SHA256SUMS'
    if need(sums.is_file(), 'SHA256SUMS 存在'):
        for line in sums.read_text().splitlines():
            digest, name = line.split(None, 1)
            p = d / name.strip().lstrip('*')
            need(p.is_file() and sha(p.read_bytes()) == digest, f'{name.strip()} 哈希与清单一致')
    spvs = sorted(d.rglob('*.spv'))
    need(bool(spvs), '保留原始 .spv')
    for p in spvs:
        b = p.read_bytes()
        magic, version, generator, bound, _ = struct.unpack('<5I', b[:20])
        need(magic == 0x07230203, f'{p.name}: SPIR-V magic')
        print(f'INFO {p.name}: version {version >> 16 & 255}.{version >> 8 & 255} generator 0x{generator:08x} bound {bound} '
              f'sha256 {sha(b)}')
        (ok if generator >> 16 == RGPU_GENERATOR >> 16 else warn)(
            f'{p.name}: generator 工具号 {generator >> 16}（Rust-GPU/rspirv 期望 {RGPU_GENERATOR >> 16}）')
        if b'half' in b:
            warn(f'{p.name}: 含 half 字样，核对精度')
        # OpTypeFloat (opcode 22) widths: FP32 only.
        words = struct.unpack(f'<{len(b) // 4}I', b[:len(b) // 4 * 4])
        i, widths, contract = 5, set(), 0
        while i < len(words):
            wc, op = words[i] >> 16, words[i] & 0xFFFF
            if wc == 0:
                break
            if op == 22:
                widths.add(words[i + 2])
            if op == 71 and wc >= 3 and words[i + 2] == 42:  # OpDecorate NoContraction
                contract += 1
            i += wc
        need(widths <= {32}, f'{p.name}: OpTypeFloat 位宽 {sorted(widths)} 仅 32')
        print(f'INFO {p.name}: NoContraction 修饰 {contract} 处（0 表示 Metal 编译器可自由收缩成 fma，与 Naga 基线同等待遇）')
    msl = sorted(d.rglob('*.metal'))
    need(bool(msl), '保留机械译文 .metal')
    by = {}
    for p in msl:
        by.setdefault(re.sub(r'(\.|/)?(macos|ios)(\.|/)?', '', str(p.relative_to(d))), []).append(p)
    for k, ps in by.items():
        if len(ps) == 2:
            (ok if ps[0].read_bytes() == ps[1].read_bytes() else warn)(f'{k}: macos 与 ios 译文逐字{"相同" if ps[0].read_bytes() == ps[1].read_bytes() else "不同，须分别适配"}')
    prov = d / 'provenance.txt'
    if need(prov.is_file(), 'provenance.txt 存在'):
        t = prov.read_text()
        need('1.71.0-nightly' in t and '2023-05-26' in t, 'rustc = 1.71.0-nightly (2023-05-26)，即 nightly-2023-05-27')
        need('0.9.0' in t, 'spirv-builder 0.9.0')
        need(SPIRV_CROSS_SHA in t, 'SPIRV-Cross 二进制哈希为 render013 锁定值')
        need('metal_compile=none' in t or 'metal_compile=none' in t.replace(' ', ''), '未做 Metal 编译（归主线程）')
    need(sha((LIB / 'spirv-cross/bin/spirv-cross').read_bytes()) == SPIRV_CROSS_SHA, '当前共享 SPIRV-Cross 二进制未变')
    if '--builder-lock' in args:
        lock = Path(args[args.index('--builder-lock') + 1]).read_bytes()
        ref = (Path(__file__).resolve().parents[2] / 'render013/rust-gpu/builder/Cargo.lock').read_bytes()
        need(lock == ref, '私有 builder 的 Cargo.lock 与 render013 逐字相同')
    return 0


def cmd_shared_audit():
    ref = (D / 'HEAD').stat().st_mtime
    newer = []
    for p in LIB.rglob('*'):
        try:
            st = p.lstat()
        except OSError:
            continue
        if st.st_mtime > ref and not p.is_dir():
            newer.append(p)
    print(f'INFO 冻结时间戳取 {D / "HEAD"}，共享工具链 {LIB}')
    if newer:
        for p in newer[:40]:
            print('  ', p.relative_to(LIB))
        fail(f'共享工具链在冻结后有 {len(newer)} 个文件被写入')
    else:
        ok('共享工具链在冻结后无文件被写入')
    return 0


def cmd_selftest():
    global FAILS
    results = []

    def expect(name, group, fn, prefix, want_fail):
        global FAILS
        FAILS = []
        print(f'--- {name}')
        run_candidate(group, fn, prefix, None, label=f'[{name}] ')
        got = bool(FAILS)
        results.append((name, got == want_fail))

    P_OLD = ("    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);\n"
             "    return (metal::mix(shade_4 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);\n")
    HELP = ("static metal::float3 skyarc_rgpu_selftest(metal::float3 a, float m, float b) {\n"
            "    return (metal::mix(a, metal::float3(0.34, 0.227, 0.163), b) * m) * metal::mix(1.04, 0.21, b);\n}\n\n")

    def good(src):
        assert 'skyarc_rgpu_selftest' not in src
        assert src.count(P_OLD) == 1 and src.count('metal::float4 kovik_pane(\n') == 1
        s = src.replace(P_OLD, "    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);\n"
                               "    return skyarc_rgpu_selftest(shade_4 * level, mask_2, blur);\n")
        return s.replace('metal::float4 kovik_pane(\n', HELP + 'metal::float4 kovik_pane(\n')

    def helper_outside(src):
        assert 'skyarc_rgpu_selftest' not in src
        s = good(src).replace(HELP, '')
        return s.replace('metal::float3 packet(\n', HELP + 'metal::float3 packet(\n')

    def touches_noise(src):
        return good(src).replace('metal::float2(311.0, 151.0)', 'metal::float2(311.0, 152.0)')

    def reads_globals(src):
        return good(src).replace('metal::mix(1.04, 0.21, b);', 'metal::mix(1.04, 0.21, b) * g.sun.w;')

    def idempotent(src):
        return src if 'skyarc_rgpu_selftest' in src else good(src)

    def halfp(src):
        return good(src).replace('float m, float b) {', 'half m, float b) {')

    expect('合格样本', 'P', good, 'skyarc_rgpu_', False)
    expect('辅助函数放在窗口外', 'P', helper_outside, 'skyarc_rgpu_', True)
    expect('改动噪声种子', 'P', touches_noise, 'skyarc_rgpu_', True)
    expect('读取 Globals', 'P', reads_globals, 'skyarc_rgpu_', True)
    expect('重复注入不拒绝', 'P', idempotent, 'skyarc_rgpu_', True)
    expect('混入 half', 'P', halfp, 'skyarc_rgpu_', True)
    expect('前缀不符', 'P', good, 'skyarc_hand_', True)
    FAILS = []
    print('=== selftest')
    for name, good_ in results:
        need(good_, f'检查器对「{name}」判定符合预期')
    return 0


def main(argv):
    if not (D / 'baseline').is_dir():
        print('SkyArcStorage 未挂载：先从工作区根运行 ./SkyArc-Mount.command', file=sys.stderr)
        return 2
    cmd, args = (argv[1] if len(argv) > 1 else ''), argv[2:]
    table = {'baseline': cmd_baseline, 'graph': cmd_graph, 'shared-audit': cmd_shared_audit, 'selftest': cmd_selftest}
    if cmd in table:
        table[cmd]()
    elif cmd == 'candidate' and len(args) >= 2 and args[0] in GROUPS:
        cmd_candidate(args)
    elif cmd == 'provenance' and args:
        cmd_provenance(args)
    else:
        print(__doc__)
        return 2
    print(f'\n{"FAILED " + str(len(FAILS)) if FAILS else "OK"}')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
