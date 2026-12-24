#!/usr/bin/env python3
"""negctl · M1 R4 负控自测。逐条复现 M4-R1-01..07、M4-R2-01..05、M4-R3-01..04 的反例和裁定口径，要求工具拦下。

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
import grade  # noqa: E402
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
               [f[k]['state'] for k in ('选库规则', '库来源', '飞行状态', '库源文')] == ['已证', '已证', '已证', '缺证'], str({k: v['state'] for k, v in f.items()}))
        f = stage('wronglib', sub('data/route218.csv', ',GP,3,', ',GP,2,'))
        expect('收件', '晴黄昏 q1 却记 library=2：选库规则违例', f['选库规则']['state'] == '违例')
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

# ---- 分级
good = {'tool': 'msl219 R4', 'mode': 'on', 'package': True, 'cand_sha256': {l: '0' * 64 for l in m.LIBS},
        'findings': [{'level': 'INFO', 'cat': '形状', 'lib': l} for l in m.LIBS] + [{'level': 'INFO', 'cat': '链', 'lib': l} for l in ('daylight', 'nocturnal', 'clear_dusk', 'night')]}
expect('M4-R3-08', '分级：进包、零放行、结构完整 → 准入', grade.receipt_grade(good)[0] == '准入')
expect('M4-R3-08', '分级：只放行 reflectedHit → 诊断', grade.receipt_grade(dict(good, package=False, allow_ray_kernel=['reflectedHit']))[0] == '诊断')
expect('M4-R3-08', '分级：非进包但零放行 → 诊断，不是准入', grade.receipt_grade(dict(good, package=False))[0] == '诊断')
for name, bad_r in (('带 waive', dict(good, waive=['导数'])), ('放行其他求交核', dict(good, package=False, allow_ray_kernel=['reliefHit'])),
                    ('findings 只剩一条 INFO', dict(good, findings=[{'level': 'INFO'}])), ('含 FAIL', dict(good, findings=good['findings'] + [{'level': 'FAIL'}])),
                    ('缺一个库的指纹', dict(good, cand_sha256={l: '0' * 64 for l in m.LIBS[:4]})), ('R3 工具的收据', dict(good, tool='msl219 R3')), ('off 模式', dict(good, mode='off'))):
    expect('M4-R3-08', '分级：%s → 无效' % name, grade.receipt_grade(bad_r)[0] == '无效')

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
        expect('M4-R3-04', 'gp219 元数据平面与运行不符：帧文件缺证', r1['fields']['帧文件']['state'] == '缺证', r1['fields']['帧文件']['text'][:60])
        r1 = stage4('twolines', lambda d: (d / 'launch.log').write_text((d / 'launch.log').read_text() + [x for x in (d / 'launch.log').read_text().splitlines() if x.startswith('Duo219 requested=')][0] + '\n'))
        expect('M4-R3-04', '启动行重复：启动日志缺证', r1['fields']['启动日志']['state'] == '缺证')
        r1 = stage4('badpost', text_sub('launch.log', 'post=7995', 'post=0000'))
        expect('M4-R3-04', '启动行的 post 指纹不是 A1：启动日志缺证', r1['fields']['启动日志']['state'] == '缺证')
        r1 = stage4('dupserial', text_sub('data/route218.csv', '\n2,GP,', '\n1,GP,'))
        expect('M4-R3-04', 'route 序号重复：跨表序号缺证', r1['fields']['跨表序号']['state'] == '缺证')
        sha_ge = '2c4561ad86460189c06eab1c457f593c379d7e9b09b6d23344d2ad3e0e41241a'
        (td / 'wrongslot.json').write_text(json.dumps(dict(good, package=False, cand_sha256=dict({l: '0' * 64 for l in m.LIBS}, daylight=sha_ge))))
        (td / 'rightslot.json').write_text(json.dumps(dict(good, package=False, cand_sha256=dict({l: '0' * 64 for l in m.LIBS}, clear_dusk=sha_ge))))
        libdir = td / 'libs' / 'G-E'
        libdir.mkdir(parents=True)
        r1 = stage4('slot', lambda d: None, ['--m1', str(td / 'wrongslot.json')])
        expect('M4-R3-04', '收据里指纹登记在别的库槽位：M1 静审缺证', r1['fields']['M1 静审']['state'] == '缺证')
        r1 = stage4('slotok', lambda d: None, ['--m1', str(td / 'rightslot.json')])
        expect('M4-R3-04', '收据槽位对上且为诊断级、臂为 GP：M1 静审已证（诊断级），等级至多诊断取证',
               r1['fields']['M1 静审']['state'] == '已证' and '诊断' in r1['fields']['M1 静审']['text'] and r1['grade'] in ('缺证', '诊断取证'), r1['grade'])

print('负控与正控共 %d 项，%d 项符合预期' % (len(RESULTS), sum(RESULTS)))
sys.exit(0 if all(RESULTS) else 1)
