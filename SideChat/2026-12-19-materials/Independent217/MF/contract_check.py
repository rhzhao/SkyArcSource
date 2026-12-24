"""Independent217 MF · 手写 MSL 槽位静态契约检查（草案）

状态：草案，从未执行。按 BRIEF 本席禁止运行脚本，以下逻辑未经任何输入验证，
      启用前须由主线程指定的人先在冻结五库上做身份自检（report §6 第 0 步）。

用途：比较“原始库目录”与“拼接后库目录”，不导入、不执行候选补丁代码。
      只读两个目录和清单，stdout 输出，不写文件。

  python3 -B contract_check.py fingerprint <库目录> <slots.json>
  python3 -B contract_check.py check <原始库目录> <拼接后库目录> <slots.json> <module.json> [更多 module.json]

退出码：0 全过；2 仅有 REVIEW（须人工单列上报）；1 有 FAIL。
本检查只证明接口与文本约束，不证明数值等价、不证明动态射线数、不证明性能。
"""
import hashlib, json, pathlib, re, sys

LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
OPEN, CLOSE = "([{", ")]}"
CONTROL = re.compile(r"\b(?:if|for|while|switch|return|do)\b|\?")
DERIV = re.compile(r"\b(dfdx|dfdy|fwidth)\s*\(")
IDENT = re.compile(r"[A-Za-z_]\w*")


def mask(t):
    """注释与预处理行替换为空格，保留换行与偏移。#define LOOP_IS_BOUNDED 含花括号，必须先遮掉。"""
    out, i, n, bol = list(t), 0, len(t), True
    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "
    while i < n:
        c = t[i]
        if bol and c == "#":
            j = i
            while j < n and not (t[j] == "\n" and t[j - 1] != "\\"):
                j += 1
            blank(i, j); i = j; continue
        if t.startswith("//", i):
            j = t.find("\n", i); j = n if j < 0 else j
            blank(i, j); i = j; continue
        if t.startswith("/*", i):
            j = t.find("*/", i); j = n if j < 0 else j + 2
            blank(i, j); i = j; continue
        bol = c == "\n" or (bol and c in " \t")
        i += 1
    return "".join(out)


def match(m, i):
    """m[i] 是开括号，返回配对闭括号的下标。三类括号一起计深度。"""
    depth = 0
    for k in range(i, len(m)):
        if m[k] in OPEN:
            depth += 1
        elif m[k] in CLOSE:
            depth -= 1
            if depth == 0:
                return k
    raise ValueError("unbalanced at %d" % i)


def split_top(s):
    """按最外层逗号切分。空串返回 []。修正旧 verify.py 按行数计参的问题（MN §6-2）。"""
    parts, depth, last = [], 0, 0
    for k, ch in enumerate(s):
        if ch in OPEN:
            depth += 1
        elif ch in CLOSE:
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(s[last:k]); last = k + 1
    tail = s[last:]
    if parts or tail.strip():
        parts.append(tail)
    return [p.strip() for p in parts]


def functions(t):
    """按括号配对解析顶层函数与入口。不依赖 ') {\\n' 版式，
    因此能解析六个硬件求交封装（') {    using namespace'）和带 __attribute__ 的 reflectedHit（MN §3.3）。"""
    m, out, i, last, n = mask(t), {}, 0, 0, len(t)
    while i < n:
        c = m[i]
        if c == ";":
            last = i + 1
        elif c == "{":
            i = match(m, i)
        elif c == "(":
            j = match(m, i); k = j + 1
            while k < n and m[k].isspace():
                k += 1
            if k < n and m[k] == "{":
                e = match(m, k)
                header = m[last:i].strip()
                name = IDENT.findall(header)[-1]
                params = []
                for p in split_top(m[i + 1:j]):
                    p = re.sub(r"\[\[.*?\]\]", "", p).strip()
                    if p:
                        pn = IDENT.findall(p)[-1]
                        params.append((p[:p.rfind(pn)].strip(), pn))
                start = last + (len(m[last:i]) - len(m[last:i].lstrip()))
                out[name] = dict(name=name, header=" ".join(header.split()), params=params, body=t[k + 1:e],
                                 mbody=m[k + 1:e], start=start, open=k, end=e,
                                 kind=header.split()[0] if header.split()[0] in ("fragment", "vertex", "kernel") else "fn")
                i = e; last = e + 1
            else:
                i = j
        i += 1
    return out


def strip_suffix(name):
    return re.sub(r"_\d+$", "", name)


def canonical(fn, night_arity=True):
    """形参换成 @去后缀名@，局部量与 _eN 按首次出现重新编号。用于槽位指纹与跨库比较。
    指纹只锁这一个函数，替代整库 SHA 白名单（MN §4-2：整库 SHA 使五份补丁在 217 全部拒收）。"""
    body = "\n".join(line.rstrip() for line in fn["mbody"].split("\n"))
    for _, pn in fn["params"]:
        if re.search(r"_\d+$", pn):
            body = re.sub(r"\b%s\b" % re.escape(pn), "@%s@" % strip_suffix(pn), body)
    seen = {}
    def ren(mo):
        return seen.setdefault(mo[0], "%s#%d" % (strip_suffix(mo[0]) if not mo[0].startswith("_e") else "_e", len(seen)))
    body = re.sub(r"(?<![@\w])(?:_e\d+|[A-Za-z]\w*_\d+)\b", ren, body)
    if night_arity:
        body = re.sub(r"\bat_night\(\s*g?\s*\)", "at_night(*)", body)
    return body.strip()


def fingerprint(fn):
    return hashlib.sha256(canonical(fn, False).encode()).hexdigest()[:16]


def top_statements(mbody):
    """函数体的顶层语句（已遮注释）。'} else' 不断句。
    聚合初始化（Bounce {12600.0, {}, ...};）的右花括号后面跟分号、逗号或右括号，也不断句。"""
    out, depth, last, k, n = [], 0, 0, 0, len(mbody)
    while k < n:
        ch = mbody[k]
        if ch in OPEN:
            depth += 1
        elif ch in CLOSE:
            depth -= 1
            if depth == 0 and ch == "}":
                rest = mbody[k + 1:].lstrip()
                if not rest.startswith("else") and rest[:1] not in (";", ",", ")", "."):
                    out.append(mbody[last:k + 1].strip()); last = k + 1
        elif ch == ";" and depth == 0:
            out.append(mbody[last:k + 1].strip()); last = k + 1
        k += 1
    return [s for s in out if s]


def calls(text, known):
    """返回 [(被调名, [实参...])]，只收 known 中的名字。"""
    out = []
    for mo in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", text):
        if mo[1] in known:
            i = mo.end() - 1
            out.append((mo[1], split_top(text[i + 1:match(text, i)])))
    return out


def count(pat, text):
    return len(re.findall(re.escape(pat), text))


def skeleton(t, fns, blank, drop):
    """把 blank 中函数的函数体挖空、drop 中函数整段删去，其余原样。用于证明模块外零改动。"""
    cuts = sorted([(fns[n]["open"] + 1, fns[n]["end"], "<%s>" % n) for n in blank if n in fns] +
                  [(fns[n]["start"], fns[n]["end"] + 1, "") for n in drop if n in fns])
    out, pos = [], 0
    for a, b, rep in cuts:
        out.append(t[pos:a]); out.append(rep); pos = b
    out.append(t[pos:])
    return re.sub(r"\n\s*\n+", "\n\n", "".join(out))


class Report:
    def __init__(self):
        self.rows = []
    def add(self, level, rule, lib, msg):
        self.rows.append((level, rule, lib, msg))
    def fail(self, *a): self.add("FAIL", *a)
    def review(self, *a): self.add("REVIEW", *a)
    def code(self):
        levels = {r[0] for r in self.rows}
        return 1 if "FAIL" in levels else 2 if "REVIEW" in levels else 0


def check(orig_dir, new_dir, spec, modules):
    R = Report()
    orig = {l: (orig_dir / (l + ".metal")).read_text() for l in LIBS}
    new = {l: (new_dir / (l + ".metal")).read_text() for l in LIBS}
    slots = {s["id"]: s for s in spec["slots"]}
    sealed = set(sum((v for k, v in spec["sealed"].items() if isinstance(v, list)), []))
    wrappers = set(spec["sealed"]["rt_wrappers"])
    slot_fns = {slots[m["slot"]]["fn"]: m for m in modules}
    helpers = {h: m for m in modules for h in m.get("helpers", [])}
    fold = spec["fold_fields"]

    # C14 光栅库与后处理库不得变化（RT 关闭回退路径保持原样）
    for name in ("apple.metal", "post.metal"):
        if (orig_dir / name).read_bytes() != (new_dir / name).read_bytes():
            R.fail("C14", name, "non-RT library changed")

    parsed = {}
    for l in LIBS:
        fo, fn = functions(orig[l]), functions(new[l]); parsed[l] = (fo, fn)
        added, removed = set(fn) - set(fo), set(fo) - set(fn)
        # C01 函数集：不得删除；新增只能是已声明且带域前缀的辅助函数
        if removed:
            R.fail("C01", l, "removed %s" % sorted(removed))
        for h in sorted(added):
            m = helpers.get(h)
            if not m:
                R.fail("C01", l, "undeclared new function %s" % h); continue
            prefix = spec["helper_prefix"][slots[m["slot"]]["domain"]]
            if not h.startswith(prefix):
                R.fail("C01", l, "%s lacks prefix %s" % (h, prefix))
            if fn[h]["kind"] != "fn":
                R.fail("C01", l, "%s is an entry point" % h)
        for h in helpers:
            if h in fo:
                R.fail("C20", l, "helper %s already present: second application or name clash" % h)
            elif h not in fn:
                R.fail("C01", l, "declared helper %s missing" % h)
        # C02 既有函数签名、入口、属性不变
        for k in fo:
            if k in fn and (fo[k]["header"], fo[k]["params"]) != (fn[k]["header"], fn[k]["params"]):
                R.fail("C02", l, "signature of %s changed" % k)
        # C03 只允许改槽位函数体；密封函数与宿主逐字不变
        changed = {k for k in fo if k in fn and fo[k]["body"] != fn[k]["body"]}
        for k in sorted(changed - set(slot_fns)):
            R.fail("C03", l, "%s edited outside declared slots%s" % (k, " (sealed)" if k in sealed else ""))
        for k in sorted(set(slot_fns) - changed):
            R.review("C03", l, "slot %s unchanged in this library" % k)
        # C04 函数体之外零改动（结构体、绑定、宏、入口顺序、include）
        if skeleton(orig[l], fo, slot_fns, ()) != skeleton(new[l], fn, slot_fns, added):
            R.fail("C04", l, "text outside slot bodies and declared helpers changed")
        # 辅助函数闭包：只能被所属槽位函数或同模块辅助函数调用
        for k, f in fn.items():
            for callee, _ in calls(f["mbody"], helpers):
                owner = helpers[callee]
                if k != slots[owner["slot"]]["fn"] and helpers.get(k) is not owner:
                    R.fail("C01", l, "%s called from %s outside its module" % (callee, k))
        # C07 库级硬件求交不变量（pipeline.rs:278-299）
        inv = spec["rt_library_invariants"]
        for tok, want in inv.items():
            if isinstance(want, int) and count(tok, new[l]) != want:
                R.fail("C07", l, "%s = %d, want %d" % (tok, count(tok, new[l]), want))
        for tok in inv["must_contain"]:
            if tok not in new[l]:
                R.fail("C07", l, "missing " + tok)
        for tok in inv["must_not_contain"]:
            if tok in new[l]:
                R.fail("C07", l, "forbidden " + tok)
        if "__attribute__((noinline)) metal::float2 reflectedHit(" not in new[l]:
            R.fail("C07", l, "reflectedHit lost noinline")

        for name, m in slot_fns.items():
            s = slots[m["slot"]]
            if name not in fo or name not in fn:
                R.fail("C01", l, "slot function %s missing" % name); continue
            base = "night" if l == "night" else "hardware"
            want = m.get("base_fingerprint", {}).get(base, "TBD")
            got = fingerprint(fo[name])
            # C05 槽位指纹：只锁被替换的这一个原函数
            if want == "TBD":
                R.review("C05", l, "%s fingerprint not pinned, observed %s" % (name, got))
            elif l in ("hardware", "night") and want != got:
                R.fail("C05", l, "%s fingerprint %s, module proven against %s" % (name, got, want))
            mine = [fn[name]["mbody"]] + [fn[h]["mbody"] for h in m.get("helpers", []) if h in fn]
            text = "\n".join(mine)
            # C06 模块内禁用记号（自建射线、精度与编译指示、丢弃、直接索引命中表）
            for tok in spec["module_forbidden_tokens"]:
                pat = r"\b%s\b" % re.escape(tok) if tok.isalpha() else re.escape(tok)
                if tok == "half":
                    pat = r"\bhalf\d?\b"
                if re.search(pat, text):
                    R.fail("C06", l, "%s contains %r" % (name, tok))
            if m.get("inline_policy", "default") == "default" and "__attribute__" in text:
                R.fail("C06", l, "%s adds an attribute without declaring inline_policy" % name)
            # C08 射线台账：封装、加速结构、偏置三元组必须在原函数可达集合内，源码点数不超过声明
            allowed = {(r["wrapper"], r["as"], r.get("bias")) for r in s.get("rays", []) + s.get("reachable_rays", [])}
            declared = [(r["wrapper"], r["as"], r.get("bias")) for r in m.get("ray_sites", [])]
            seen = []
            for callee, args in calls(text, wrappers):
                if len(args) != 5:
                    R.fail("C08", l, "%s call with %d args" % (callee, len(args))); continue
                key = (callee, args[4], args[3])
                seen.append(key)
                if key not in allowed and (callee, args[4], None) not in allowed:
                    R.fail("C08", l, "%s traces %s outside the slot ledger" % (name, key))
            if sorted(seen) != sorted(declared):
                R.fail("C08", l, "%s ray sites %s differ from declared %s" % (name, sorted(seen), sorted(declared)))
            # C09 折叠字段
            for field in fold:
                vec, comp = field.rsplit(".", 1)
                alt = {"x": "xr", "y": "yg", "z": "zb", "w": "wa"}[comp]
                idx = "xyzw".index(comp)
                # F2 经向量临时量或换序分量读取，会绕开 clear_dusk 的文本折叠
                for local in re.findall(r"\b(\w+)\s*=\s*%s\s*;" % re.escape(vec), text):
                    if re.search(r"\b%s\s*(?:\.\s*[xyzwrgba]*[%s][xyzwrgba]*\b|\[\s*%d\s*\])" % (re.escape(local), alt, idx), text):
                        R.fail("C09", l, "%s reads %s through local %s" % (name, field, local))
                if re.search(r"%s\s*(?:\.\s*(?!%s\b)[xyzwrgba]*[%s][xyzwrgba]*\b|\[\s*%d\s*\])" % (re.escape(vec), comp, alt, idx), text):
                    R.fail("C09", l, "%s reads %s by swizzle or index" % (name, field))
            # F3 把折叠值写成字面量：非晴朗黄昏画面错误，且计数下降
            if re.search(r"\b0\.24f?\b", text) and not re.search(r"\b0\.24f?\b", fo[name]["mbody"]) and l != "clear_dusk":
                R.fail("C09", l, "%s introduces literal 0.24" % name)
            # C10 时段谓词只可调用，不可内联展开（daylight/nocturnal 靠改写谓词函数体特化）
            if re.search(r"g\.sun\.w\s*(?:<=|==)\s*0", text) or re.search(r"g\.canopy_origin\.w\s*[<>=!]", text):
                R.fail("C10", l, "%s inlines a period predicate" % name)
            # C11 导数：模块内零导数，除非槽位登记了固定导数
            pins = s.get("deriv_pins", [])
            got_d = DERIV.findall(text)
            if len(got_d) != len(pins):
                R.fail("C11", l, "%s has %d derivative calls, slot owns %d" % (name, len(got_d), len(pins)))
            for pin in pins:
                operand = pin["operand"]
                for _, pn in fn[name]["params"]:
                    operand = operand.replace("@%s@" % strip_suffix(pn), pn)
                mo = re.search(r"\b%s\s*\(\s*%s\s*\)" % (pin["op"], re.escape(operand)), fn[name]["mbody"])
                if not mo:
                    R.fail("C11", l, "%s lost pinned %s(%s)" % (name, pin["op"], pin["operand"]))
                elif pin.get("must_precede_control_flow") and CONTROL.search(fn[name]["mbody"][:mo.start()]):
                    R.fail("C11", l, "%s derivative no longer precedes control flow" % name)
            # C12 采样：必须显式 LOD；源码读取点数变化单列（不等于动态读取数）
            for mo in re.finditer(r"\.sample\s*\(", text):
                i = mo.end() - 1
                if "metal::level(" not in text[i:match(text, i)]:
                    R.fail("C12", l, "%s samples with implicit LOD" % name)
            for tok in (".sample(", ".read("):
                a = count(tok, fo[name]["mbody"]); b = count(tok, text)
                if a != b:
                    R.review("C12", l, "%s %s source sites %d -> %d" % (name, tok, a, b))
            # C15 字面量台账：距离门、淡出区间、偏置等登记常数须仍在
            for lit in s.get("literals", []):
                if not re.search(r"(?<![\w.])%s(?![\w.])" % re.escape(lit), text):
                    R.review("C15", l, "%s no longer contains pinned literal %s" % (name, lit))
            # C16 调用实参数与该库声明一致（night 库 at_night 为零参）
            for callee, args in calls(text, fn):
                if len(args) != len(fn[callee]["params"]):
                    R.fail("C16", l, "%s calls %s with %d args, declared %d" % (name, callee, len(args), len(fn[callee]["params"])))
            # C17 循环：保留有界宏计数，新循环单列
            a = count("LOOP_IS_BOUNDED", fo[name]["mbody"]); b = count("LOOP_IS_BOUNDED", text)
            if a != b and m.get("loop_delta") != b - a:
                R.fail("C17", l, "%s LOOP_IS_BOUNDED %d -> %d undeclared" % (name, a, b))
            if re.search(r"\b(?:for|while|do)\b", text) and not re.search(r"\b(?:for|while|do)\b", fo[name]["mbody"]):
                R.review("C17", l, "%s introduces a loop" % name)
            # C19 分段保留分派：前后缀语句逐字保留，未动上下文是原文
            if m.get("form") == "segment_dispatch":
                so, sn = top_statements(fo[name]["mbody"]), top_statements(fn[name]["mbody"])
                p, q = m["keep_prefix_statements"], m["keep_suffix_statements"]
                squash = lambda x: " ".join(x.split())
                if [squash(x) for x in so[:p]] != [squash(x) for x in sn[:p]] or [squash(x) for x in so[-q:]] != [squash(x) for x in sn[-q:]]:
                    R.fail("C19", l, "%s kept prefix/suffix differs from original" % name)
                elif len(sn) != p + q + 1:
                    R.fail("C19", l, "%s middle is not a single dispatch statement" % name)
                else:
                    mid, old = squash(sn[p]), squash(" ".join(so[p:len(so) - q]))
                    guard = m["guard"]
                    for _, pn in fn[name]["params"]:
                        guard = guard.replace("@%s@" % strip_suffix(pn), pn)
                    head = "if (%s) {" % squash(guard)
                    if not mid.startswith(head) or not mid.endswith("} else { %s }" % old):
                        R.fail("C19", l, "%s untouched context is not the verbatim original" % name)

        # C09 库级折叠字段总数 = 参照总数 + 声明增量
        for i, field in enumerate(fold):
            delta = sum(m.get("fold_delta", {}).get(field, 0) for m in modules)
            want = 0 if l == "clear_dusk" else spec["fold_totals"][l][i] + delta
            if count(field, new[l]) != want:
                R.fail("C09", l, "%s count %d, want %d" % (field, count(field, new[l]), want))
            if delta:
                R.review("C09", l, "%s delta %+d needs native_shaders.rs:403-405 constants reviewed" % (field, delta))
        # C11 全库逐函数导数计数不变（宿主与入口也在内）
        for k in fo:
            if k in fn and k not in slot_fns and len(DERIV.findall(fo[k]["mbody"])) != len(DERIV.findall(fn[k]["mbody"])):
                R.fail("C11", l, "derivative count changed in %s" % k)

    # C13 变体派生关系
    folded = new["daylight"]
    for field, value in fold.items():
        folded = folded.replace(field, value)
    if new["clear_dusk"] != folded:
        R.fail("C13", "clear_dusk", "not equal to folded daylight (pipeline.rs:267)")
    fh = parsed["hardware"][1]
    for other, skip in (("daylight", {"no_direct_sun", "at_night", "period_has"}), ("nocturnal", {"at_night", "period_has"})):
        fx = parsed[other][1]
        diff = sorted(k for k in fh if k not in skip and fh[k]["body"] != fx.get(k, {}).get("body"))
        if diff:
            R.fail("C13", other, "differs from hardware beyond period predicates: %s" % diff[:8])
    fo_h, fo_n, fn_n = parsed["hardware"][0], parsed["night"][0], parsed["night"][1]
    for name in slot_fns:
        if name in fh and name in fn_n and name in fo_h and name in fo_n:
            same_before = canonical(fo_h[name]) == canonical(fo_n[name])
            if same_before and canonical(fh[name]) != canonical(fn_n[name]):
                R.fail("C13", "night", "%s diverged from hardware although the originals matched" % name)
            if not same_before:
                R.review("C13", "night", "%s original differs from hardware: needs a base-specific body" % name)
    return R


def main(argv):
    if len(argv) >= 4 and argv[1] == "fingerprint":
        d, spec = pathlib.Path(argv[2]), json.loads(pathlib.Path(argv[3]).read_text())
        for base in ("hardware", "night"):
            fns = functions((d / (base + ".metal")).read_text())
            for s in spec["slots"]:
                f = fns.get(s["fn"])
                print(base, s["id"], s["fn"], fingerprint(f) if f else "MISSING", len(f["params"]) if f else "-")
        return 0
    if len(argv) >= 6 and argv[1] == "check":
        spec = json.loads(pathlib.Path(argv[4]).read_text())
        modules = [json.loads(pathlib.Path(p).read_text()) for p in argv[5:]]
        R = check(pathlib.Path(argv[2]), pathlib.Path(argv[3]), spec, modules)
        for row in R.rows:
            print(*row)
        print({0: "PASS", 1: "FAILED", 2: "REVIEW"}[R.code()], len(R.rows))
        return R.code()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
