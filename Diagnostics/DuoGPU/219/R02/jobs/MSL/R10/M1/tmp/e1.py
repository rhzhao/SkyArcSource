import pathlib
def edit(path, pairs):
    p = pathlib.Path(path); s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80]); s = s.replace(old, new)
    p.write_text(s)
s = pathlib.Path('intake.py').read_text()
# 01：删掉主库 5 的 a1 特判
a = s.index("        elif lid == 5 and sha == a1:")
b = s.index("        else:\n            run.put('库来源', '违例'", a)
s = s[:a] + s[b:]
# 05：能见度多源
a = s.index("def read_visibility(flight_csv):"); b = s.index("def evidence_class(run_grade):")
s = s[:a] + '''VIS_METRES = (0, 16000, 8000, 3500)      # 与 M5 selection.py 同表：枚举 0-3 对应的米值


def read_visibility(paths):
    """从 flight.csv、route218.csv 的 visibility（枚举 0-3）和 visibility_m（米）读能见度。返回 (值或 None, 问题或 None)。

    没有任何一列：(None, None)，即缺证。取值非法，或不同来源、不同行给出不同的值：(None, 问题)，即矛盾。绝不由库号反推。
    """
    seen, used = set(), []
    for path in paths:
        try:
            with open(path, newline='') as fh:
                rows = list(csv.DictReader(fh))
        except OSError:
            continue
        for name, domain in (('visibility', ('0', '1', '2', '3')), ('visibility_m', tuple(str(x) for x in VIS_METRES))):
            if rows and name in rows[0]:
                used.append('%s:%s' % (Path(path).name, name))
                for r in rows:
                    if r[name] not in domain:
                        return None, '%s 的 %s 有非法值 %r' % (Path(path).name, name, r[name])
                    seen.add(domain.index(r[name]))
    if len(seen) > 1:
        return None, '能见度多处不同值（%s 给出 %s）' % (used, sorted(seen))
    return (seen.pop() if seen else None), None


''' + s[b:]
pathlib.Path('intake.py').write_text(s)
edit('intake.py', [
 ('"""intake · M1 R9 收件验证器。', '"""intake · M1 R10 收件验证器。'),
 ("{'tool': 'intake R9',", "{'tool': 'intake R10',"),
 ("md = ['# 收件验证 · M1 R9'", "md = ['# 收件验证 · M1 R10'"),
 ("            vis = read_visibility(run.path / 'data' / 'flight.csv')\n            verdict, why = libtable3.judge(lid, period, quality, weather, noct, vis)\n",
  "            vis, vprob = read_visibility([run.path / 'data' / 'flight.csv', run.path / 'data' / 'route218.csv'])\n"
  "            verdict, why = ('自报矛盾', vprob) if vprob else libtable3.judge(lid, period, quality, weather, noct, vis)\n"),
 ("        if arm in HOST_ARMS:\n            ok = origin == 'A' and sha == a1",
  "        if lid not in (0, 1, 2, 3, 4):\n"
  "            run.put('库来源', '违例', 'route 的主库编号是 %d。主路由只会写 0 到 4（scene.rs 1109-1113），5 只用于夜间城镇 PSO，不会出现在这一列' % lid)\n"
  "        elif arm in HOST_ARMS:\n            ok = origin == 'A' and sha == a1"),
 ("                and r.get('cand_dir') and Path(r['cand_dir']).resolve() == Path(src[2]) and r.get('cand_sha256') == ctx['slots'].get(src[2])]\n",
  "                and r.get('cand_dir') and Path(r['cand_dir']).resolve() == Path(src[2]) and r.get('cand_sha256') == ctx['slots'].get(src[2])\n"
  "                and (arm == 'GP' or (r.get('mode') == 'split') == (arm in SPLIT_ARMS))]      # 正式臂：GS、FS 配 split，其余配 on\n"
  "        run.bound = recs\n"),
 ("    if meta.get('plane') is None:\n        run.put('诊断平面', '已证', '非诊断运行，无平面')",
  "    if meta.get('plane') is not None and arm != 'GP':\n"
  "        run.put('诊断平面', '违例', '只有诊断臂 GP 可以登记平面，臂 %s 的 run.json 却写了 plane=%s' % (arm, meta.get('plane')))\n"
  "    elif meta.get('plane') is None and sha and meta.get('library_sha256') not in (None, sha):\n"
  "        run.put('诊断平面', '违例', '运行头 run.json 的 library_sha256 %s… 与 route 的库指纹 %s… 不同' % (str(meta.get('library_sha256'))[:12], sha[:12]))\n"
  "    elif meta.get('plane') is None:\n        run.put('诊断平面', '已证', '非诊断运行，无平面；运行头的库指纹与 route 相同或未写')"),
 ("            elif lid == 1 and not n5:\n                town_missing = True",
  "            elif lid == 1 and not n5:\n                town_missing = True\n"
  "            elif lid == 1:              # 混合夜间 1/5：城镇库单独核，对本臂票据的 night 槽\n"
  "                bound = getattr(run, 'bound', [])\n"
  "                if arm in HOST_ARMS:\n"
  "                    if loaded['night'][1] != msl219.A1_SHA['night']:\n                        bad.append('不换库的臂，城镇库 night 却不是 A1 原文')\n"
  "                elif not bound:\n                    town_noticket = True\n"
  "                elif loaded['night'][1] != bound[0]['cand_sha256'].get('night'):\n                    bad.append('城镇库 night 的指纹与本臂票据的 night 槽不同')\n"
  "                elif bound[0].get('night_policy') == 'a1' and loaded['night'][1] != msl219.A1_SHA['night']:\n                    bad.append('票据声明 night 原文回退，城镇库却不是 A1 原文')\n"
  "                else:\n                    run.limits.append('夜间混合 1/5：城镇库加载记录的指纹与票据 night 槽相同。这不代表城镇 PSO 实际用了它')"),
 ("        town_missing = False\n", "        town_missing = town_noticket = False\n"),
 ("        elif town_missing:\n", "        elif town_noticket:\n            run.put('启动日志', '缺证', '夜间混合 1/5：城镇库已加载，但没有对本臂源目录五槽的票据可核它的指纹')\n        elif town_missing:\n"),
 ("        run.grade = '静态与记录齐备（未验画质/命中/同代）'",
  "        # 后置封顶：grade.py 不动，但没有包外清单和实际绑定证明时，收件等级最高到受限（R9 裁定，与 M5 一致）\n"
  "        run.limits.append('后置封顶：没有包外清单与实际绑定证明，等级最高到受限')\n        run.grade = '静态与记录齐备·受限'"),
 ("LIB_ID = {0:", "SPLIT_ARMS = ('GS', 'FS', 'GCS3')\nFIELDS = ('选臂', '单一库', '跨表序号', '选库规则', '库来源', '库源文', 'M1 静审', '诊断平面', '启动日志', '飞行状态', '结束状态', '文件指纹', '帧文件')\nLIB_ID = {0:"),
])
print('intake ok')
