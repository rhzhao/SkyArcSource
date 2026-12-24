#!/usr/bin/env python3
"""negctl · M1 R2 负控自测。逐条复现 M4-R1-01..07 的反例，要求工具拦下。

    python3 -B negctl.py [A1 目录]

全部在内存里对冻结 A1 构造，不落盘（只在本目录 tmp/ 下建两个空壳目录测退出码）。
每行 PASS 表示行为符合预期：负控被拦下，或正控不误报。退出码 0 当且仅当全部 PASS。
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import apply219  # noqa: E402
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
expect('正控', '五库只加标记，整组 0 FAIL，三条特化链成立',
       not cats(fs) and sum(f['cat'] == '链' and f['level'] == 'INFO' for f in fs) == 3, str(cats(fs)))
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

print('负控与正控共 %d 项，%d 项符合预期' % (len(RESULTS), sum(RESULTS)))
sys.exit(0 if all(RESULTS) else 1)
