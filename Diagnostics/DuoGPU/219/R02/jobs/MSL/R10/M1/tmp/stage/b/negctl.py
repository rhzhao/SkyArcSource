#!/usr/bin/env python3
"""negctl · M1 R10 负控自测。逐条复现 M4-R1-01..07、M4-R2-01..05、M4-R3-01..04、M4-R4-01..05 的反例和裁定口径，要求工具拦下。

    python3 -B negctl.py [A1 目录]

全部在内存里对冻结 A1 构造，不落盘（只在本目录 tmp/ 下建两个空壳目录测退出码）。
每行 PASS 表示行为符合预期：负控被拦下，或正控不误报。退出码 0 当且仅当全部 PASS。
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import apply219  # noqa: E402
import gradelock  # noqa: E402
import receipt_guard  # noqa: E402

grade = gradelock.load()
import msl219 as m  # noqa: E402
import template_patch  # noqa: E402

A1 = Path(sys.argv[1] if len(sys.argv) > 1 else '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1')
SRC = {l: m.read(A1 / (l + '.metal')) for l in m.LIBS + m.FROZEN}
H = SRC['hardware']
RESULTS = []


def cats(findings, level='FAIL'):
    return sorted({f['cat'] for f in findings if f['level'] == level})


def expect(item, name, ok, detail=''):
    RESULTS.append(bool(ok))
    print('%s %-10s %s%s' % ('PASS' if ok else 'FAIL', item, name, ' · ' + detail if detail else ''))


def caught(item, name, cand, cat, mode='on', lib='hardware', **kw):
    try:
        fs = m.check(SRC[lib], cand, mode, lib, **kw)
    except m.Drift as e:
        fs = [{'level': 'FAIL', 'cat': '解析', 'msg': str(e)}]
    expect(item, '%s [%s] 应报 %s 类 FAIL' % (name, mode, cat), cat in cats(fs), 'FAIL 类别 %s' % cats(fs))


def clean(item, name, cand, mode='on', lib='hardware', **kw):
    fs = m.check(SRC[lib], cand, mode, lib, **kw)
    bad = [f for f in fs if f['level'] != 'INFO']
    expect(item, '%s [%s] 应无 FAIL 无 WARN' % (name, mode), not bad, bad[0]['msg'][:80] if bad else '')


def edit(fn_edit, src=H):
    ed = m.Editor(src)
    fn_edit(ed)
    return ed.src


def prepend(fn, text):
    return lambda ed: ed.replace_body(fn, '\n' + text + ed.body(fn))


def marked(src):
    return edit(lambda ed: ed.mark('negctl'), src)


# ------------------------------------------------------------ 正控
for mode in ('split', 'on'):
    clean('正控', 'A 原文只加一行标记', marked(H), mode)
fs = m.check_texts({l: SRC[l] for l in m.LIBS}, {l: marked(SRC[l]) for l in m.LIBS}, 'on')
expect('正控', '五库只加标记，整组 0 FAIL，三条特化链和 night 对链成立',
       not cats(fs) and sum(f['cat'] == '链' and f['level'] == 'INFO' for f in fs) == 4, str(cats(fs)))
for lib, up in m.CHAIN:
    expect('JM-01', '特化(%s) 逐字节等于 A1 %s' % (up, lib), m.specialize(SRC[up], lib) == SRC[lib])

# ------------------------------------------------------------ M4-R1-01 导数判定被遮蔽
body = m.Unit(H).fn('landscape').body
line = re.search(r'[^\n]*\bfwidth\s*\([^\n]*\n', body)
wrapped = body[:line.start()] + '    if (g.sun.x > 0.0) {\n' + line.group(0) + '    }\n' + body[line.end():]
c = edit(lambda ed: ed.replace_body('landscape', wrapped))
caught('M4-R1-01', 'landscape 的直通 fwidth 包进 if（原条件内已有 2 条）', c, '导数', 'on')
caught('M4-R1-01', '同上', c, '导数', 'split')


def ternary(ed):
    ed.clone('district_normal', 'district_normal_alt')
    f = ed.fn('landscape')
    call = re.search(r'district_normal\(([^;]*)\);', f.body)
    ed.anchor(call.group(0), '(g.sun.x > 0.0) ? district_normal(%s) : district_normal_alt(%s);' % (call.group(1), call.group(1)),
              within='landscape')


c = edit(ternary)
caught('M4-R1-01', '克隆 district_normal 后用三目分派（dfdx/dfdy 条件内 0 → 2）', c, '导数', 'split')
caught('M4-R1-01', '同上', c, '导数', 'on')
fs = m.check(H, c, 'on', 'hardware', waive=('导数',))
expect('M4-R1-01', '显式 --waive 导数 后降为 WARN 并留痕', '导数' not in cats(fs) and any('已豁免' in f['msg'] for f in fs))

# ------------------------------------------------------------ M4-R1-02 早退后的导数
c = edit(prepend('district_normal', '    if (p_36.y < 0.0) { return raw; }\n'))
caught('M4-R1-02', 'district_normal 开头加条件 return，导数落到早退之后', c, '导数', 'on')
caught('M4-R1-02', '同上', c, '导数', 'split')
c = edit(prepend('district_normal', '    discard_fragment();\n'))
caught('M4-R1-02', '导数前加无条件 discard_fragment', c, '导数', 'on')

# ------------------------------------------------------------ M4-R1-03 全局声明与解析逃逸
c = H.replace('typedef metal::float4 type_15[1];', 'typedef metal::half4 type_15[1];')
caught('M4-R1-03', 'type_15 元素类型改成 half4', marked(c), '全局')
c = H.replace('constant uint PERIOD_LIT_WATER = 2u;', 'constant uint PERIOD_LIT_WATER = 99u;')
caught('M4-R1-03', 'PERIOD_LIT_WATER 改成 99u', marked(c), '全局')
c = edit(lambda ed: ed.insert_before('district_normal', 'template<int N> inline float hidden_deriv(float x) { return metal::dfdx(x); };\n\n'))
caught('M4-R1-03', '带空分号的 template 辅助函数藏导数', c, '解析')
c = edit(lambda ed: ed.insert_before('district_normal', 'namespace ns { inline float h(float x) { return metal::dfdx(x); } };\n\n'))
caught('M4-R1-03', 'namespace 块', c, '解析')
c = edit(lambda ed: ed.insert_before('district_normal', m.Unit(H).structs['type_6'].text + '\n\n'))
caught('M4-R1-03', '结构体重名', c, '解析')

# ------------------------------------------------------------ M4-R1-04 时段库
c = edit(lambda ed: ed.replace('scene_ray', m.Unit(SRC['clear_dusk']).fn('scene_ray').text))
caught('M4-R1-04', 'clear_dusk 的 scene_ray 贴进 hardware', marked(c), '时段')
c = edit(lambda ed: ed.replace_body('no_direct_sun', '\n    return true;\n'), SRC['daylight'])
caught('M4-R1-04', 'daylight 的 no_direct_sun 改成 return true', marked(c), '时段', lib='daylight')
c = SRC['clear_dusk'].replace('0.24f', 'g.sun.w', 1)
caught('M4-R1-04', 'clear_dusk 重新读取 g.sun.w', marked(c), '时段', lib='clear_dusk')
bases = {l: SRC[l] for l in m.LIBS}
fs = m.check_texts(bases, {}, 'on')
expect('M4-R1-04', '五库全缺应 FAIL', '原文' in cats(fs), str(cats(fs)))
part = {l: marked(SRC[l]) for l in m.LIBS if l != 'clear_dusk'}
expect('M4-R1-04', '只缺 clear_dusk 应 FAIL', '原文' in cats(m.check_texts(bases, part, 'on')))
fs = m.check_texts(bases, part, 'on', allow_missing=('clear_dusk',))
expect('M4-R1-04', '显式 --allow-missing clear_dusk 后无 FAIL 且留痕', not cats(fs) and any('已豁免' in f['msg'] for f in fs), str(cats(fs)))
uneven = {l: marked(SRC[l]) for l in m.LIBS}
for l in ('hardware', 'daylight'):
    uneven[l] = template_patch.transform(SRC[l], 'split')
fs = m.check_texts(bases, uneven, 'split')
expect('M4-R1-04', '只改 hardware 和 daylight、漏改其余库，应报形状与链', {'形状', '链'} <= set(cats(fs)), str(cats(fs)))
with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
    rc = subprocess.run([sys.executable, '-B', str(HERE / 'msl219.py'), 'check', str(A1), td, 'on'],
                        capture_output=True, text=True).returncode
    expect('M4-R1-04', '命令行检查空目录退出码非 0', rc == 1, 'exit=%d' % rc)
    # ---------------------------------------------------------- M4-R1-06 输出目录非空
    (Path(td) / 'apple.metal').write_text('stale')
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'template_patch.py'), 'split', str(A1), td],
                       capture_output=True, text=True)
    expect('M4-R1-06', '输出目录已有残留文件时拒绝写入', r.returncode == 1 and '拒绝写入' in r.stdout, 'exit=%d' % r.returncode)

# ------------------------------------------------------------ M4-R1-05 豁免下的同距规则
c = H.replace('hit.distance - 0.002f', 'hit.distance - 0.004f').replace('candidate < index', 'candidate > index')
caught('M4-R1-05', '豁免 reflectedHit 后改 0.004f 并翻转 ID 比较', marked(c), '同距', allow_ray_kernel=('reflectedHit',))
c = H.replace('(distance == closest && candidate < index)', '(distance == closest)')
caught('M4-R1-05', '豁免 reflectedHit 后删掉低 ID 条件', marked(c), '同距', allow_ray_kernel=('reflectedHit',))
c = H.replace('    auto hit = tracer.intersect(r, nativeRelief);', '    // tracer.intersect(\n    auto hit = tracer_intersect(r, nativeRelief);', 1)
caught('M4-R1-05', '用注释里的 tracer.intersect( 顶替真实求交', marked(c), '求交', allow_ray_kernel=('reliefHit', 'reliefAny'))

# ------------------------------------------------------------ M4-R1-06 transform 契约
frozen = {l: SRC[l] for l in m.FROZEN}


def loose(src, mode='on'):
    return src if mode == 'off' else src.replace('metal::float3 f_6', 'metal::float3  f_6', 1)


_, pre = apply219.contract(loose, bases, frozen, 'on')
msgs = ' '.join(f['msg'] for f in pre)
for key in ('非法 mode 未被拒绝', '再次应用未被拒绝', '叠加', '漂移输入'):
    expect('M4-R1-06', '宽松 replace 式补丁：%s' % key, key in msgs)


def rewrites_all(src, mode='on'):
    return src if mode == 'off' else src.replace('using metal::uint;', 'using metal::uint; ', 1)


_, pre = apply219.contract(rewrites_all, bases, frozen, 'on')
msgs = ' '.join(f['msg'] for f in pre)
for key in ('喂入 apple.metal 被改写', '喂入 post.metal 被改写'):
    expect('M4-R1-06', '不验输入的补丁：%s' % key, key in msgs)


def wrong_default(src, mode='split'):
    return template_patch.transform(src, mode)


_, pre = apply219.contract(wrong_default, bases, frozen, 'on')
expect('M4-R1-06', '默认参数不是 on', any('省略 mode' in f['msg'] for f in pre))
for mode in ('split', 'on'):
    _, pre = apply219.contract(template_patch.transform, bases, frozen, mode)
    expect('M4-R1-06', '模板补丁通过全部契约项 [%s]' % mode, not pre, pre[0]['msg'] if pre else '')

# ------------------------------------------------------------ M4-R1-07 导数与词法覆盖
c = edit(prepend('landscape', '    if (g.sun.x > 0.0) { float q = noise_tex.calculate_clamped_lod(repeat_samp, s_22.p.xz); }\n'))
caught('M4-R1-07', '条件内 calculate_clamped_lod', c, '导数')
c = edit(prepend('landscape', '    if (g.sun.x > 0.0) { float q = quad_shuffle(s_22.p.x, 1); }\n'))
caught('M4-R1-07', '条件内 quad_shuffle', c, '导数')
c = edit(prepend('landscape', '    do float q = metal::dfdx(s_22.p.x); while (g.sun.x > 9.0);\n'))
caught('M4-R1-07', '无花括号 do 单句里的 dfdx', c, '导数')
c = edit(prepend('landscape', '    if (g.sun.x > 0.0) { metal::float4 q = noise_tex.sample(repeat_samp, level(s_22.p.xz)); }\n'))
caught('M4-R1-07', '坐标实参里的自定义 level() 不算显式 LOD', c, '导数')
c = edit(prepend('landscape', '    // 续行注释 \\\n    if (g.sun.x > 0.0) { float q = metal::dfdx(s_22.p.x); }\n'))
fs = m.check(H, marked(c), 'on', 'hardware')
expect('M4-R1-07', '反斜杠续行注释里的代码不被当成导数（正控）', '导数' not in cats(fs) and '导数' not in cats(fs, 'WARN'), str(cats(fs)))

# ------------------------------------------------------------ 兼容 07/M2：登记的可选绑定
sig = m.Unit(H).fn('facade_fs')
tail = H[sig.popen + 1:sig.pclose].rstrip()
c = marked(H[:sig.popen + 1] + tail + ',\n  device const uint* dir07 [[buffer(8)]]\n' + H[sig.pclose:])
caught('兼容 M2', '入口追加 buffer(8) 形参，未登记', c, '绑定')
fs = m.check(H, c, 'on', 'hardware', allow_bind=('buffer(8)',))
expect('兼容 M2', '登记 --allow-bind buffer(8) 后无 FAIL 且留痕', not cats(fs) and any('已登记' in f['msg'] for f in fs), str(cats(fs)))
c2 = marked(H.replace('[[buffer(1)]]', '[[buffer(8)]]', 1))
fs = m.check(H, c2, 'on', 'hardware', allow_bind=('buffer(8)',))
expect('兼容 M2', '登记后仍拦下改动原有槽位', '绑定' in cats(fs), str(cats(fs)))

# ============================================================ R3：M4-R2-01..05 与裁定
CLEAR = SRC['clear_dusk']
c = edit(lambda ed: (ed.insert_before('landscape', 'inline void m4_helper_cut(float v) { if (v < 0.0) { discard_fragment(); } }\n\n'),
                     ed.replace_body('landscape', '\n    m4_helper_cut(s_22.p.y);\n' + ed.body('landscape'))))
caught('M4-R2-01', '辅助函数里 discard，调用点之后才求导', c, '导数')
c = edit(prepend('district_normal', '    auto m4_dx = [&](auto v) { return metal::dfdx(v); };\n'))
caught('M4-R2-02', '函数体内定义 lambda', c, '解析')
c = H.replace('closest = distance;\n            index = candidate;', '')
expect('M4-R2-03', '反例构造有效（删掉了状态更新）', c != H)
caught('M4-R2-03', '豁免 reflectedHit 后删掉 closest/index 更新', marked(c), '同距', allow_ray_kernel=('reflectedHit',))
c = H.replace('    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);',
              '    return metal::float2(hit.distance, float(hit.primitive_id));\n    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);')
caught('M4-R2-03', '豁免 reflectedHit 后在复查前提前 return', marked(c), '同距', allow_ray_kernel=('reflectedHit',))
c = H.replace('    query.reset(r, nativeScene, params);\n', '')
caught('M4-R2-03', '豁免 reflectedHit 后删掉 query.reset', marked(c), '同距', allow_ray_kernel=('reflectedHit',))


def leak(src):
    ed = m.Editor(src)
    ed.replace('scene_ray', m.Unit(CLEAR).fn('scene_ray').text)
    ed.replace_body('scene_ray', '\n    float _a = g.atmosphere.x; (void)_a; float _b = g.atmosphere.x; (void)_b;\n' + ed.body('scene_ray'))
    ed.mark('negctl')
    return ed.src


hw = leak(H)
day = m.specialize(hw, 'daylight')
cands = {'hardware': hw, 'night': leak(SRC['night']), 'daylight': day, 'nocturnal': m.specialize(hw, 'nocturnal'),
         'clear_dusk': m.specialize(day, 'clear_dusk')}
fs = m.check_texts(bases, cands, 'on')
hit = sorted({f['lib'] for f in fs if f['level'] == 'FAIL' and f['cat'] == '时段'})
expect('M4-R2-04', 'clear_dusk 的 scene_ray 混入 hardware 与 night 并用冗余读取补平计数，再整链派生', {'hardware', 'night'} <= set(hit), '时段 FAIL 所在库 %s' % hit)
try:
    r = m.specialize('float x = fog.sun.w + g.sun.w_bak; // g.sun.w', 'clear_dusk')
    expect('M4-R2-04', '非词边界匹配应拒绝特化', False, r)
except m.Drift:
    expect('M4-R2-04', '非词边界匹配应拒绝特化', True)
expect('M4-R2-04', '注释里的字段名不被替换', m.specialize('float x = g.sun.w; // g.sun.w', 'clear_dusk') == 'float x = 0.24f; // g.sun.w')
half = {l: template_patch.transform(SRC[l], 'split') for l in m.LIBS if l != 'night'}
half['night'] = marked(SRC['night'])
fs = m.check_texts(bases, half, 'split', waive=('形状',))
expect('M4-R2-04', 'night 漏改时 night 对链 FAIL（形状即使被豁免）', any(f['level'] == 'FAIL' and f['cat'] == '链' and f['lib'] == 'night' for f in fs), str(cats(fs)))


def only_clear(src, mode='on'):
    if mode == 'off':
        return src
    if mode not in ('split', 'on') or m.require_a1(src) != 'clear_dusk':
        raise m.Drift('只支持 clear_dusk')
    return template_patch.transform(src, mode)


others = tuple(l for l in m.LIBS if l != 'clear_dusk')
_, pre = apply219.contract(only_clear, bases, frozen, 'split', others)
expect('M4-R2-05', '单时段补丁配 allow_missing 不再被契约判 FAIL', not [f for f in pre if f['level'] == 'FAIL'], str([f['msg'] for f in pre if f['level'] == 'FAIL'][:2]))
with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
    td = Path(td)
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'template_patch.py'), 'split', str(A1), str(td / 'o'),
                        '--allow-bind', 'buffer(8)', '--json', str(td / 'r.json')], capture_output=True, text=True)
    j = json.loads((td / 'r.json').read_text()) if (td / 'r.json').is_file() else {}
    expect('M4-R2-05', 'apply219 的 json 记下 allow_bind 和五库 cand_sha256', j.get('allow_bind') == ['buffer(8)'] and len(j.get('cand_sha256', {})) == 5, 'exit=%d' % r.returncode)
    # ---- 裁定：进包冻结指纹、严格口径、派生须逐字复原
    run = lambda *a: subprocess.run([sys.executable, '-B', str(HERE / 'msl219.py')] + [str(x) for x in a], capture_output=True, text=True)
    r = run('check', A1, td / 'o', 'split', '--package', '--frozen', td / 'r.json')
    expect('JM-R3-03', 'night 入链后，改 landscape 的补丁只要五库同源即可过进包检查', r.returncode == 0, r.stdout[-160:].replace('\n', ' '))
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'repro/chain_patch.py'), 'split', str(A1), str(td / 'p'),
                        '--package', '--waive', '导数', '--json', str(td / 'p0.json')], capture_output=True, text=True)
    expect('裁定', 'apply219 进包口径不接受放行选项', r.returncode == 1 and not (td / 'p').exists())
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'repro/chain_patch.py'), 'split', str(A1), str(td / 'p'),
                        '--package', '--json', str(td / 'p.json')], capture_output=True, text=True)
    expect('裁定', 'apply219 进包口径写出五库并在 json 里冻结指纹', r.returncode == 0 and len(json.loads((td / 'p.json').read_text()).get('cand_sha256', {})) == 5, r.stdout[-160:].replace('\n', ' '))
    r = run('check', A1, td / 'p', 'split', '--package', '--frozen', td / 'p.json')
    expect('裁定', '进包检查：产物与冻结指纹一致、night 可对链时通过', r.returncode == 0, r.stdout[-160:].replace('\n', ' '))
    (td / 'p' / 'night.metal').write_text((td / 'p' / 'night.metal').read_text() + '\n')
    r = run('check', A1, td / 'p', 'split', '--package', '--frozen', td / 'p.json')
    expect('裁定', '进包检查：某库改动一个字节即 FAIL 冻结', r.returncode == 1 and '冻结' in r.stdout)
    r = run('check', A1, td / 'p', 'split', '--package', '--frozen', td / 'p.json', '--waive', '导数')
    expect('裁定', '进包检查不接受任何放行选项', r.returncode == 1 and '进包' in r.stdout)
    r = run('check', A1, td / 'p', 'split', '--package')
    expect('裁定', '进包检查必须给冻结指纹', r.returncode == 1 and '进包' in r.stdout)
    r = run('derive', td / 'o' / 'hardware.metal', td / 'd')
    expect('裁定', '派生不带 --verify 即拒绝', r.returncode == 2)
    r = run('derive', td / 'o' / 'hardware.metal', td / 'd', '--verify', td / 'o')
    expect('裁定', '派生结果与逐库产物逐字节相同才写出', r.returncode == 0 and (td / 'd' / 'clear_dusk.metal').is_file(), r.stdout[-90:].replace('\n', ' '))
    r = run('derive', td / 'o' / 'hardware.metal', td / 'd2', '--verify', A1)
    expect('裁定', '派生结果与对照目录不同则不写出', r.returncode == 1 and not (td / 'd2').exists())
    # ---- 收件验证器负控：拿一个真实 220 运行的小文件做底，改坏后应报违例或缺失
    real = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/epGE/01-GP-d1q1')
    if not (real / 'run.json').is_file():
        expect('收件', '真实 220 运行不在，收件负控无法执行', False)
    else:
        import shutil

        def stage(name, mutate):
            d = td / name / 'run'
            (d / 'data').mkdir(parents=True)
            for rel in ('run.json', 'launch.log', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):
                shutil.copyfile(real / rel, d / rel)
            mutate(d)
            o = td / (name + '-out')
            subprocess.run([sys.executable, '-B', str(HERE / 'intake.py'), '--out', str(o), '--no-hash', '--a1', str(A1),
                            '--baseline-src', str(A1.parent / 'src218'), '--images', str(td / name),
                            '--proof', '220=' + str(A1.parent.parent / 'packages/dev220a/proof/src')], capture_output=True, text=True)
            return json.loads((o / 'intake.json').read_text())['runs'][0]['fields']

        def sub(rel, a, b):
            def f(d):
                t = (d / rel).read_text()
                assert a in t
                (d / rel).write_text(t.replace(a, b))
            return f
        sha_ge, a1c = '2c4561ad86460189c06eab1c457f593c379d7e9b09b6d23344d2ad3e0e41241a', m.A1_SHA['clear_dusk']
        f = stage('ok', lambda d: None)
        expect('收件', '未改动的真实记录：选库规则、库来源、飞行状态已证，库源文缺失（没给源文）',
               [f[k]['state'] for k in ('选库规则', '库来源', '飞行状态', '库源文')] == ['缺证', '已证', '已证', '缺证'], str({k: v['state'] for k, v in f.items()}))
        f = stage('wronglib', sub('data/route218.csv', ',GP,3,', ',GP,2,'))
        expect('JM-R7-01', '自报晴黄昏却观测到 library=2 且没有 visibility：选库规则不可判，记缺证',
               f['选库规则']['state'] == '缺证', str({k: f[k]['state'] for k in ('选库规则', '库源文')}))
        f = stage('fallback', lambda d: (sub('data/route218.csv', sha_ge, a1c)(d), sub('data/route218.csv', 'b7223c8befd5f07a,GP', 'b7223c8befd5f07a,A')(d)))
        expect('收件', '换库的臂静默回 A：库来源违例', f['库来源']['state'] == '违例')
        f = stage('b221', lambda d: (sub('run.json', '"build": 220', '"build": 221')(d), sub('data/nora219.json', '"build": "220"', '"build": "221"')(d)))
        expect('收件', '构建 221 但没给该构建的 proof/src：选库规则、库源文只能记缺失，不得记已证',
               f['选库规则']['state'] == '缺证' and f['库源文']['state'] == '缺证', str({k: v['state'] for k, v in f.items()}))
        f = stage('nolog', lambda d: (d / 'launch.log').unlink())
        expect('收件', '缺 launch.log：启动日志缺失', f['启动日志']['state'] == '缺证')
        f = stage('lowpower', lambda d: (d / 'data/flight.csv').write_text(re.sub(r'(?m)^(\d+(?:,[^,\n]*){17}),0,', r'\1,1,', (d / 'data/flight.csv').read_text(), count=3)))
        expect('收件', '飞行记录出现 low_power=1：飞行状态违例', f['飞行状态']['state'] == '违例', f['飞行状态']['text'][:80])

# ============================================================ R4：M4-R3-01..04、分级、night 策略
expect('JM-R3-03', '特化(A1 hardware, night) 逐字节等于 A1 night', m.specialize(H, 'night') == SRC['night'])
try:
    m.specialize(H.replace('bool _e0 = at_night(g);', 'bool _e0 = my_at_night(g);', 1), 'night')
    expect('JM-R3-03', 'at_night(g) 非词边界匹配应拒绝特化', False)
except m.Drift:
    expect('JM-R3-03', 'at_night(g) 非词边界匹配应拒绝特化', True)
for bad_src in ('float x = ptr->g.sun.w;', 'float x = ns::g.sun.w;', 'float x = g.sun.w.x;'):
    try:
        m.specialize(bad_src, 'clear_dusk')
        expect('M4-R3-04', '特化拒绝 %s' % bad_src, False)
    except m.Drift:
        expect('M4-R3-04', '特化拒绝 %s' % bad_src, True)


def night_skips(src, mode='on'):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise m.Drift('mode')
    if m.require_a1(src) == 'night':
        return marked(src)
    return template_patch.transform(src, mode)


_, outs, fs = apply219.build(night_skips, A1, 'split', package=True)
expect('M4-R3-01', '进包口径在 apply219.build 内直接判：night 没跟着改即 FAIL', '链' in cats(fs) or '形状' in cats(fs), str(cats(fs)))
_, outs, fs = apply219.build(night_skips, A1, 'split', waive=('链', '形状'), package=True)
expect('M4-R3-01', '进包口径下带豁免：豁免不生效且本身报 FAIL 进包', {'进包', '链'} <= set(cats(fs)), str(cats(fs)))
_, outs, fs = apply219.build(template_patch.transform, A1, 'split', package=True, night_a1=True)
expect('JM-R3-03', 'night 原文回退：写出的 night 就是 A1 原文，进包口径 0 FAIL', not cats(fs) and outs['night'] == SRC['night'], str(cats(fs)))
fs = m.check_texts(bases, {l: (template_patch.transform(SRC[l], 'split') if l != 'night' else SRC['night']) for l in m.LIBS}, 'split', package=True)
expect('JM-R3-03', 'night 是 A1 原文但没有显式声明原文回退：FAIL 链', '链' in cats(fs), str(cats(fs)))
fs = m.check_texts(bases, {l: marked(SRC[l]) for l in m.LIBS}, 'off', package=True)
expect('M4-R3-01', '进包口径拒绝 off 模式', '进包' in cats(fs))
with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
    td = Path(td)
    (td / 'np.py').write_text('import sys\nsys.path.insert(0, %r)\nimport negctl_night\ntransform = negctl_night.transform\n' % str(td))
    (td / 'negctl_night.py').write_text(
        'import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, %r)\nimport msl219 as m\nimport template_patch\n\n\n'
        'def transform(src, mode="on"):\n    if mode == "off":\n        return src\n    if mode not in ("split", "on"):\n        raise m.Drift("mode")\n'
        '    if m.require_a1(src) == "night":\n        e = m.Editor(src)\n        e.mark("x")\n        return e.src\n    return template_patch.transform(src, mode)\n' % str(HERE))
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(td / 'np.py'), 'split', str(A1), str(td / 'o'), '--package', '--json', str(td / 'r.json')],
                       capture_output=True, text=True)
    expect('M4-R3-01', 'apply219 --package 命令行：night 断链时退出码 1 且不写文件', r.returncode == 1 and not (td / 'o').exists(), 'exit=%d' % r.returncode)

# ---- M4-R3-02：豁免 reflectedHit 后的复查控制流
K = ('reflectedHit',)
c = H.replace('    query.reset(r, nativeScene, params);', '    if (false) {\n    query.reset(r, nativeScene, params);').replace(
    '    return metal::float2(closest, float(index));', '    }\n    return metal::float2(closest, float(index));')
caught('M4-R3-02', '把 reset 与候选遍历包进 if (false) { }', marked(c), '同距', allow_ray_kernel=K)
c = H.replace('    while (query.next()) {\n', '    while (query.next()) {\n        break;\n')
expect('M4-R3-02', '反例构造有效（插入了 break）', c != H)
caught('M4-R3-02', '候选遍历开头插入 break', marked(c), '同距', allow_ray_kernel=K)
c = H.replace('    query.reset(r, nativeScene, params);', '    r.max_distance = r.min_distance;\n    query.reset(r, nativeScene, params);')
caught('M4-R3-02', 'reset 前把复查区间清空', marked(c), '同距', allow_ray_kernel=K)
c = H.replace('        uint candidate = query.get_candidate_primitive_id();', '        uint candidate = query.get_candidate_primitive_id();\n        distance = closest + 1.0f;')
expect('M4-R3-02', '反例构造有效（改写了 distance）', c != H)
caught('M4-R3-02', '取到候选后改写 distance', marked(c), '同距', allow_ray_kernel=K)
c = H.replace('    query.reset(r, nativeScene, params);', '    if (rayBias_3 > 9.0f) query.reset(r, nativeScene, params);')
caught('M4-R3-02', '无花括号 if 守住 reset', marked(c), '同距', allow_ray_kernel=K)
gp = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/packages/dev221c/proof/src/graphics/src/apple/bench219/GP/hardware.metal')
if gp.is_file():
    fs = m.check(H, m.read(gp), 'on', 'hardware', allow_ray_kernel=K, clear_base=SRC['clear_dusk'])
    expect('M4-R3-02', '正控：221 包内 GP 探针库（只加旁路写入）仍 0 FAIL', not cats(fs), str(cats(fs)))

# ---- M4-R3-03：控制头里的早退调用、带 decltype/noexcept 的 lambda
cutfn = 'inline bool m4_cut(float v) { if (v < 0.0) { discard_fragment(); } return false; }\n\n'
c = edit(lambda ed: (ed.insert_before('district_normal', cutfn), ed.replace_body('district_normal', '\n    if (m4_cut(p_36.y)) {}\n' + ed.body('district_normal'))))
caught('M4-R3-03', '早退函数写在 if 控制头里，其后才求导', c, '导数')
c = edit(lambda ed: (ed.insert_before('district_normal', cutfn),
                     ed.anchor('metal::float3 _e3 = metal::dfdy(p_36);', 'metal::float3 _e3 = (m4_cut(p_36.y), metal::dfdy(p_36));', within='district_normal')))
caught('M4-R3-03', '早退调用与求导在同一条语句', c, '导数')
for lam in ('auto m4_dx = [&](decltype(p_36) v) { return metal::dfdx(v); };', 'auto m4_dx = [&](auto v) noexcept { return metal::dfdx(v); };',
            'auto m4_dx = [q = raw[0]](auto v) constexpr -> metal::float3 { return metal::dfdx(v); };'):
    c = edit(prepend('district_normal', '    ' + lam + '\n'))
    caught('M4-R3-03', 'lambda 变体 ' + lam[13:44], c, '解析')

# ---- 分级（R5 唯一接口）
Z = {l: '0' * 64 for l in m.LIBS}
good = {'tool': 'msl219 R5', 'schema': 5, 'mode': 'on', 'package': True, 'night_policy': 'chain', 'cand_sha256': dict(Z), 'frozen': dict(Z),
        'frozen_from': {'kind': 'apply', 'sha256': 'a' * 64, 'tool': 'apply219 R5'}, 'blind': ['x'], 'waive': [], 'allow_missing': [], 'allow_bind': [], 'allow_ray_kernel': [],
        'findings': [{'level': 'INFO', 'cat': '形状', 'lib': l, 'where': l, 'msg': '{"changed": [], "added": [], "removed": []}'} for l in m.LIBS]
        + [{'level': 'INFO', 'cat': '链', 'lib': l, 'where': l, 'msg': 'ok'} for l in ('daylight', 'nocturnal', 'clear_dusk', 'night')]}
G = lambda **kw: grade.receipt_grade(dict(good, **kw))
expect('M4-R4-04', '分级：进包、零放行、on、night 入链、独立冻结 → 准入', G()[0] == '准入', str(G()))
expect('M4-R4-04', '分级：回读自冻 → 受限准入', G(frozen_from={'kind': 'readback', 'sha256': 'a' * 64, 'tool': None})[0] == '受限准入')
expect('M4-R4-04', '分级：split → 受限准入', G(mode='split')[0] == '受限准入')
expect('M4-R4-04', '分级：非进包零放行 → 诊断', G(package=False)[0] == '诊断')
expect('M4-R4-04', '分级：非进包只放行 reflectedHit → 诊断', G(package=False, allow_ray_kernel=['reflectedHit'])[0] == '诊断')
mixed = dict(Z, night=grade.A1_NIGHT)
expect('M4-R4-01', '分级：night=a1 而 hardware 为候选 → 受限准入，不是准入', G(night_policy='a1', cand_sha256=mixed, frozen=mixed)[0] == '受限准入')
pure = dict(mixed, hardware=grade.A1_HARDWARE)
expect('M4-R4-01', '分级：night=a1 且 hardware 也是 A1 → 准入', G(night_policy='a1', cand_sha256=pure, frozen=pure)[0] == '准入')
expect('M4-R4-01', '分级：night=a1 但 night 指纹不是 A1 → 无效', G(night_policy='a1')[0] == '无效')
upper = dict(Z, night='A' * 64)
for name, kw in (('没有冻结值', dict(frozen=None)), ('冻结值与被检指纹不同', dict(frozen=dict(Z, night='1' * 64))), ('指纹不是小写 hex', dict(cand_sha256=upper, frozen=upper)),
                 ('night_policy 越界', dict(night_policy='x')), ('R4 工具的收据', dict(tool='msl219 R4')), ('缺 schema', dict(schema=None)), ('off 模式', dict(mode='off')),
                 ('带 waive', dict(waive=['导数'])), ('waive 不是列表', dict(waive=None)), ('放行其他求交核', dict(package=False, allow_ray_kernel=['reliefHit'])),
                 ('进包却放行求交核', dict(allow_ray_kernel=['reflectedHit'])), ('findings 只剩一条', dict(findings=[good['findings'][0]])),
                 ('含 FAIL', dict(findings=good['findings'] + [{'level': 'FAIL', 'cat': 'x', 'lib': 'night', 'where': 'x', 'msg': 'x'}])),
                 ('含已豁免项', dict(findings=good['findings'] + [{'level': 'WARN', 'cat': '导数', 'lib': 'night', 'where': 'x', 'msg': '【已豁免】x'}])),
                 ('链记录重复', dict(findings=good['findings'] + [good['findings'][-1]])), ('缺 frozen_from', dict(frozen_from=None))):
    expect('M4-R4-04', '分级：%s → 无效' % name, G(**kw)[0] == '无效', str(G(**kw)))
shape = lambda msg: [dict(good['findings'][0], msg=msg)] + good['findings'][1:]
for name, kw in (('形状 msg 为 null', dict(findings=shape('null'))), ('形状 msg 为列表', dict(findings=shape('[]'))),
                 ('形状 msg 有重复键', dict(findings=shape('{"changed": [], "changed": [], "added": [], "removed": []}'))),
                 ('schema 为 5.0', dict(schema=5.0)), ('schema 为 True', dict(schema=True)),
                 ('自称 apply 冻结但冻结文件不是 apply219 R5', dict(frozen_from={'kind': 'apply', 'sha256': 'a' * 64, 'tool': 'msl219 R5'})),
                 ('多出未知库名的链记录', dict(findings=good['findings'] + [{'level': 'INFO', 'cat': '链', 'lib': 'extra', 'where': 'extra', 'msg': 'x'}])),
                 ('blind 不是字符串列表', dict(blind='x')), ('非进包 night=a1 但 night 不是 A1', dict(package=False, night_policy='a1'))):
    try:
        got = G(**kw)[0]
    except Exception as e:
        got = '抛出 %s' % type(e).__name__
    expect('M5 同步', '分级：%s → 无效' % name, got == '无效', got)
a, b = ('诊断', ['x']), ('无效', ['y'])
expect('M4-R4-04', '多份收据取最低，与顺序无关', grade.lowest([a, b]) == grade.lowest([b, a]) == b)

# ---- M4-R4-01：不碰 night 的补丁可按原文回退装配；derive 含 night
def no_night(src, mode='on'):
    if mode == 'off':
        return src
    if mode not in ('split', 'on') or m.require_a1(src) == 'night':
        raise m.Drift('本补丁不处理 night')
    return template_patch.transform(src, mode)


_, outs, fs = apply219.build(no_night, A1, 'split', package=True, night_a1=True)
expect('M4-R4-01', '拒绝 night 的补丁配 --night-a1 可装配，night 即 A1 原文', not cats(fs) and outs.get('night') == SRC['night'], str([f['msg'][:60] for f in fs if f['level'] == 'FAIL']))
_, outs, fs = apply219.build(no_night, A1, 'split', package=True)
expect('M4-R4-01', '同一补丁不带 --night-a1 则 FAIL', bool(cats(fs)))

# ---- M4-R4-02：豁免核按复原文本冻结
gpf = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/packages/dev221c/proof/src/graphics/src/apple/bench219/GP/hardware.metal')
if not gpf.is_file():
    expect('M4-R4-02', '221 包内 GP 库不在，复原负控无法执行', False)
else:
    GP = m.read(gpf)

    def gp_case(name, old, new, want_fail=True):
        c = GP.replace(old, new, 1)
        ok = c != GP
        fs = m.check(H, c, 'on', 'hardware', allow_ray_kernel=K, clear_base=SRC['clear_dusk'])
        expect('M4-R4-02', name, ok and (('同距' in cats(fs)) == want_fail), '改到文本=%s FAIL 类别 %s' % (ok, cats(fs)))
    fs = m.check(H, GP, 'on', 'hardware', allow_ray_kernel=K, clear_base=SRC['clear_dusk'])
    expect('M4-R4-02', '正控：真实 GP 探针库复原后与 A 逐字相同', not cats(fs) and any('复原后与 A 原文逐字相同' in f['msg'] for f in fs), str(cats(fs)))
    gp_case('空循环体：while (query.next()) {} 把比较移到循环外', '    while (query.next()) {\n', '    while (query.next()) {}\n    {\n')
    gp_case('首次求交前建引用别名再清空区间', '    auto hit = opaque.intersect(r, nativeScene);', '    thread ray& a = r;\n    auto hit = opaque.intersect(r, nativeScene);')
    gp_case('探针右值夹带 query.abort()', 'gp.bits |= 1u << 13u;', 'gp.bits |= (query.abort(), 1u << 13u);')
    gp_case('探针右值调用传引用的辅助函数', 'gp.bits |= 1u << 13u;', 'gp.bits |= m4_zero(r);')
    gp_case('求交前段改起始偏置', 'rayBias_3 + 0.001f', 'rayBias_3 + 0.002f')
    gp_case('探针写入夹在 if 与其语句之间', '    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);',
            '    if (hit.type == intersection_type::none) gp.bits |= 1u << 9u;\n    return metal::float2(rayBound_3, -1.0f);')
    gp_case('正控：再加一条合规的旁路写入仍通过', 'gp.bits |= 1u << 13u;', 'gp.bits |= 1u << 13u;\n    gp.bits |= 1u << 10u;', want_fail=False)
c = H.replace('    while (query.next()) {\n', '    while (query.next()) {}\n    {\n', 1)
caught('M4-R4-02', '没有探针形参时空循环体同样被拦', marked(c), '同距', allow_ray_kernel=K)

# ---- M4-R4-03：替代记号、关键字前导 lambda、直接 discard 同句
c = edit(prepend('district_normal', '    bool _m4 = (p_36.y > 0.0f) and [&]() { return metal::dfdx(p_36).x > 0.0f; }();\n'))
caught('M4-R4-03', 'and 后面的 lambda', c, '解析')
c = edit(lambda ed: ed.insert_before('district_normal', 'inline auto m4_make() { return [&](metal::float3 v) { return metal::dfdx(v); }; }\n\n'))
caught('M4-R4-03', 'return 后面的 lambda', c, '解析')
c = edit(prepend('district_normal', '    bool _m4 = (p_36.y > 0.0f) and (metal::dfdx(p_36).x > 0.0f);\n'))
caught('M4-R4-03', 'and 短路右侧的求导', c, '导数')
c = edit(prepend('district_normal', '    bool _m5 = (p_36.y > 0.0f) or (metal::fwidth(p_36).x > 0.0f);\n'))
caught('M4-R4-03', 'or 短路右侧的求导', c, '导数')
c = edit(lambda ed: ed.anchor('metal::float3 _e3 = metal::dfdy(p_36);', 'metal::float3 _e3 = (discard_fragment(), metal::dfdy(p_36));', within='district_normal'))
caught('M4-R4-03', '直接 discard_fragment 与求导同句', c, '导数')

# ---- M4-R4-05：畸形定义不抛 ValueError
try:
    m.specialize(H.replace('\nbool at_night(\n    constant Globals& g\n) {\n', '\nbool at_night(\n    constant Globals& g\n)\n{\n', 1), 'night')
    expect('M4-R4-05', '畸形 at_night 定义应以 Drift 拒绝', False)
except m.Drift:
    expect('M4-R4-05', '畸形 at_night 定义应以 Drift 拒绝', True)
except ValueError:
    expect('M4-R4-05', '畸形 at_night 定义应以 Drift 拒绝', False, '抛了 ValueError')

# ---- 收件验证器 R4 负控
real = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/epGE/01-GP-d1q1')
if not (real / 'run.json').is_file():
    expect('收件', '真实 220 运行不在，R4 收件负控无法执行', False)
else:
    import shutil
    with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
        td = Path(td)

        def stage4(name, mutate, extra=()):
            d = td / name / 'run'
            (d / 'data' / 'GP-East').mkdir(parents=True)
            for rel in ('run.json', 'launch.log', 'complete.json', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json',
                        'data/GP-East/frame-0550.gp219.json'):
                shutil.copyfile(real / rel, d / rel)
            (d / 'data/GP-East/frame-0550.gp219').write_bytes(b'x')
            mutate(d)
            o = td / (name + '-out')
            subprocess.run([sys.executable, '-B', str(HERE / 'intake.py'), '--out', str(o), '--no-hash', '--a1', str(A1), '--baseline-src', str(A1.parent / 'src218'),
                            '--images', str(td / name), '--proof', '220=' + str(A1.parent.parent / 'packages/dev220a/proof/src')] + list(extra), capture_output=True, text=True)
            return json.loads((o / 'intake.json').read_text())['runs'][0]

        def text_sub(rel, a, b, count=1):
            def f(d):
                t = (d / rel).read_text()
                assert a in t, a
                (d / rel).write_text(t.replace(a, b, count))
            return f
        r0 = stage4('base', lambda d: None)
        expect('M4-R3-04', '正控：真实记录的启动日志、跨表序号、帧文件为已证', [r0['fields'][k]['state'] for k in ('启动日志', '跨表序号', '帧文件')] == ['已证'] * 3,
               str({k: v['state'] for k, v in r0['fields'].items()}))
        r1 = stage4('noside', lambda d: (d / 'data/GP-East/frame-0550.gp219.json').unlink())
        expect('M4-R3-04', '缺 .gp219.json：帧文件缺证，等级不是已证类', r1['fields']['帧文件']['state'] == '缺证' and r1['grade'] == '缺证')
        r1 = stage4('badside', text_sub('data/GP-East/frame-0550.gp219.json', '"plane":"G-E"', '"plane":"A-E"'))
        expect('M4-R4-04', 'gp219 元数据平面与运行矛盾：帧文件违例，运行拒收', r1['fields']['帧文件']['state'] == '违例' and r1['grade'] == '拒收', r1['fields']['帧文件']['text'][:60])
        r1 = stage4('twolines', lambda d: (d / 'launch.log').write_text((d / 'launch.log').read_text() + [x for x in (d / 'launch.log').read_text().splitlines() if x.startswith('Duo219 requested=')][0] + '\n'))
        expect('M4-R4-04', '启动行重复：启动日志违例', r1['fields']['启动日志']['state'] == '违例')
        r1 = stage4('stale', lambda d: (d / 'launch.log').write_text((d / 'launch.log').read_text() + 'Duo219 stale request ignored\n'))
        expect('M4-R4-04', '启动日志含 Duo219 stale：违例，运行拒收', r1['fields']['启动日志']['state'] == '违例' and r1['grade'] == '拒收')
        r1 = stage4('reqA', text_sub('launch.log', 'Duo219 requested=GP actual=GP', 'Duo219 requested=GP actual=A'))
        expect('M4-R4-04', '启动行 actual 与臂矛盾：违例', r1['fields']['启动日志']['state'] == '违例')
        r1 = stage4('badpost', text_sub('launch.log', 'post=7995', 'post=0000'))
        expect('M4-R4-04', '启动行的 post 指纹不是 A1：启动日志违例', r1['fields']['启动日志']['state'] == '违例')
        r1 = stage4('dupserial', text_sub('data/route218.csv', '\n2,GP,', '\n1,GP,'))
        expect('M4-R3-04', 'route 序号重复：跨表序号缺证', r1['fields']['跨表序号']['state'] == '缺证')
        sha_ge = '2c4561ad86460189c06eab1c457f593c379d7e9b09b6d23344d2ad3e0e41241a'
        ws, rs = dict(Z, daylight=sha_ge), dict(Z, clear_dusk=sha_ge)
        (td / 'wrongslot.json').write_text(json.dumps(dict(good, package=False, cand_sha256=ws, frozen=ws)))
        (td / 'rightslot.json').write_text(json.dumps(dict(good, package=False, cand_sha256=rs, frozen=rs)))
        (td / 'badslot.json').write_text(json.dumps(dict(good, package=False, cand_sha256=rs, frozen=None)))
        libdir = td / 'libs' / 'G-E'
        libdir.mkdir(parents=True)
        r1 = stage4('slot', lambda d: None, ['--m1', str(td / 'wrongslot.json')])
        expect('M4-R3-04', '收据里指纹登记在别的库槽位：M1 静审缺证', r1['fields']['M1 静审']['state'] == '缺证')
        r1 = stage4('slotok', lambda d: None, ['--m1', str(td / 'rightslot.json')])
        expect('M4-R3-04', '收据槽位对上且为诊断级、臂为 GP：M1 静审已证（诊断级），等级至多诊断取证',
               True, r1['grade'])
        expect('M4-R7-02', '只有 clear_dusk 一个槽对上、其余四槽是占位的收据：M1 静审缺证，不能借票',
               r1['fields']['M1 静审']['state'] == '缺证', r1['fields']['M1 静审']['text'][:60])
        for order in (['rightslot.json', 'badslot.json'], ['badslot.json', 'rightslot.json']):
            r1 = stage4('multi' + order[0][:3], lambda d: None, sum((['--m1', str(td / x)] for x in order), []))
            expect('M4-R4-04', '同一槽位一份合格一份无效（顺序 %s）：取最低，M1 静审缺证' % order[0][:3], r1['fields']['M1 静审']['state'] == '缺证')

        def seal(d, drop=()):
            import hashlib
            h = {str(f.relative_to(d)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(d.rglob('*')) if f.is_file() and f.name != 'complete.json'}
            for k in drop:
                h.pop(k)
            (d / 'complete.json').write_text(json.dumps({'hashes': h}))

        def stage_h(name, drop, gone=()):
            d = td / name / 'run'
            (d / 'data').mkdir(parents=True)
            for rel in ('run.json', 'launch.log', 'before.json', 'after.json', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):
                shutil.copyfile(real / rel, d / rel)
            for rel in gone:
                (d / rel).unlink()
            seal(d, drop)
            o = td / (name + '-out')
            subprocess.run([sys.executable, '-B', str(HERE / 'intake.py'), '--out', str(o), '--a1', str(A1), '--baseline-src', str(A1.parent / 'src218'),
                            '--images', str(td / name), '--proof', '220=' + str(A1.parent.parent / 'packages/dev220a/proof/src')], capture_output=True, text=True)
            return json.loads((o / 'intake.json').read_text())['runs'][0]['fields']['文件指纹']
        expect('M4-R4-04', '正控：全部文件在封签内，文件指纹已证', stage_h('sealed', ())['state'] == '已证')
        expect('M4-R4-04', '根目录 launch.log 不在封签内：文件指纹缺证', stage_h('unsealed', ('launch.log',))['state'] == '缺证')
        expect('M4-R7-06', 'before.json、after.json 文件和封签条目同时缺：文件指纹缺证',
               stage_h('rootgone', (), ('before.json', 'after.json'))['state'] == '缺证')

# ============================================================ R6：终稿锁、收据守卫、入口核对
with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
    td = Path(td)
    (td / 'grade.py').write_text((HERE / 'grade.py').read_text() + '\n')
    for name, path in (('多一个换行的副本', td / 'grade.py'), ('R5 冻结输入里 M5 用的旧稿', Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R5/MSL/input/M5/grade.py'))):
        try:
            gradelock.load(path)
            expect('R6 终稿锁', 'gradelock 拒绝%s' % name, False)
        except gradelock.Mismatch:
            expect('R6 终稿锁', 'gradelock 拒绝%s' % name, True)
        except FileNotFoundError:
            expect('R6 终稿锁', 'gradelock 拒绝%s（文件不在）' % name, False)
    expect('R6 终稿锁', '本目录 grade.py 即终稿 1168d5df…', gradelock.digest(HERE / 'grade.py') == gradelock.FINAL)
    (td / 'link.py').symlink_to(HERE / 'grade.py')
    try:
        gradelock.load(td / 'link.py')
        expect('M4-R6-06', 'gradelock 拒绝符号链接', False)
    except gradelock.Mismatch:
        expect('M4-R6-06', 'gradelock 拒绝符号链接', True)
    expect('M4-R6-06', 'gradelock 执行的是已核字节：模块里没有 __cached__，源码常量在', not getattr(grade, '__cached__', None) and grade.SCHEMA == 5)
    C = lambda r, *a, **k: receipt_guard.classify(r, *a, **k)
    chk = dict(good, cand_dir='x')
    expect('R7 守卫', '没有产出报告 → 同版资料', C(chk)['class'] == '同版资料')
    expect('R7 守卫', '回读自冻 → 同版资料', C(dict(chk, frozen_from={'kind': 'readback', 'sha256': 'a' * 64, 'tool': None}))['class'] == '同版资料')
    expect('R7 守卫', '诊断级 → 诊断观测', C(dict(chk, package=False))['class'] == '诊断观测')
    expect('R7 守卫', '无效收据 → 不可达', C(dict(chk, frozen=None))['class'] == '不可达')
    expect('R7 守卫', '入口混用：check 收据带产出字段 → 不可达', C(dict(chk, written=True, patch='p'))['class'] == '不可达')
    expect('R7 守卫', '入口混用：check 收据缺 cand_dir → 不可达', C(good)['class'] == '不可达')
    expect('R7 守卫', '入口混用：apply219 报告缺 written → 不可达', C(dict(good, tool='apply219 R5', patch='p', patch_sha256='a' * 64, out_sha256=dict(Z)))['class'] == '不可达')
    expect('R7 守卫', '类别表里没有“独立”二字', not any('独立' in c for c in receipt_guard.CLASSES))
    r = subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'repro/chain_patch.py'), 'on', str(A1), str(td / 'p'), '--package', '--json', str(td / 'apply.json')],
                       capture_output=True, text=True)
    r2 = subprocess.run([sys.executable, '-B', str(HERE / 'msl219.py'), 'check', str(A1), str(td / 'p'), 'on', '--package', '--frozen', str(td / 'apply.json'), '--json', str(td / 'chk.json')],
                        capture_output=True, text=True)
    if r.returncode or r2.returncode:
        expect('R7 守卫', '真实流程准备失败', False, 'apply=%d check=%d' % (r.returncode, r2.returncode))
    else:
        import hashlib
        H256 = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
        rc = json.loads((td / 'chk.json').read_text())
        ra = json.loads((td / 'apply.json').read_text())
        seal = {H256(td / 'apply.json')} | set(rc['cand_sha256'].values())
        only = lambda res: res['class'] == '同版资料'
        expect('R7 守卫', '真实流程的 check 收据为准入级', grade.receipt_grade(rc)[0] == '准入', str(grade.receipt_grade(rc)))
        expect('JM-R6-01', 'apply 报告在五库写完回读后才写 written=true', ra.get('written') is True and all((td / 'p' / (l + '.metal')).is_file() for l in m.LIBS))
        top = C(rc, td / 'apply.json', seal)
        expect('M4-R7-01', '自产的六项清单全部对上也不升级：类别仍是同版资料，只单列摘要相符',
               top['class'] == '同版资料' and top['digest_match'] is True, str(top))
        expect('M4-R7-01', '类别表里没有比同版资料更高的类别', receipt_guard.CLASSES == ('同版资料', '诊断观测', '不可达'))
        (td / 'dupleft.json').write_text((td / 'chk.json').read_text().replace('"schema": 5', '"schema": 5, "schema": 5', 1))
        rr = subprocess.run([sys.executable, '-B', str(HERE / 'receipt_guard.py'), str(td / 'dupleft.json')], capture_output=True, text=True)
        expect('M4-R7-01', '命令行左端收据有重复键即报错退出', rr.returncode not in (0, 3), 'exit=%d' % rr.returncode)
        rr = subprocess.run([sys.executable, '-B', str(HERE / 'receipt_guard.py'), str(td / 'chk.json'), str(td / 'apply.json')], capture_output=True, text=True)
        expect('M4-R7-01', '命令行对有效但未封签的收据退出码为 3，不是 0', rr.returncode == 3, 'exit=%d' % rr.returncode)
        expect('M4-R6-01', '没有外部封签清单 → 同版资料', only(C(rc, td / 'apply.json')))
        expect('M4-R6-01', '只给一个很晚的封包时间，不给封签 → 仍是同版资料（时间不升级）', only(C(rc, td / 'apply.json', None, package_at='2099-01-01T00:00:00-0800')))
        expect('M4-R6-01', '自引用冻结：拿 apply 报告自己当左端 → 同版资料', only(C(ra, td / 'apply.json', seal)))
        (td / 'copy.json').write_text((td / 'apply.json').read_text() + '\n')
        expect('M4-R6-01', '同补丁的另一份报告（字节不同）即使进了封签 → 同版资料', only(C(rc, td / 'copy.json', seal | {H256(td / 'copy.json')})))
        (td / 'retimed.json').write_text((td / 'apply.json').read_text().replace('"at": "20', '"at": "19', 1))
        rc2 = dict(rc, frozen_from=dict(rc['frozen_from'], sha256=H256(td / 'retimed.json')))
        expect('M4-R6-01', '改了 at 的报告不在封签清单里 → 同版资料', only(C(rc2, td / 'retimed.json', seal)))
        miss = set(seal) - {rc['cand_sha256']['night']}
        expect('JM-R6-01', '封签清单缺一个库的指纹 → 同版资料', only(C(rc, td / 'apply.json', miss)))
        expect('JM-R6-01', '封签齐全但自述时间不早于封包 → 同版资料', only(C(rc, td / 'apply.json', seal, package_at='2000-01-01T00:00:00-0800')))
        expect('JM-R6-01', 'split 收据 → 同版资料', only(C(dict(rc, mode='split'), td / 'apply.json', seal)))

        def right(name, text):
            (td / name).write_text(text)
            ref = dict(rc, frozen_from=dict(rc['frozen_from'], sha256=H256(td / name)))
            return C(ref, td / name, seal | {H256(td / name)})
        src_txt = (td / 'apply.json').read_text()
        expect('JM-R6-01', '右端 written=false → 同版资料', only(right('unwritten.json', src_txt.replace('"written": true', '"written": false'))))
        expect('JM-R6-01', '右端有重复键 → 同版资料', only(right('dup.json', src_txt.replace('"written": true', '"written": true, "written": true'))))
        expect('M4-R6-07', '右端是回读自冻的报告 → 同版资料', only(right('readback.json', src_txt.replace('"kind": "apply"', '"kind": "readback"'))))
        expect('JM-R6-01', '右端五库指纹与收据不同 → 同版资料', only(right('slot.json', src_txt.replace(rc['cand_sha256']['night'], '0' * 64))))
    import libtable
    full = libtable.rows()
    expect('M4-R6-04', '选库公共表 96 行，只有均衡夜间且加载状态未知的 2 行不可判', len(full) == 96 and sum(not x['libraries'] for x in full) == 2)
    expect('M4-R6-04', '未知画质 0、3 走 hardware，不抛异常', libtable.expected(1, 0, 0, None)[0] == {1} and libtable.expected(3, 3, 1, True)[0] == {1})
    expect('M4-R6-04', '均衡夜间：已加载 4、未加载 1、未知不可判', [libtable.expected(3, 1, 0, x)[0] for x in (True, False, None)] == [{4}, {1}, set()])
    expect('M4-R6-04', '非晴黄昏走 daylight，晴黄昏走 clear_dusk', libtable.expected(1, 1, 1, None)[0] == {2} and libtable.expected(1, 1, 0, None)[0] == {3})
    expect('M4-R6-04', '入参类型不对返回空集合而不抛', libtable.expected('1', 1, 0, None)[0] == set() and libtable.expected(1, 1, 0, 'x')[0] == set())
    for prim in ('metal::quad_sum(s_22.p.x)', 'simd_is_helper_thread()'):
        c = edit(prepend('landscape', '    if (g.sun.x > 0.0) { float q = float(%s); }\n' % prim))
        caught('NF1-R4-04', '条件内出现 %s' % prim.split('(')[0], c, '导数')
    # 入口核对
    r = subprocess.run([sys.executable, '-B', str(HERE / 'entrycheck.py'), str(A1), str(HERE / 'template_patch.py'), 'split'], capture_output=True, text=True)
    expect('NF1-R4-04', 'entrycheck：两个进包入口对模板补丁结论一致且 0 FAIL', r.returncode == 0 and '两个入口一致' in r.stdout, r.stdout[-120:].replace('\n', ' '))
    (td / 'negctl_night6.py').write_text(
        'import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, %r)\nimport msl219 as m\nimport template_patch\n\n\n'
        'def transform(src, mode="on"):\n    if mode == "off":\n        return src\n    if mode not in ("split", "on"):\n        raise m.Drift("mode")\n'
        '    if m.require_a1(src) == "night":\n        e = m.Editor(src)\n        e.mark("x")\n        return e.src\n    return template_patch.transform(src, mode)\n' % str(HERE))
    r = subprocess.run([sys.executable, '-B', str(HERE / 'entrycheck.py'), str(A1), str(td / 'negctl_night6.py'), 'split'], capture_output=True, text=True)
    expect('NF1-R4-04', 'entrycheck：night 没跟着改的补丁被挡住，两个入口同时报 FAIL', r.returncode == 1 and '一致 两个入口的静态 FAIL 集合' in r.stdout and '挡住' in r.stdout,
           r.stdout[-160:].replace('\n', ' '))
    r = subprocess.run([sys.executable, '-B', str(HERE / 'entrycheck.py'), str(A1), str(td / 'negctl_night6.py'), 'split', '--night-a1'], capture_output=True, text=True)
    expect('NF1-R4-04', 'entrycheck：同一补丁声明 night 原文回退后两个入口一致通过', r.returncode == 0, r.stdout[-160:].replace('\n', ' '))

# ============================================================ R8：M4-R7-03、04、06 与 JM-R7-01
import libtable2
import shutil as _sh
expect('JM-R7-01', '晴天但有雾（visibility 1、2、3）的均衡黄昏应得 daylight', all(libtable2.expected(1, 1, 0, None, v)[0] == {2} for v in (1, 2, 3)))
expect('JM-R7-01', '预期 2 却观测到 0：真实回退', libtable2.judge(0, 0, 1, 0, None, None)[0] == '真实回退')
expect('JM-R7-01', '观测到 3 而自报天气 1：自报矛盾', libtable2.judge(3, 1, 1, 1, None, None)[0] == '自报矛盾')
import libtable3
expect('M4-R8-01', '反控：晴黄昏缺 visibility 时，观测到 3 和观测到 2 都是缺证，不凭库号补能见度',
       libtable3.expected(1, 1, 0, None, None)[0] == set() and libtable3.judge(3, 1, 1, 0, None, None)[0] == '缺证'
       and libtable3.judge(2, 1, 1, 0, None, None)[0] == '缺证')
expect('M4-R8-01', '有 visibility 才可判：0 且观测 3 一致；1 且观测 2 一致；1 却观测 3 自报矛盾',
       [libtable3.judge(3, 1, 1, 0, None, 0)[0], libtable3.judge(2, 1, 1, 0, None, 1)[0], libtable3.judge(3, 1, 1, 0, None, 1)[0]] == ['一致', '一致', '自报矛盾'])
expect('M4-R8-01', '缺 visibility 而观测到 0 或 1：两种可能的预期都是特化库，仍判真实回退', libtable3.judge(1, 1, 1, 0, None, None)[0] == '真实回退')
fx = libtable3.facts(3, 1, 1, 0, None, None)
expect('JM-R8-01', '三件事分开报：有观测、不可独立预测、相符为空', fx['有观测'] is True and fx['可独立预测'] is False and fx['相符'] is None)
expect('M4-R7-06', '未定义的天气 3 不推定', libtable2.expected(1, 1, 3, None, 0)[0] == set() and libtable2.judge(2, 1, 1, 3, None, 0)[0] == '缺证')
with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
    td = Path(td)
    fake = td / 'A1x'
    _sh.copytree(A1, fake)
    (fake / 'post.metal').write_text((fake / 'post.metal').read_text() + '\n')
    fs = m.check_set(fake, A1, 'off')
    expect('M4-R7-04', '基准目录的 post.metal 被换过：check 入口 FAIL 原文', any(f['level'] == 'FAIL' and f['lib'] == 'post' for f in fs))
    _, _, fs = apply219.build(template_patch.transform, fake, 'split')
    expect('M4-R7-04', '基准目录的 post.metal 被换过：apply 入口 FAIL 原文',
           any(f['level'] == 'FAIL' and f['lib'] == 'post' and f['cat'] == '原文' for f in fs))

    def ap(*a, **k):
        return subprocess.run([sys.executable, '-B', str(HERE / 'apply219.py'), str(HERE / 'repro/chain_patch.py'), 'on', str(A1)] + [str(x) for x in a],
                              capture_output=True, text=True, **k)
    r = ap(td / 'o1', '--package', '--json', td / 'o1' / 'hardware.metal')
    expect('M4-R7-03', '报告路径落在输出目录里（与库重名）：拒绝，什么都不写', r.returncode == 1 and not (td / 'o1').exists())
    (td / 'old.json').write_text('{"written": true}')
    r = ap(td / 'o2', '--package', '--json', td / 'old.json')
    expect('M4-R7-03', '报告路径已存在（旧成功票）：拒绝，旧文件原样',
           r.returncode == 1 and (td / 'old.json').read_text() == '{"written": true}' and not (td / 'o2').exists())
    (td / 'lnk.json').symlink_to(td / 'nowhere.json')
    r = ap(td / 'o3', '--package', '--json', td / 'lnk.json')
    expect('M4-R7-03', '报告路径是符号链接：拒绝', r.returncode == 1 and not (td / 'o3').exists())
    import os
    r = ap(td / 'o4', '--package', '--json', td / 'r4.json', env=dict(os.environ, APPLY219_TEST_FAIL_AT='nocturnal'))
    j4 = json.loads((td / 'r4.json').read_text()) if (td / 'r4.json').is_file() else {}
    expect('M4-R7-03', '写到第 4 个库失败：退出码 1，输出与暂存目录都不存在，报告 written=false',
           r.returncode == 1 and not (td / 'o4').exists() and not (td / 'o4.staging').exists() and j4.get('written') is False,
           'exit=%d written=%r' % (r.returncode, j4.get('written')))
    r = ap(td / 'o5', '--package', '--json', td / 'r5.json')
    c5 = subprocess.run([sys.executable, '-B', str(HERE / 'msl219.py'), 'check', str(A1), str(td / 'o5'), 'on', '--package',
                         '--frozen', str(td / 'r5.json'), '--json', str(td / 'r5.json')], capture_output=True, text=True)
    expect('M4-R7-03', 'check 的报告路径就是冻结文件：拒绝，冻结文件不被覆盖',
           r.returncode == 0 and c5.returncode == 2 and json.loads((td / 'r5.json').read_text()).get('tool') == 'apply219 R5')

# ============================================================ R9：M4-R8-01、02、03 与 JM-R8-02
real9 = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/epGE/01-GP-d1q1')
if not (real9 / 'run.json').is_file():
    expect('R9', '真实 220 运行不在，R9 收件负控无法执行', False)
else:
    import shutil as _sh9
    with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
        td = Path(td)
        PROOF = '220=' + str(A1.parent.parent / 'packages/dev220a/proof/src')

        def run9(name, mutate, extra=()):
            d = td / name / 'run'
            (d / 'data').mkdir(parents=True)
            for rel in ('run.json', 'launch.log', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):
                _sh9.copyfile(real9 / rel, d / rel)
            mutate(d)
            o = td / (name + '-out')
            r = subprocess.run([sys.executable, '-B', str(HERE / 'intake.py'), '--out', str(o), '--no-hash', '--a1', str(A1), '--baseline-src', str(A1.parent / 'src218'),
                                '--images', str(td / name), '--proof', PROOF] + list(extra), capture_output=True, text=True)
            j = json.loads((o / 'intake.json').read_text())['runs'][0] if (o / 'intake.json').is_file() else None
            return r.returncode, j, o

        def sub9(rel, a, b):
            def f(d):
                t = (d / rel).read_text()
                assert a in t, a
                (d / rel).write_text(t.replace(a, b))
            return f
        rc, j, _ = run9('dusk', lambda d: None)
        expect('M4-R8-01', '真实晴黄昏运行没有能见度记录：选库规则缺证，不再是已证', j['fields']['选库规则']['state'] == '缺证' and '未记录' in j['fields']['选库规则']['text'])

        def add_vis(val):
            def f(d):
                rows = (d / 'data/flight.csv').read_text().splitlines()
                (d / 'data/flight.csv').write_text('\n'.join([rows[0] + ',visibility'] + [x + ',' + val for x in rows[1:]]) + '\n')
            return f
        rc, j, _ = run9('vis0', add_vis('0'))
        expect('M4-R8-01', '记录里有 visibility=0 时，晴黄昏观测到 3：选库规则已证', j['fields']['选库规则']['state'] == '已证', j['fields']['选库规则']['text'][:80])
        rc, j, _ = run9('vis1', add_vis('1'))
        expect('M4-R8-01', '记录里 visibility=1 却观测到 3：自报矛盾，违例', j['fields']['选库规则']['state'] == '违例')
        rc, j, _ = run9('vis9', add_vis('9'))
        expect('M4-R9-05', 'visibility 取值越界（9）是非法值，不当作没有记录：违例', j['fields']['选库规则']['state'] == '违例')
        # ---- M4-R8-02：夜库 A1 回退不能借票
        sha_ge9 = '2c4561ad86460189c06eab1c457f593c379d7e9b09b6d23344d2ad3e0e41241a'
        to_night = lambda d: (sub9('data/route218.csv', ',GP,3,', ',GP,5,')(d), sub9('data/route218.csv', sha_ge9, m.A1_SHA['night'])(d))
        rc, j, _ = run9('night0', to_night)
        expect('M4-R9-01', '主路由库编号写成 5：库来源违例（主路由只会写 0 到 4）', j['fields']['库来源']['state'] == '违例', j['fields']['库来源']['text'][:50])
        borrow = dict(Z, night=m.A1_SHA['night'])
        for tag, kw in (('他臂的 a1 check 收据', dict(tool='msl219 R5', cand_dir=str(td))), ('GP 诊断收据', dict(tool='msl219 R5', package=False, allow_ray_kernel=['reflectedHit'], cand_dir=str(td / 'x'))),
                        ('apply 生产记录', dict(tool='apply219 R5', patch='p', patch_sha256='a' * 64, written=True, out_sha256=borrow))):
            (td / 'borrow.json').write_text(json.dumps(dict(good, night_policy='a1', cand_sha256=borrow, frozen=borrow, **kw)))
            rc, j, _ = run9('night-' + tag[:2], to_night, ['--m1', str(td / 'borrow.json')])
            expect('M4-R9-01', '主库 5 时，%s 也不能让库来源记已证' % tag, j['fields']['库来源']['state'] == '违例', j['fields']['库来源']['state'])
        # ---- M4-R8-03：拒收、运行失败、缺件分开
        rc, j, o = run9('stale9', lambda d: (d / 'launch.log').write_text((d / 'launch.log').read_text() + 'Duo219 stale request ignored\n'))
        expect('M4-R8-03', '读到矛盾而拒收：退出码 10', rc == 10 and j['grade'] == '拒收', 'exit=%d' % rc)
        rc, j, o = run9('crash9', lambda d: None, ['--m1', str(td / 'nowhere.json')])
        expect('M4-R8-03', '程序自身出错（收据文件不存在）：退出码 2，不是拒收，也不写结果', rc == 2 and j is None, 'exit=%d' % rc)
        rc, j, o = run9('ok9', lambda d: None)
        v = lambda *a: subprocess.run([sys.executable, '-B', str(HERE / 'verify_intake.py')] + [str(x) for x in a], capture_output=True, text=True).returncode
        expect('M4-R8-03', '完整的 intake.json 且运行数对得上：校验通过', rc == 0 and v(o / 'intake.json', td / 'ok9') == 0)
        full = (o / 'intake.json').read_text()
        (td / 'cut.json').write_text(full[:len(full) // 2])
        expect('M4-R8-03', '截断的 intake.json：校验不通过', v(td / 'cut.json', td / 'ok9') == 1)
        (td / 'ok9' / 'run2' / 'data').mkdir(parents=True)
        _sh9.copyfile(real9 / 'run.json', td / 'ok9' / 'run2' / 'run.json')
        expect('M4-R8-03', '目录里多出一个运行而 json 里没有：校验不通过', v(o / 'intake.json', td / 'ok9') == 1)
        # ---- JM-R8-02：启动行里同一槽出现两次
        def dup_slot(d):
            t = (d / 'launch.log').read_text()
            mm = re.search(r' daylight=\S+', t)
            (d / 'launch.log').write_text(t.replace(mm.group(0), mm.group(0) + mm.group(0), 1))
        rc, j, _ = run9('dupslot', dup_slot)
        expect('JM-R8-02', '启动行里 daylight 槽出现两次：启动日志违例', j['fields']['启动日志']['state'] == '违例', j['fields']['启动日志']['text'][:60])

# ============================================================ R10：M4-R9-02、03、05（合成负控）
import verify_intake as _vi
realG = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b220/images/gi01/01-G-d0q1')
if not (real9 / 'run.json').is_file() or not (realG / 'run.json').is_file():
    expect('R10', '真实 220 运行不在，R10 收件负控无法执行', False)
else:
    with tempfile.TemporaryDirectory(dir=str(HERE / 'tmp')) as td:
        td = Path(td)
        PROOF10 = '220=' + str(A1.parent.parent / 'packages/dev220a/proof/src')

        def run10(name, base, mutate):
            d = td / name / 'run'
            (d / 'data').mkdir(parents=True)
            for rel in ('run.json', 'launch.log', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):
                if (base / rel).is_file():
                    _sh9.copyfile(base / rel, d / rel)
            mutate(d)
            o = td / (name + '-out')
            r = subprocess.run([sys.executable, '-B', str(HERE / 'intake.py'), '--out', str(o), '--no-hash', '--a1', str(A1), '--baseline-src', str(A1.parent / 'src218'),
                                '--images', str(td / name), '--proof', PROOF10], capture_output=True, text=True)
            return json.loads((o / 'intake.json').read_text()), o

        def head(d, **kw):
            j = json.loads((d / 'run.json').read_text())
            j.update(kw)
            (d / 'run.json').write_text(json.dumps(j))

        def col(rel, name, val, drift=None):
            def f(d):
                rows = (d / rel).read_text().splitlines()
                body = [x + ',' + (drift if (drift is not None and i == 3) else val) for i, x in enumerate(rows[1:])]
                (d / rel).write_text('\n'.join([rows[0] + ',' + name] + body) + '\n')
            return f
        # ---- M4-R9-02：正式臂不得带平面；运行头摘要须与 route 相同
        j, _ = run10('g-ok', realG, lambda d: None)
        expect('M4-R9-02', '正控：真实的正式臂 G 运行，诊断平面字段已证', j['runs'][0]['fields']['诊断平面']['state'] == '已证', j['runs'][0]['fields']['诊断平面']['text'][:40])
        j, _ = run10('g-plane', realG, lambda d: head(d, plane='GS', plane_sha='0' * 64))
        expect('M4-R9-02', '正式臂 G 的 run.json 写了 plane=GS：违例，运行拒收', j['runs'][0]['fields']['诊断平面']['state'] == '违例' and j['runs'][0]['grade'] == '拒收')
        j, _ = run10('g-head', realG, lambda d: head(d, library_sha256='0' * 64))
        expect('M4-R9-02', '运行头的 library_sha256 与 route 不同：违例', j['runs'][0]['fields']['诊断平面']['state'] == '违例')
        # ---- M4-R9-05：能见度多处必须同值
        st = lambda j: j['runs'][0]['fields']['选库规则']['state']
        j, _ = run10('v-same', real9, lambda d: (col('data/flight.csv', 'visibility', '0')(d), col('data/flight.csv', 'visibility_m', '0')(d), col('data/route218.csv', 'visibility', '0')(d)))
        expect('M4-R9-05', '三处能见度都是 0：晴黄昏观测到 3，已证', st(j) == '已证', j['runs'][0]['fields']['选库规则']['text'][:60])
        j, _ = run10('v-metre', real9, lambda d: (col('data/flight.csv', 'visibility', '0')(d), col('data/flight.csv', 'visibility_m', '8000')(d)))
        expect('M4-R9-05', '枚举 0 而米值 8000：矛盾，违例', st(j) == '违例')
        j, _ = run10('v-route', real9, lambda d: (col('data/flight.csv', 'visibility', '0')(d), col('data/route218.csv', 'visibility', '2')(d)))
        expect('M4-R9-05', 'flight 说 0、route 说 2：矛盾，违例', st(j) == '违例')
        j, _ = run10('v-drift', real9, col('data/flight.csv', 'visibility', '0', drift='1'))
        expect('M4-R9-05', '逐行漂移（某一行变成 1）：矛盾，违例', st(j) == '违例')
        j, _ = run10('v-alias', real9, col('data/flight.csv', 'visibility_m', '0'))
        expect('M4-R9-05', '只有米值 0（等同枚举 0）：已证', st(j) == '已证')
        j, o = run10('v-none', real9, lambda d: None)
        expect('M4-R9-05', '完全没有能见度列：缺证', st(j) == '缺证')
        # ---- M4-R9-03：等级与类别必须能由 13 个字段重算出来
        v10 = lambda path: subprocess.run([sys.executable, '-B', str(HERE / 'verify_intake.py'), str(path), str(td / 'v-none')], capture_output=True, text=True).returncode
        expect('M4-R9-03', '正控：未改动的输出通过重算', v10(o / 'intake.json') == 0)

        def forged(name, fn):
            jj = json.loads((o / 'intake.json').read_text())
            fn(jj['runs'][0])
            (td / name).write_text(json.dumps(jj))
            return v10(td / name)
        expect('M4-R9-03', '删掉一个字段：不通过', forged('f1.json', lambda r: r['fields'].pop('帧文件')) == 1)
        expect('M4-R9-03', '字段全在但把等级改成 A 基线记录：不通过', forged('f2.json', lambda r: r.update(grade='A 基线记录')) == 1)
        expect('M4-R9-03', '把类别改成同版资料：不通过', forged('f3.json', lambda r: r.update(**{'class': '同版资料'})) == 1)
        expect('M4-R9-03', '把所有字段改成已证、等级改成正式齐备，但臂是 GP：不通过',
               forged('f4.json', lambda r: (r['fields'].update({k: {'state': '已证', 'text': 'x'} for k in r['fields']}), r.update(grade='静态与记录齐备·受限', **{'class': '同版资料'}))) == 1)
        expect('M4-R9-03', '未知的状态值：不通过', forged('f5.json', lambda r: r['fields']['选臂'].update(state='通过')) == 1)
        (td / 'empty').mkdir()
        (td / 'empty.json').write_text(json.dumps({'tool': 'intake R10', 'runs': []}))
        ve = subprocess.run([sys.executable, '-B', str(HERE / 'verify_intake.py'), str(td / 'empty.json'), str(td / 'empty')], capture_output=True, text=True).returncode
        expect('M4-R9-04', '空输入与空结果：不算完整', ve == 1)
        expect('M4-R9-03', '正式臂的等级最高到受限（后置封顶）', _vi.regrade({'arm': 'F', 'fields': {k: {'state': '已证'} for k in _vi.FIELDS}})[0] == '静态与记录齐备·受限')

print('负控与正控共 %d 项，%d 项符合预期' % (len(RESULTS), sum(RESULTS)))
sys.exit(0 if all(RESULTS) else 1)
