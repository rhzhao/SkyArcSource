import pathlib
def edit(path, pairs):
    p = pathlib.Path(path); s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80]); s = s.replace(old, new)
    p.write_text(s)

# ---- libtable3：libtable2 去掉“缺能见度凭观测 3 判一致”的特例。旧表不动，换文件名
s = pathlib.Path('libtable2.py').read_text()
a = s.index("        if period == 1 and quality == 1 and weather == 0 and visibility is None and type(period) is int:")
b = s.index("        return '缺证', why\n", a)
s = s[:a] + ("        if period == 1 and quality == 1 and weather == 0 and visibility is None and type(period) is int and observed in (0, 1):\n"
             "            # 两种可能的预期（2 或 3）都是特化库，所以观测到 0、1 仍可判回退；观测到 2 或 3 则一律不可判\n"
             "            return '真实回退', '自报晴黄昏均衡档却观测到 %d，特化库没有被选中' % observed\n") + s[b:]
s = s.replace('"""libtable2 · 飞行选库公共表第二版（取代 libtable.py，旧表保留不动）。', '"""libtable3 · 飞行选库公共表第三版（取代 libtable2.py，旧表保留不动）。')
old = "    '一致'      观测值与自报值推出的预期相符；或黄昏均衡档观测到 3 且自报天气为 0（此时观测本身说明晴且无雾）"
assert s.count(old) == 1
s = s.replace(old, "    '一致'      观测值与自报值推出的预期相符。缺能见度的晴黄昏没有预期，观测到 2 或 3 都是缺证：\n"
                   "                观测到 3 只说明当时选了 clear_dusk，不能反过来当作能见度的记录")
s += '''

def facts(observed, period, quality, weather, nocturnal_loaded, visibility=None):
    """把三件事分开报：有没有观测、能不能由自报值独立预测、两者是否相符。推导出来的东西永远不记成观测。"""
    want, why = expected(period, quality, weather, nocturnal_loaded, visibility)
    seen = type(observed) is int
    return {'有观测': seen, '可独立预测': bool(want), '相符': (observed in want) if (seen and want) else None, '预期': sorted(want), '说明': why}
'''
pathlib.Path('libtable3.py').write_text(s)

edit('intake.py', [
 ("import libtable2  # noqa: E402\n", "import libtable3  # noqa: E402\n"),
 ("    return libtable2.expected(period, quality, weather, nocturnal_loaded, None)", "    return libtable3.expected(period, quality, weather, nocturnal_loaded, None)"),
 ('"""intake · M1 R8 收件验证器。', '"""intake · M1 R9 收件验证器。'),
 ("{'tool': 'intake R8',", "{'tool': 'intake R9',"),
 ("md = ['# 收件验证 · M1 R8'", "md = ['# 收件验证 · M1 R9'"),
 ("            verdict, why = libtable2.judge(lid, period, quality, weather, noct, ctx.get('visibility', {}).get(str(run.path)))",
  "            vis = read_visibility(run.path / 'data' / 'flight.csv')\n"
  "            verdict, why = libtable3.judge(lid, period, quality, weather, noct, vis)\n"
  "            fx = libtable3.facts(lid, period, quality, weather, noct, vis)\n"
  "            why += '；有观测 %s，可独立预测 %s，相符 %s，能见度 %s' % (fx['有观测'], fx['可独立预测'], fx['相符'], '未记录' if vis is None else vis)"),
 ("        elif lid == 5 and sha == a1 and any(r.get('night_policy') == 'a1' for r in ctx['receipts'].get(('night', sha), [])):\n"
  "            run.put('库来源', '已证', 'night 逐库原文回退：收据声明 night_policy=a1，实跑的 night 是 A1 原文')\n"
  "            run.limits.append('本次运行跑的是回退到 A1 的 night')\n",
  "        elif lid == 5 and sha == a1:\n"
  "            # 夜库 A1 原文回退：与静审同一套绑定。必须是 check 收据、检查的就是本臂（或本平面）的源目录、五槽全等、声明 a1\n"
  "            want_dir = meta.get('plane') or arm\n"
  "            dirs = [c[2] for c in known.get(sha, []) if c[0] == want_dir and c[1] == 'night']\n"
  "            bound = [r for r in ctx['receipts'].get(('night', sha), []) for d in dirs\n"
  "                     if str(r.get('tool', '')).startswith('msl219') and not receipt_guard.entry_mixing(r) and r.get('night_policy') == 'a1'\n"
  "                     and r.get('cand_dir') and Path(r['cand_dir']).resolve() == Path(d) and r.get('cand_sha256') == ctx['slots'].get(d)]\n"
  "            if bound:\n"
  "                run.put('库来源', '已证', 'night 逐库原文回退：有对本臂源目录五槽的 a1 收据，实跑的 night 是 A1 原文')\n"
  "                run.limits.append('本次运行跑的是回退到 A1 的 night')\n"
  "            else:\n"
  "                run.put('库来源', '缺证', '夜库是 A1 原文，但没有对本臂源目录五槽的 a1 check 收据。别的臂、诊断库、apply 记录或跨包的收据不能借来说明这是声明过的回退')\n"),
 ("    return 1 if c['拒收'] else 0\n", "    return 10 if c['拒收'] else 0      # 10 专指“读到矛盾而拒收”。程序自身出错走下面的 2，不与拒收混用\n"),
 ("if __name__ == '__main__':\n    sys.exit(main(sys.argv))",
  "if __name__ == '__main__':\n    try:\n        code = main(sys.argv)\n    except Exception as e:            # 任何未预料的异常都是运行失败，不是拒收\n"
  "        import traceback\n        traceback.print_exc()\n        print('intake 运行失败：%s: %s' % (type(e).__name__, e))\n        code = 2\n    sys.exit(code)"),
 ("退出码：有拒收 1，否则 0。0 只表示没有读到矛盾，不表示证据齐全。", "退出码：0 没有读到矛盾（不表示证据齐全）；10 有拒收；2 程序运行失败或用法错误。"),
 ("def evidence_class(run_grade):",
  "def read_visibility(flight_csv):\n"
  "    \"\"\"只从记录里读能见度枚举（0-3）。没有这一列、取值不恒定或越界，一律返回 None。绝不由库号反推。\"\"\"\n"
  "    try:\n        with open(flight_csv, newline='') as fh:\n            rows = list(csv.DictReader(fh))\n    except OSError:\n        return None\n"
  "    vals = {r.get('visibility') for r in rows}\n"
  "    if len(vals) != 1:\n        return None\n    v = vals.pop()\n"
  "    return int(v) if isinstance(v, str) and v in ('0', '1', '2', '3') else None\n\n\ndef evidence_class(run_grade):"),
 ("        loaded = dict((n, (o, s)) for n, o, s in re.findall(r'\\b(hardware|daylight|clear_dusk|nocturnal|night)=([^:\\s]+):(\\S+)', line))",
  "        slots_seen = re.findall(r'\\b(hardware|daylight|clear_dusk|nocturnal|night)=([^:\\s]+):(\\S+)', line)\n"
  "        loaded = dict((n, (o, s)) for n, o, s in slots_seen)\n"
  "        slot_count = Counter(n for n, _, _ in slots_seen)"),
 ("        want = 'A' if arm in HOST_ARMS else arm\n",
  "        dup = sorted(n for n, k in slot_count.items() if k > 1)\n"
  "        gone = sorted(set(msl219.LIBS) - set(slot_count))\n"
  "        if dup:\n            bad.append('启动行里这些槽出现多次：%s' % dup)\n"
  "        want = 'A' if arm in HOST_ARMS else arm\n"),
])
s = pathlib.Path('intake.py').read_text()
assert s.count("    if len(rest_unused := []) ") == 0
pathlib.Path('intake.py').write_text(s)
print('ok')
