#!/usr/bin/env python3
"""entrycheck · 核对两个进包入口对同一份补丁给出相同结论，不一致就挡住。供 F1 等作者在不改已冻材料的前提下调用。

    python3 -B entrycheck.py <A1 目录> <patch.py> <on|split> [--night-a1] [--dir <已生成的五库目录>] [--json 报告]

做的事：
  1. 核对本目录 grade.py 是冻结终稿（gradelock）。
  2. 入口一：apply219.build(…, package=True)，在内存里出五库。
  3. 入口二：msl219.check_texts(…, package=True)，对同一组文本再判一次；给了 --dir 时，另对磁盘上的五库判一次，
     并要求磁盘文件与入口一的产物逐字节相同。
  4. 两个入口的 FAIL 集合、night 链记录、逐库“新增与被改函数”清单必须相同，否则退出码 1。
  5. 另列 night 与 hardware 不同的函数，确认只是 at_night 的定义和调用写法（即 night 等于特化结果）。
不写任何库文件。退出码 0 表示两个入口一致且都 0 FAIL。
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply219  # noqa: E402
import gradelock  # noqa: E402
import msl219 as m  # noqa: E402

# 工具指纹在载入后立刻登记（含本脚本和加载器），不等到运行结束再读
TOOLS = {n: gradelock.digest(Path(__file__).resolve().with_name(n)) for n in ('entrycheck.py', 'apply219.py', 'msl219.py', 'grade.py', 'gradelock.py')}


def key(fs, cats=None):
    return sorted((f['cat'], f['lib'], f['where'], f['msg']) for f in fs if f['level'] == 'FAIL' and (cats is None or f['cat'] in cats))


def main(argv):
    night_a1, dirp, js, rest, i = False, None, None, [], 1
    while i < len(argv):
        if argv[i] == '--night-a1':
            night_a1, i = True, i + 1
        elif argv[i] in ('--dir', '--json'):
            if argv[i] == '--dir':
                dirp = Path(argv[i + 1])
            else:
                js = argv[i + 1]
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    if len(rest) != 3 or rest[2] not in ('on', 'split'):
        print(__doc__)
        return 2
    a1, patch, mode = rest
    gradelock.load()
    bases, outs, fs1 = apply219.build(apply219.load(patch), a1, mode, package=True, night_a1=night_a1)
    fs2 = m.check_texts(bases, outs, mode, package=True, night_a1=night_a1)
    static1 = [f for f in fs1 if f['cat'] != '契约']          # 契约项只有入口一有，单列
    lines, ok = [], True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        lines.append('%s %s' % ('一致' if good else '不一致', text))
    say(key(static1) == key(fs2), '两个入口的静态 FAIL 集合（入口一 %d 条，入口二 %d 条）' % (len(key(static1)), len(key(fs2))))
    pick = lambda fs, cat: sorted((f['lib'], f['level'], f['msg']) for f in fs if f['cat'] == cat)
    say(pick(static1, '链') == pick(fs2, '链'), '特化链记录（含 night）')
    say(pick(static1, '形状') == pick(fs2, '形状'), '逐库新增与被改函数清单')
    contract = [f for f in fs1 if f['cat'] == '契约' and f['level'] == 'FAIL']
    if dirp is not None:
        disk = {l: m.read(dirp / (l + '.metal')) for l in m.LIBS if (dirp / (l + '.metal')).is_file()}
        same = [l for l in m.LIBS if disk.get(l) == outs.get(l)]
        say(len(same) == 5, '磁盘上的五库与补丁现场产物逐字节相同（%d/5）' % len(same))
        # 走真实的目录入口：目录杂项、冻结值比对都在 check_set 里，不能用两次空 FAIL 相等来代替
        fs3 = m.check_set(a1, dirp, mode, frozen={l: m.sha256(t) for l, t in outs.items()}, package=True, night_a1=night_a1)
        dir_fail = key(fs3)
        say(not dir_fail, '磁盘目录走 check_set（含目录杂项与冻结值比对）FAIL %d 条' % len(dir_fail))
    diff = []
    if 'hardware' in outs and 'night' in outs:
        uh, un = m.Unit(outs['hardware']), m.Unit(outs['night'])
        diff = sorted(n for n in set(uh.fns) | set(un.fns) if n not in uh.fns or n not in un.fns or m.norm(uh.fns[n].code) != m.norm(un.fns[n].code))
        try:
            exact = m.specialize(outs['hardware'], 'night') == outs['night']
        except m.Drift:
            exact = False
        lines.append('说明 night 与 hardware 文本不同的函数 %d 个；night 逐字节等于 特化(hardware, night)：%s%s' % (
            len(diff), exact, '（已声明原文回退）' if night_a1 else ''))
    fails = len(key(fs2)) + len(contract) + (len(key(fs3)) if dirp is not None else 0)
    lines.append('入口二静态 FAIL %d 条，入口一契约 FAIL %d 条' % (len(key(fs2)), len(contract)))
    verdict = ok and fails == 0
    lines.append('结论：%s' % ('两个入口一致且 0 FAIL' if verdict else '挡住：入口不一致或有 FAIL'))
    print('\n'.join(lines))
    for f in (contract + [f for f in fs2 if f['level'] == 'FAIL'])[:8]:
        print('FAIL %s %s %s · %s' % (f['lib'], f['cat'], f['where'], f['msg'][:160]))
    if js:
        Path(js).write_text(json.dumps({'tool': 'entrycheck R7', 'patch': str(patch), 'patch_sha256': m.sha256(m.read(patch)), 'mode': mode, 'night_a1': night_a1,
                                        'tools': TOOLS,
                                        'lines': lines, 'out_sha256': {l: m.sha256(t) for l, t in outs.items()}, 'night_diff_functions': diff,
                                        'verdict': verdict}, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if verdict else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
