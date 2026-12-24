#!/usr/bin/env python3
"""intake · M1 R10 收件验证器。只读，不依赖构建号，不改任何判分工具或被读目录。

    python3 -B intake.py --out <目录> --baseline-src <src218> --a1 <A1 目录>
        --images <运行批次目录>…            每个目录下的 <批次>/<运行>/run.json，或直接是运行目录
        --proof <构建号>=<该包 proof/src>…   提供 bench219/<臂>/<库>.metal 源文和该构建的 scene.rs
        [--libs <构建号>=<目录>…]            另外的库源文目录，结构为 <名字>/<库>.metal（如 planes.py 的产物）
        [--m1 <msl219 check --json 报告>…]   带 cand_sha256 的 M1 收据，按库指纹绑定
        [--pair <M5 gi-pair report.json>…]   只转述其自报状态并核对运行编号与登记指纹
        [--archive <M5 归档目录>…]           如 images/b221/m5east：只转述其中 result.json、pair-*.json 和日志里的失败行
        [--no-hash]                          不重算 complete.json 里的文件指纹

每个运行逐字段给出三种状态之一：
    已证  本工具自己读到并核对过，写明依据
    缺证  没有可核对的材料，写明缺什么。缺证不是通过
    违例  读到了，且与规则或其他记录矛盾
不在本工具能力内的字段（逐像素、命中、相机、同代快照、编译）恒为缺证并单列。
每个运行另给一个证据等级（收据分级见 grade.py）：
    拒收                                    有违例。读到且矛盾的一律违例，不降为缺证
    缺证                                    有字段没有可核对的材料
    A 基线记录                              不换库的臂，记录齐全
    诊断取证                                记录齐全，库是诊断臂或收据为诊断级。不得作为准入依据
    静态与记录齐备·受限                     记录齐全，收据为受限准入（回读自冻、split 对照、night 混源之一）
    静态与记录齐备（未验画质/命中/同代）    记录齐全，收据为准入级。不是发布批准
退出码：0 没有读到矛盾（不表示证据齐全）；10 有拒收；2 程序运行失败或用法错误。
"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gradelock  # noqa: E402
import libtable3  # noqa: E402
import receipt_guard  # noqa: E402

grade = gradelock.load()        # 只认冻结终稿，指纹不符即拒绝运行
import msl219  # noqa: E402

SPLIT_ARMS = ('GS', 'FS', 'GCS3')
FIELDS = ('选臂', '单一库', '跨表序号', '选库规则', '库来源', '库源文', 'M1 静审', '诊断平面', '启动日志', '飞行状态', '结束状态', '文件指纹', '帧文件')
LIB_ID = {0: 'raster', 1: 'hardware', 2: 'daylight', 3: 'clear_dusk', 4: 'nocturnal', 5: 'night'}
HOST_ARMS = ('A', 'VS', 'VO', 'V')        # 不换库的臂，库必须是 A 原文
OUT_OF_SCOPE = ('逐像素一致', '命中图元与距离', '相机位姿', '同代快照与各效果发布代号', 'Metal 编译与寄存器')
_RULE_FNS = ('use_daylight', 'use_clear_dusk', 'use_night_town')


def _rule_text(scene_rs):
    text = Path(scene_rs).read_text(encoding='utf-8')
    out = []
    for fn in _RULE_FNS:
        m = re.search(r'^fn %s\(.*?^}' % fn, text, re.S | re.M)
        out.append(m.group(0) if m else '')
    out += re.findall(r'self\.experiment218\.library\s*=[^\n]*\n(?:\s*else[^\n]*\n)*', text)
    out += re.findall(r'if self\.nocturnal[^\n]*experiment218\.library\s*=\s*4[^\n]*', text)
    return out


def expected_library(period, quality, weather, nocturnal_loaded):
    """公共选库表，见 libtable.py。"""
    return libtable3.expected(period, quality, weather, nocturnal_loaded, None)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


class Run:
    def __init__(self, path):
        self.path = Path(path)
        self.fields = {}
        self.limits = []

    def put(self, name, state, text):
        self.fields[name] = {'state': state, 'text': text}

    def js(self, rel):
        p = self.path / rel
        try:
            return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None
        except ValueError:
            return None


def examine(run, ctx):
    meta = run.js('run.json') or {}
    build, arm = meta.get('build'), meta.get('arm', '?')
    period, quality, weather = meta.get('period'), meta.get('quality'), meta.get('weather')
    run.head = {'run': meta.get('run'), 'build': build, 'arm': arm, 'plane': meta.get('plane'), 'period': period,
                'quality': quality, 'weather': weather, 'mode': meta.get('mode')}
    known = ctx['known'].get(build, {})
    nora = run.js('data/nora219.json') or run.js('data/photos219.json')
    # ---- 路由记录
    rows, route = [], run.path / 'data' / 'route218.csv'
    if route.is_file():
        with open(route, newline='') as fh:
            rows = list(csv.DictReader(fh))
    if not rows:
        for f in ('选臂', '单一库', '跨表序号', '选库规则', '库来源', '库源文', 'M1 静审'):
            run.put(f, '缺证', '没有 data/route218.csv 记录')
        sha = lid = None
    else:
        keys = Counter((r['library'], r['library_sha256'], r.get('library_origin', ''), r['requested'], r['actual'],
                        r.get('arm', ''), r.get('resources', '')) for r in rows)
        (lid, sha, origin, req, act, rarm, res), n = keys.most_common(1)[0]
        lid = int(lid)
        if len(keys) == 1:
            run.put('单一库', '已证', '%d 行全部为 library=%d %s… resources=%s' % (n, lid, sha[:12], res))
        else:
            run.put('单一库', '违例', '%d 行里出现 %d 种库或选择组合' % (len(rows), len(keys)))
        serials = [r['serial'] for r in rows]
        if serials == [str(k) for k in range(1, len(rows) + 1)]:
            run.put('跨表序号', '已证', 'route 的 serial 为 1..%d，唯一且连续' % len(rows))
        else:
            run.put('跨表序号', '缺证', 'route 的 serial 不是唯一连续的 1..%d，逐帧记录无法可靠对行' % len(rows))
        if req == act == arm == rarm:
            run.put('选臂', '已证', 'route 的 requested、actual、arm 与 run.json 都是 %s' % arm)
        else:
            run.put('选臂', '违例', 'run.json=%s route arm=%s requested=%s actual=%s' % (arm, rarm, req, act))
        # 选库规则：先确认该构建的 scene.rs 选库代码与 218 相同
        libs = ((nora or {}).get('lab') or {}).get('libs') or {}
        entry = libs.get('nocturnal') if isinstance(libs, dict) else None
        noct = entry.get('loaded') if isinstance(entry, dict) and entry.get('loaded') in (True, False) else None
        if build not in ctx['rule_ok']:
            run.put('选库规则', '缺证', '没有构建 %s 的 scene.rs，无法确认选库规则与 218 相同' % build)
        elif not ctx['rule_ok'][build]:
            run.put('选库规则', '缺证', '构建 %s 的 scene.rs 选库代码与 218 不同，规则需重写' % build)
        elif meta.get('mode') not in ('nora-photos', 'photos', 'nora', 'route', 'timed', 'flight'):
            run.put('选库规则', '缺证', '模式 %s 是否属于飞行选库路径未核对' % meta.get('mode'))
        else:
            vis, vprob = read_visibility([run.path / 'data' / 'flight.csv', run.path / 'data' / 'route218.csv'])
            verdict, why = ('自报矛盾', vprob) if vprob else libtable3.judge(lid, period, quality, weather, noct, vis)
            fx = libtable3.facts(lid, period, quality, weather, noct, vis)
            why += '；有观测 %s，可独立预测 %s，相符 %s，能见度 %s' % (fx['有观测'], fx['可独立预测'], fx['相符'], '未记录' if vis is None else vis)
            # 以 route 记录的实际选库为观测值，自报的时段、画质、天气只作一致性核对
            run.put('选库规则', {'一致': '已证', '缺证': '缺证'}.get(verdict, '违例'), '%s：时段 %s 画质 %s 天气 %s，%s' % (verdict, period, quality, weather, why))
        # 库来源：换库的臂不得静默回 A，不换库的臂必须是 A 原文
        a1 = msl219.A1_SHA.get(LIB_ID.get(lid, ''), None)
        if lid not in (0, 1, 2, 3, 4):
            run.put('库来源', '违例', 'route 的主库编号是 %d。主路由只会写 0 到 4（scene.rs 1109-1113），5 只用于夜间城镇 PSO，不会出现在这一列' % lid)
        elif arm in HOST_ARMS:
            ok = origin == 'A' and sha == a1
            run.put('库来源', '已证' if ok else '违例', '不换库的臂，origin=%s，指纹%s A1 %s' % (origin, '等于' if sha == a1 else '不等于', LIB_ID.get(lid)))
        elif origin == arm and sha != a1:
            run.put('库来源', '已证', 'origin=%s 且指纹不是 A1 原文' % origin)
        else:
            run.put('库来源', '违例', '换库的臂却 origin=%s，指纹%s A1 原文（静默回 A）' % (origin, '等于' if sha == a1 else '不等于'))
        # 库源文与 M1 静审
        want_name = meta.get('plane') or arm
        hits = known.get(sha, [])
        pick = [c for c in hits if c[0] == want_name and c[1] == LIB_ID.get(lid)]
        src = ('A', LIB_ID.get(lid), None) if sha == a1 else pick[0] if pick else None
        other = sorted({'%s/%s' % c[:2] for c in hits}) if hits and not pick and sha != a1 else []
        if src and src[1] != LIB_ID.get(lid):
            run.put('库源文', '违例', 'library=%d 却对到 %s/%s' % (lid, src[0], src[1]))
        elif src:
            run.put('库源文', '已证', '指纹对到 %s/%s.metal（本工具重算）' % src[:2])
        else:
            claim = [name for name, shas in ctx['claims'] if sha in shas]
            run.put('库源文', '缺证', ('同指纹的文本只在别的臂或别的库槽里有（%s），不能借来当本运行的源文' % other) if other else '没有见到这份库的源文' + ('；指纹只出现在登记表 %s，属对方自报' % claim[0] if claim else '，指纹未知'))
        hit = ctx['receipts'].get((LIB_ID.get(lid), sha), [])
        # 单槽命中只是线索。能用的收据必须是 check 收据，检查的目录就是本运行源文所在目录，且五个槽全部对上
        recs = [r for r in hit if src and src[2] and str(r.get('tool', '')).startswith('msl219') and not receipt_guard.entry_mixing(r)
                and r.get('cand_dir') and Path(r['cand_dir']).resolve() == Path(src[2]) and r.get('cand_sha256') == ctx['slots'].get(src[2])
                and (arm == 'GP' or (r.get('mode') == 'split') == (arm in SPLIT_ARMS))]      # 正式臂：GS、FS 配 split，其余配 on
        run.bound = recs
        run.receipt_grade = None
        if src and src[0] == 'A' and arm in HOST_ARMS:
            run.put('M1 静审', '已证', 'A 原文，无需检查')
        elif not recs:
            run.put('M1 静审', '缺证', ('有 %d 份收据命中 %s 这一个槽，但没有一份是对本运行源文目录的五槽完整检查（跨包同文、只对单槽、apply 生产记录都不算）' % (len(hit), LIB_ID.get(lid))) if hit else '没有对本运行源文目录五槽的 M1 收据')
        else:
            graded = [grade.receipt_grade(r) for r in recs]
            g, why = grade.lowest(graded)           # 多份收据取最低，与命令行顺序无关
            files = sorted({r['_file'] for r in recs})
            if g == '无效':
                run.put('M1 静审', '缺证', '%s 中有不可分级的收据：%s' % (files, '；'.join(why)))
            elif arm != 'GP' and g == '诊断':
                run.put('M1 静审', '缺证', '%s 最低为诊断级。正式臂需要准入或受限准入' % files)
            else:
                run.receipt_grade = g
                if g == '受限准入':
                    run.limits += why
                run.put('M1 静审', '已证', '%s：%d 份收据最低为%s（%s）。只是静态结论' % (files, len(recs), g, '；'.join(why)))
    # ---- 平面
    if meta.get('plane') is not None and arm != 'GP':
        run.put('诊断平面', '违例', '只有诊断臂 GP 可以登记平面，臂 %s 的 run.json 却写了 plane=%s' % (arm, meta.get('plane')))
    elif meta.get('plane') is None and sha and meta.get('library_sha256') not in (None, sha):
        run.put('诊断平面', '违例', '运行头 run.json 的 library_sha256 %s… 与 route 的库指纹 %s… 不同' % (str(meta.get('library_sha256'))[:12], sha[:12]))
    elif meta.get('plane') is None:
        run.put('诊断平面', '已证', '非诊断运行，无平面；运行头的库指纹与 route 相同或未写')
    elif not meta.get('plane_sha'):
        run.put('诊断平面', '缺证', 'run.json 有 plane=%s 但没有 plane_sha' % meta['plane'])
    elif not sha:
        run.put('诊断平面', '缺证', '有 plane_sha 但没有 route 可对')
    elif meta['plane_sha'] != sha or meta.get('library_sha256') not in (None, sha):
        run.put('诊断平面', '违例', 'plane_sha %s…、run.json library_sha256 %s…、route %s… 三者不一致' % (
            meta['plane_sha'][:12], str(meta.get('library_sha256'))[:12], sha[:12]))
    else:
        run.put('诊断平面', '已证', 'plane=%s，plane_sha 等于 route 的库指纹%s' % (
            meta['plane'], '' if meta.get('library_sha256') else '（run.json 未写 library_sha256）'))
    # ---- 启动日志
    log = run.path / 'launch.log'
    log_text = log.read_text(errors='replace') if log.is_file() else ''
    lines = re.findall(r'^Duo\d+ requested=.*$', log_text, re.M)
    if re.search(r'^Duo\d+ stale\b', log_text, re.M):
        run.put('启动日志', '违例', 'launch.log 里有 Duo… stale：运行期出现与冻结表不一致的请求')
    elif len(lines) > 1:
        run.put('启动日志', '违例', 'Duo… requested= 行有 %d 条，应恰好 1 条' % len(lines))
    elif len(lines) != 1:
        run.put('启动日志', '缺证', '没有 launch.log，或其中 Duo… requested= 行有 %d 条（应恰好 1 条）' % len(lines))
    elif sha is None:
        run.put('启动日志', '缺证', '有启动行但没有 route 可对')
    else:
        line = lines[0]
        kv = dict(re.findall(r'\b(apple|post|res)=(\S+)', line))
        head = re.match(r'Duo\d+ requested=(\S+) actual=(\S+)', line)     # rt=[…] 里还有一个 requested=，只认行首这一对
        kv['requested'], kv['actual'] = head.groups() if head else (None, None)
        slots_seen = re.findall(r'\b(hardware|daylight|clear_dusk|nocturnal|night)=([^:\s]+):(\S+)', line)
        loaded = dict((n, (o, s)) for n, o, s in slots_seen)
        slot_count = Counter(n for n, _, _ in slots_seen)
        name, bad = LIB_ID.get(lid), []
        if kv.get('requested') != arm or kv.get('actual') != arm:
            bad.append('requested=%s actual=%s，臂是 %s' % (kv.get('requested'), kv.get('actual'), arm))
        if loaded.get(name, (None, None))[1] != sha:
            bad.append('启动时加载的 %s 指纹与 route 不同' % name)
        if kv.get('apple') != msl219.A1_SHA['apple'] or kv.get('post') != msl219.A1_SHA['post']:
            bad.append('apple 或 post 不是 A1 原文')
        if kv.get('res') != res:
            bad.append('res=%s 与 route 的 resources=%s 不同' % (kv.get('res'), res))
        dup = sorted(n for n, k in slot_count.items() if k > 1)
        gone = sorted(set(msl219.LIBS) - set(slot_count))
        if dup:
            bad.append('启动行里这些槽出现多次：%s' % dup)
        want = 'A' if arm in HOST_ARMS else arm
        off = sorted(n for n, (o, s) in loaded.items() if s != '-' and o != want)
        if off:
            bad.append('这些库的来源不是 %s：%s' % (want, off))
        hw, nt = loaded.get('hardware', (None, None))[1], loaded.get('night', (None, '-'))[1]
        if arm not in HOST_ARMS and nt == msl219.A1_SHA['night'] and hw != msl219.A1_SHA['hardware']:
            run.limits.append('启动时 hardware 为候选而 night 为 A1 原文：混源，夜间混态未受运行时锁保护')
        town_missing = town_noticket = False
        if period == 3 and quality == 1:
            n4, n5 = loaded.get('nocturnal', ('', '-'))[1] != '-', loaded.get('night', ('', '-'))[1] != '-'
            if n4 and n5:
                bad.append('nocturnal 与 night 同时加载')
            elif lid == 1 and not n5:
                town_missing = True
            elif lid == 1:              # 混合夜间 1/5：城镇库单独核，对本臂票据的 night 槽
                bound = getattr(run, 'bound', [])
                if arm in HOST_ARMS:
                    if loaded['night'][1] != msl219.A1_SHA['night']:
                        bad.append('不换库的臂，城镇库 night 却不是 A1 原文')
                elif not bound:
                    town_noticket = True
                elif loaded['night'][1] != bound[0]['cand_sha256'].get('night'):
                    bad.append('城镇库 night 的指纹与本臂票据的 night 槽不同')
                elif bound[0].get('night_policy') == 'a1' and loaded['night'][1] != msl219.A1_SHA['night']:
                    bad.append('票据声明 night 原文回退，城镇库却不是 A1 原文')
                else:
                    run.limits.append('夜间混合 1/5：城镇库加载记录的指纹与票据 night 槽相同。这不代表城镇 PSO 实际用了它')
        if bad:
            run.put('启动日志', '违例', '启动行与其他记录矛盾：' + '；'.join(bad))
        elif town_noticket:
            run.put('启动日志', '缺证', '夜间混合 1/5：城镇库已加载，但没有对本臂源目录五槽的票据可核它的指纹')
        elif town_missing:
            run.put('启动日志', '缺证', '夜间主库记 1（nocturnal 未加载），但城镇用的 night 库没有加载记录，夜间路径不完整')
        else:
            run.put('启动日志', '已证', '唯一启动行；requested、actual、所选库指纹、apple、post、res、各库来源与 route 一致；night=%s:%s%s' % (loaded.get('night', ('?', '?')) + ('；启动行里没有出现的槽：%s' % gone if gone else '',)))
    # ---- 飞行状态
    flight = run.path / 'data' / 'flight.csv'
    if not flight.is_file():
        run.put('飞行状态', '缺证', '没有 data/flight.csv')
    else:
        with open(flight, newline='') as fh:
            fr = list(csv.DictReader(fh))
        bad = [k for k, want in (('low_power', '0'), ('interrupted', '0'), ('quality', str(quality)), ('period', str(period)), ('weather', str(weather)))
               if fr and k in fr[0] and any(r[k] != want for r in fr)]
        absent = [k for k in ('low_power', 'interrupted', 'quality', 'period', 'weather') if fr and k not in fr[0]]
        if bad:
            run.put('飞行状态', '违例', '%d 行里这些列不恒等于预期：%s' % (len(fr), bad))
        elif absent or not fr:
            run.put('飞行状态', '缺证', '缺列 %s 或无数据行' % absent)
        elif rows and len(fr) != len(rows):
            run.put('飞行状态', '违例', 'flight %d 行，route %d 行' % (len(fr), len(rows)))
        else:
            run.put('飞行状态', '已证', '%d 行 low_power、interrupted 全 0，画质、时段、天气恒定且与 run.json 一致' % len(fr))
    # ---- 结束状态
    if nora is None:
        run.put('结束状态', '缺证', '没有 data/nora219.json 或 photos219.json')
    else:
        lab = nora.get('lab') or {}
        bad = [k for k, v in (('interrupted', nora.get('interrupted')), ('recovery', nora.get('recovery')), ('run.recovery', meta.get('recovery')),
                              ('end_low_power', nora.get('end_low_power')), ('lab.partial', lab.get('partial'))) if v not in (False, 0, '')]
        if bad:
            run.put('结束状态', '违例', '这些字段不是干净值：%s' % bad)
        elif str(nora.get('build')) != str(build) or nora.get('run') != meta.get('run'):
            run.put('结束状态', '违例', '结束记录的构建或运行编号与 run.json 不同')
        elif rows and nora.get('rows') not in (None, len(rows)):
            run.put('结束状态', '违例', '结束记录 rows=%s，route %d 行' % (nora.get('rows'), len(rows)))
        else:
            run.put('结束状态', '已证', '未中断、非恢复、结束时非省电、lab.partial 为空，构建与运行编号一致')
    # ---- 文件指纹与逐帧
    comp = run.js('complete.json')
    frames = []
    data = run.path / 'data'
    files = sorted(f for f in data.rglob('*') if f.is_file()) if data.is_dir() else []
    if not comp or 'hashes' not in comp:
        run.put('文件指纹', '缺证', '没有 complete.json 的 hashes')
    elif ctx['no_hash']:
        run.put('文件指纹', '缺证', '按 --no-hash 未重算')
    else:
        bad = [rel for rel, want in comp['hashes'].items() if not (run.path / rel).is_file() or sha_file(run.path / rel) != want]
        loose = [str(f.relative_to(run.path)) for f in files if str(f.relative_to(run.path)) not in comp['hashes']]
        loose += [n + '（文件不在）' if not (run.path / n).is_file() else n for n in ('launch.log', 'run.json', 'before.json', 'after.json')
                  if not (run.path / n).is_file() or n not in comp['hashes']]     # 文件和封签条目同时缺也算缺
        if bad:
            run.put('文件指纹', '违例', '%d 个文件与 complete.json 不符：%s' % (len(bad), bad[:3]))
        elif loose:
            run.put('文件指纹', '缺证', '有 %d 个文件不在 complete.json 封签内（data 下全部文件和根目录四件套都应在）：%s' % (len(loose), loose[:4]))
        else:
            run.put('文件指纹', '已证', '%d 个文件重算后与 complete.json 一致，data 和根目录四件套都在封签内' % len(comp['hashes']))
    by_serial = {r['serial']: r for r in rows}
    sealed = bool(comp) and run.fields['文件指纹']['state'] == '已证'
    for f in files:
        if f.suffix not in ('.png', '.gp219'):
            continue
        rel = str(f.relative_to(run.path))
        fr = {'file': rel, '已证': [], '缺证': list(OUT_OF_SCOPE), '违例': []}
        fr['已证' if sealed and rel in comp.get('hashes', {}) else '缺证'].append('文件指纹')
        side = Path(str(f) + '.json')
        if f.suffix == '.gp219':
            g = None
            if side.is_file():
                try:
                    g = json.loads(side.read_text(encoding='utf-8'))
                except ValueError:
                    g = None
            if g is None:
                fr['缺证'].append('GP 元数据（没有可读的同名 .gp219.json）')
                fr['blocked'] = True
            else:
                r = by_serial.get(str(g.get('serial')))
                for name, ok in (('运行编号', g.get('run') == meta.get('run')), ('平面', g.get('plane') == meta.get('plane')),
                                 ('库指纹对 route 同序号行', bool(r) and g.get('library_sha256') == r['library_sha256'])):
                    if ok:
                        fr['已证'].append(name)
                    else:
                        fr['违例'].append('与 route 矛盾：' + name)
                fr['缺证'].append('town_sha256、same_command、seal 的含义由 M5 核对')
        else:
            fr['缺证'].append('该帧对应的 route 序号（图片没有随附记录）')
        frames.append(fr)
    blocked = [f['file'] for f in frames if f.pop('blocked', False)]
    clash = [f['file'] for f in frames if f['违例']]
    ngp = sum(f['file'].endswith('.gp219') for f in frames)
    if not frames:
        run.put('帧文件', '缺证', 'data 下没有 png 或 gp219')
    elif clash:
        run.put('帧文件', '违例', '%d 个 gp219 里有 %d 个的元数据与 route 矛盾：%s' % (ngp, len(clash), clash[:3]))
    elif blocked:
        run.put('帧文件', '缺证', '%d 个 gp219 里有 %d 个缺 GP 元数据：%s' % (ngp, len(blocked), blocked[:3]))
    else:
        run.put('帧文件', '已证', '%d 张 png、%d 个 gp219%s' % (sum(f['file'].endswith('.png') for f in frames), ngp,
                '，每个 gp219 都有元数据且运行编号、平面、库指纹与 route 同序号行一致' if ngp else '（没有 gp219）'))
    run.frames = frames
    states = Counter(v['state'] for v in run.fields.values())
    run.status = '有违例' if states['违例'] else '字段不全' if states['缺证'] else '所列字段已证'
    if states['违例']:
        run.grade = '拒收'
    elif states['缺证']:
        run.grade = '缺证'
    elif arm in HOST_ARMS:
        run.grade = 'A 基线记录'
    elif arm == 'GP' or getattr(run, 'receipt_grade', None) == '诊断':
        run.grade = '诊断取证'
    elif getattr(run, 'receipt_grade', None) == '准入' and not run.limits:
        # 后置封顶：grade.py 不动，但没有包外清单和实际绑定证明时，收件等级最高到受限（R9 裁定，与 M5 一致）
        run.limits.append('后置封顶：没有包外清单与实际绑定证明，等级最高到受限')
        run.grade = '静态与记录齐备·受限'
    else:
        run.grade = '静态与记录齐备·受限'


def add_source(ctx, table, f):
    """登记一份库源文：指纹 → [(目录名, 库名, 目录绝对路径)]，并记下该目录的五槽指纹。"""
    sha, d = msl219.sha256(msl219.read(f)), str(f.parent.resolve())
    table.setdefault(sha, []).append((f.parent.name, f.stem, d))
    ctx['slots'].setdefault(d, {})[f.stem] = sha


VIS_METRES = (0, 16000, 8000, 3500)      # 与 M5 selection.py 同表：枚举 0-3 对应的米值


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


def evidence_class(run_grade):
    """运行等级 → 对外的证据类别。收件验证不读外部封签，所以这里最高是同版资料。"""
    if run_grade in ('拒收', '缺证'):
        return '不可达'
    if run_grade.startswith('诊断取证'):
        return '诊断观测'
    return '同版资料'


def main(argv):
    opt = {'--images': [], '--proof': [], '--libs': [], '--archive': [], '--m1': [], '--pair': [], '--out': [], '--baseline-src': [], '--a1': []}
    no_hash, i = False, 1
    while i < len(argv):
        if argv[i] == '--no-hash':
            no_hash, i = True, i + 1
        elif argv[i] in opt:
            opt[argv[i]].append(argv[i + 1])
            i += 2
        else:
            print(__doc__)
            return 2
    if not (opt['--images'] and opt['--out'] and opt['--baseline-src'] and opt['--a1']):
        print(__doc__)
        return 2
    out = Path(opt['--out'][0])
    out.mkdir(parents=True, exist_ok=True)
    for lib in msl219.LIBS:
        if msl219.sha256(msl219.read(Path(opt['--a1'][0]) / (lib + '.metal'))) != msl219.A1_SHA[lib]:
            print('A1 %s 指纹不符，停止。' % lib)
            return 2
    base_rule = _rule_text(Path(opt['--baseline-src'][0]) / 'graphics/src/apple/scene.rs')
    ctx = {'slots': {}, 'known': {}, 'rule_ok': {}, 'claims': [], 'receipts': {}, 'no_hash': no_hash}
    for spec in opt['--proof']:
        b, _, src = spec.partition('=')
        b, src = int(b), Path(src)
        ctx['rule_ok'][b] = all(base_rule) and _rule_text(src / 'graphics/src/apple/scene.rs') == base_rule
        table = ctx['known'].setdefault(b, {})
        for f in sorted((src / 'graphics/src/apple/bench219').glob('*/*.metal')):
            add_source(ctx, table, f)
    for spec in opt['--libs']:
        b, _, src = spec.partition('=')
        table = ctx['known'].setdefault(int(b), {})
        for f in sorted(Path(src).glob('*/*.metal')):
            add_source(ctx, table, f)
    for p in opt['--m1']:
        j = json.loads(Path(p).read_text(encoding='utf-8'))
        j['_file'] = Path(p).name
        for lib, sha in (j.get('cand_sha256') or {}).items():
            ctx['receipts'].setdefault((lib, sha), []).append(j)
    pairs = []
    for p in opt['--pair']:
        j = json.loads(Path(p).read_text(encoding='utf-8'))
        shas = {s for plane in (j.get('registry') or {}).values() for s in plane.values()}
        ctx['claims'].append((str(p), shas))
        pairs.append((p, j))
    runs = []
    for root in opt['--images']:
        root = Path(root)
        for d in sorted({p.parent for p in list(root.glob('run.json')) + list(root.glob('*/run.json')) + list(root.glob('*/*/run.json'))}):
            r = Run(d)
            examine(r, ctx)
            runs.append(r)
    arch_out = []
    arch_md = ['', '## M5 归档（转述，不是本工具的结论）', ''] if opt['--archive'] else []
    for a in opt['--archive']:
        for d in sorted(x for x in Path(a).iterdir() if x.is_dir()):
            rec = {'dir': str(d), 'files': sorted(x.name for x in d.iterdir()), 'json': {}, 'log_flags': []}
            for jf in sorted(d.glob('*.json')):
                try:
                    j = json.loads(jf.read_text(encoding='utf-8'))
                    rec['json'][jf.name] = {k: j.get(k) for k in ('status', 'release_approved', 'review', 'reject', 'variant', 'build') if k in j} if isinstance(j, dict) else type(j).__name__
                except ValueError:
                    rec['json'][jf.name] = '不是可读的 JSON（空文件或损坏）'
            for lf in sorted(d.glob('*.log')):
                for line in lf.read_text(errors='replace').splitlines():
                    if re.search(r'INVALID|ROLLBACK|REJECT|REVIEW_REQUIRED|Traceback|Error|conflict', line):
                        rec['log_flags'].append('%s: %s' % (lf.name, line.strip()[:200]))
            rec['log_flags'] = rec['log_flags'][:12]
            arch_out.append(rec)
            arch_md.append('- `%s`：json %s；日志里的失败或待审行 %d 条%s' % (d, rec['json'], len(rec['log_flags']), '：' + ' ｜ '.join(rec['log_flags'][:4]) if rec['log_flags'] else ''))
            bad = [x for x in rec['log_flags'] if 'INVALID' in x or 'ROLLBACK' in x]
            for r in runs:          # 归档目录名与四平面运行目录名相同：把 M5 自报的配对失败挂到对应运行上，不让单趟等级掩盖它
                if bad and r.path.name == d.name and r.head.get('plane') and str(r.head.get('build')) in str(d):
                    r.limits.append('M5 归档 %s 对该批四平面配对自报失败：%s' % (d.parent.name, bad[0][:120]))
                    if r.grade == '诊断取证':
                        r.grade = '诊断取证·M5 配对失败'
    names = ['选臂', '单一库', '跨表序号', '选库规则', '库来源', '库源文', 'M1 静审', '诊断平面', '启动日志', '飞行状态', '结束状态', '文件指纹', '帧文件']
    md = ['# 收件验证 · M1 R10', '', '每格是 已证 / 缺证 / 违例。缺证不是通过。下列字段本工具一律无法证明，对每个运行、每一帧都算缺证：' + '、'.join(OUT_OF_SCOPE) + '。',
          '', '| 运行 | 构建 | 臂 | 平面 | 时段/画质 | ' + ' | '.join(names) + ' | 证据等级 | 证据类别 |', '|---|---|---|---|---|' + '---|' * (len(names) + 2)]
    for r in runs:
        h = r.head
        md.append('| %s | %s | %s | %s | %s/%s | %s | %s |' % (
            '/'.join(r.path.parts[-2:]), h['build'], h['arm'], h['plane'] or '—', h['period'], h['quality'],
            ' | '.join(r.fields.get(n, {'state': '缺证'})['state'] for n in names) + ' | ' + r.grade, evidence_class(r.grade)))
    md += ['', '## 缺证与违例明细', '']
    for r in runs:
        for n in names:
            f = r.fields.get(n)
            if f and f['state'] != '已证':
                md.append('- %s · %s · **%s**：%s' % ('/'.join(r.path.parts[-2:]), n, f['state'], f['text']))
    pair_out = []
    if pairs:
        md += ['', '## M5 配对报告（转述，不是本工具的结论）', '']
    by_id = {r.head['run']: r for r in runs}
    for p, j in pairs:
        notes = []
        for x in j.get('runs', []):
            r = by_id.get(x.get('run'))
            if r is None:
                notes.append('运行 %s 不在本次收件范围' % x.get('run'))
            elif r.head['plane'] != x.get('plane'):
                notes.append('运行 %s 平面 %s，报告写 %s' % (x.get('run'), r.head['plane'], x.get('plane')))
            elif r.grade in ('拒收', '缺证'):
                notes.append('运行 %s 在本工具为 %s' % (x.get('run'), r.grade))
        rec = {'file': str(p), 'self_status': j.get('status'), 'release_approved': j.get('release_approved'), 'review': j.get('review'),
               'reject': j.get('reject'), 'runs': len(j.get('runs', [])), 'frames': len(j.get('frames', {})), 'notes': notes}
        pair_out.append(rec)
        md.append('- `%s`：自报 status=%s，release_approved=%s，review=%s，reject=%s；%d 个运行、%d 帧。本工具核对运行编号与平面：%s' % (
            p, rec['self_status'], rec['release_approved'], rec['review'], rec['reject'], rec['runs'], rec['frames'], notes or '一致'))
    md += arch_md
    md += ['', '## 带限制的运行', ''] + ['- %s：%s' % ('/'.join(r.path.parts[-2:]), '；'.join(sorted(set(r.limits)))) for r in runs if r.limits][:60]
    c = Counter(r.grade for r in runs)
    md += ['', '共 %d 个运行：%s。' % (len(runs), '，'.join('%s %d' % kv for kv in sorted(c.items())))]
    (out / 'intake.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    (out / 'intake.json').write_text(json.dumps({'tool': 'intake R10', 'grade_py': gradelock.FINAL, 'archives': arch_out, 'out_of_scope': OUT_OF_SCOPE, 'rule_checked_builds': ctx['rule_ok'], 'pairs': pair_out,
        'runs': [{'dir': str(r.path), **r.head, 'status': r.status, 'grade': r.grade, 'class': evidence_class(r.grade), 'limits': sorted(set(r.limits)), 'fields': r.fields, 'frames': r.frames} for r in runs]}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(md[-1])
    return 10 if c['拒收'] else 0      # 10 专指“读到矛盾而拒收”。程序自身出错走下面的 2，不与拒收混用


if __name__ == '__main__':
    try:
        code = main(sys.argv)
    except Exception as e:            # 任何未预料的异常都是运行失败，不是拒收
        import traceback
        traceback.print_exc()
        print('intake 运行失败：%s: %s' % (type(e).__name__, e))
        code = 2
    sys.exit(code)
