#!/usr/bin/env python3
"""MF · render025 · P/Q 调用点、求交与时段折叠的离线静态证明。

只读 D/baseline/*.metal 与 D/frozen 源码，纯 CPU 文本分析，不编译、不触 GPU。
用法:
    python3 -B callmap.py [--base D/baseline] [--frozen D/frozen] [--out DIR] [--check]
--check 时任何一条预期不成立即非零退出（供主线程复跑）。
"""
import argparse, hashlib, json, pathlib, re, sys

D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Materials211")
RT_LIBS = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]
ALL_LIBS = RT_LIBS + ["apple"]
P = ["kovik_pane", "kovik_rooms"]
Q = ["packet", "swell"]
TARGETS = P + Q
PERIODS = ["Day", "Dusk", "Sunset", "Night"]          # 图号 = period*14 + leg + 1
PERIOD_CN = {"Day": "白天", "Dusk": "黄昏", "Sunset": "暮光", "Night": "夜间"}

HEAD = re.compile(r"^(?!struct\b|constant\b|using\b|typedef\b|#|//|\}|\s)(?:__attribute__\(\(\w+\)\)\s+)?([\w:<>,\s\*&]+?)\s+(\w+)\($")
IDENT = r"[A-Za-z_]\w*"


# ---------------------------------------------------------------- 解析
class Fn:
    def __init__(self, name, start, lines):
        self.name, self.start, self.lines = name, start, lines   # start: 1-based 行号
        self.text = "\n".join(lines)
        i = next(k for k, l in enumerate(lines) if l.startswith(") {"))
        self.body_at = i + 1
        self.sig = "\n".join(lines[: i + 1])

    @property
    def sha(self):
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]


def parse(src):
    fns, lines, i = {}, src.split("\n"), 0
    while i < len(lines):
        m = HEAD.match(lines[i])
        if m and not lines[i].rstrip().endswith(";"):
            j = i
            while lines[j] != "}":
                j += 1
            name = m.group(2)
            assert name not in fns, f"重复定义 {name}"
            fns[name] = Fn(name, i + 1, lines[i : j + 1])
            i = j
        i += 1
    return fns


def calls(fn, names):
    """[(callee, 绝对行号, 函数内行下标)]，跳过签名。"""
    out = []
    for k, l in enumerate(fn.lines[fn.body_at :], fn.body_at):
        for m in re.finditer(r"(?<![\w.:])(" + IDENT + r")\(", l.split("//")[0]):
            if m.group(1) in names and m.group(1) != fn.name:
                out.append((m.group(1), fn.start + k, k))
    return out


# ---------------------------------------------------------------- 条件栈
def frames(fn):
    """逐行的外层块栈 [(kind, cond, 开块行下标)]，最外层在前。else 记为取反。"""
    if hasattr(fn, "_frames"):
        return fn._frames
    out, stack = [()] * len(fn.lines), []
    for k in range(fn.body_at, len(fn.lines) - 1):
        l = fn.lines[k].split("//")[0].strip()
        if l.startswith("}"):
            top = stack.pop()
            m = re.match(r"\}\s*else\s*(if\s*\((.*)\)\s*)?\{$", l)
            if m:
                neg = f"!({top[1]})" if top[0] in ("if", "elif") else "?"
                stack.append(("elif", f"({neg}) && ({m.group(2)})", k) if m.group(2) else ("else", neg, k))
            out[k] = tuple(stack)
            continue
        out[k] = tuple(stack)
        if l.endswith("{"):
            m = re.match(r"if\s*\((.*)\)\s*\{$", l)
            stack.append(("if", m.group(1), k) if m else ("blk", l[:-1].strip() or "{", k))
    assert not stack, (fn.name, stack)
    fn._frames = out
    return out


def defs(fn):
    """单次定义的局部量 -> 右值。被再次赋值的名字不展开。"""
    d, multi = {}, set()
    for l in fn.lines[fn.body_at :]:
        s = l.strip()
        m = re.match(r"(?:[\w:<>]+(?:\s*<[^=]*>)?)\s+(" + IDENT + r")\s*=\s*(.*);$", s)
        if m and not s.startswith("return"):
            if m.group(1) in d:
                multi.add(m.group(1))
            d[m.group(1)] = m.group(2)
            continue
        m = re.match(r"(" + IDENT + r")(?:\.\w+)?\s*[-+*/]?=\s*", s)
        if m:
            multi.add(m.group(1))
    for n in multi:
        d.pop(n, None)
    return d


def expand(expr, d, depth=6):
    for _ in range(depth):
        new = re.sub(r"(?<![\w.:])(" + IDENT + r")(?![\w(])",
                     lambda m: f"({d[m.group(1)]})" if m.group(1) in d and re.fullmatch(r"_e\d+|[a-z]\w*", m.group(1)) and is_bool_like(d[m.group(1)]) else m.group(1), expr)
        if new == expr:
            break
        expr = new
    return expr


def is_bool_like(rhs):
    return bool(re.search(r"at_night\(|period_has\(|no_direct_sun\(|sunset\(|g\.sun\.w|g\.canopy_origin\.w|==|!=|<=|>=|<|>|&&|\|\||^!|^true$|^false$|^_e\d+$|^[\d.]+f?$", rhs))


# ---------------------------------------------------------------- 三态求值
class Tok:
    def __init__(self, s):
        self.t = re.findall(r"&&|\|\||==|!=|<=|>=|[()!<>]|[^\s()!<>=&|]+(?:\([^()]*\))?", s)
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self):
        self.i += 1
        return self.t[self.i - 1]


def num(x):
    try:
        return float(x.rstrip("fu"))
    except (ValueError, AttributeError):
        return None


def tri(expr, env):
    """返回 True / False / None(未知)。env: 文本 -> 文本 的折叠表。"""
    for k, v in env.items():
        expr = re.sub(k, v, expr)
    tk = Tok(expr)

    def skip():
        depth = 0
        while tk.peek() is not None:
            t = tk.take()
            depth += t == "("
            depth -= t == ")"
            if depth == 0:
                return

    def atom():
        t = tk.take()
        if t == "!":
            v = atom()
            return (not v) if isinstance(v, bool) else ("?", "!")
        if t == "(":
            v = orx()
            if tk.peek() == ")":
                tk.take()
                return v
            tk.i -= 0
            depth = 1
            while tk.peek() is not None and depth:
                x = tk.take()
                depth += x == "("
                depth -= x == ")"
            return ("?", "(")
        if t == "true":
            return True
        if t == "false":
            return False
        n = num(t)
        if n is not None:
            return n
        if tk.peek() == "(":
            skip()
        return ("?", t)

    def cmp():
        a = atom()
        while tk.peek() in ("==", "!=", "<=", ">=", "<", ">"):
            op, b = tk.take(), atom()
            if isinstance(a, float) and isinstance(b, float):
                a = {"==": a == b, "!=": a != b, "<=": a <= b, ">=": a >= b, "<": a < b, ">": a > b}[op]
            else:
                a = ("?", op)
        return a

    def b(v):
        return v if isinstance(v, bool) else None

    def andx():
        v = b(cmp())
        while tk.peek() == "&&":
            tk.take()
            w = b(cmp())
            v = False if (v is False or w is False) else (True if (v and w) else None)
        return v

    def orx():
        v = andx()
        while tk.peek() == "||":
            tk.take()
            w = andx()
            v = True if (v is True or w is True) else (False if (v is False and w is False) else None)
        return v

    try:
        v = b(orx())
        return v if tk.peek() is None else None
    except Exception:
        return None


def fold_env(fns):
    """从库文本本身读出谓词是否已被折叠成常量。"""
    env, note = {}, {}
    for name in ("at_night", "period_has", "no_direct_sun"):
        body = [l.strip() for l in fns[name].lines[fns[name].body_at : -1]]
        if body in (["return true;"], ["return false;"]):
            val = body[0][7:-1]
            env[r"(?<![\w.])" + name + r"\([^()]*\)"] = val
            note[name] = val
        else:
            note[name] = "runtime"
    if note["period_has"] != "runtime":
        env[r"(?<![\w.])sunset\([^()]*\)"] = note["period_has"]
    return env, note


def runtime_env(period, look):
    """通用库(hardware/night)在指定时段的运行期取值，来自 frozen period.rs。"""
    gain, bits = look[period]
    night = gain == 0.0 and not (bits & 1)
    env = {
        r"(?<![\w.])at_night\([^()]*\)": "true" if night else "false",
        r"(?<![\w.])no_direct_sun\([^()]*\)": "true" if gain <= 0 else "false",
        r"(?<![\w.])sunset\([^()]*\)": "true" if bits & 1 else "false",
    }
    for bit, nm in ((1, "PURPLE_SKY"), (2, "LIT_WATER"), (4, "COAST_SPRAY"), (8, "SUNSET_RIDGES"), (16, "STRONG_WAVES")):
        env[r"(?<![\w.])period_has\(PERIOD_" + nm + r"[^()]*\)"] = "true" if bits & bit else "false"
    return env


# ---------------------------------------------------------------- 调用图
class Lib:
    def __init__(self, name, src):
        self.name, self.src = name, src
        self.fns = parse(src)
        names = set(self.fns)
        self.calls = {f: calls(fn, names) for f, fn in self.fns.items()}
        self.callers = {}
        for f, cs in self.calls.items():
            for c, ln, k in cs:
                self.callers.setdefault(c, []).append((f, ln, k))
        self.isect = {}                                    # fn -> [(行, 对象, 结构)]
        for f, fn in self.fns.items():
            for k, l in enumerate(fn.lines):
                m = re.search(r"(\w+)\.intersect\(\s*\w+\s*,\s*(\w+)", l)
                if m:
                    self.isect.setdefault(f, []).append((fn.start + k, m.group(1), m.group(2)))
        self.env, self.folds = fold_env(self.fns)
        self._reach, self._live = {}, {}

    def reach(self, f):
        if f not in self._reach:
            seen, todo = set(), [f]
            while todo:
                x = todo.pop()
                for c, _, _ in self.calls.get(x, []):
                    if c not in seen:
                        seen.add(c)
                        todo.append(c)
            self._reach[f] = seen
        return self._reach[f]

    def cond(self, fn, text, env):
        if not hasattr(fn, "_defs"):
            fn._defs = defs(fn)
        full = expand(text, fn._defs)
        return full, tri(full, env)

    def live_edge(self, caller, k, env):
        """调用点(函数内行下标 k)在 env 下: False=静态不可达; 否则 True(无条件)或 None(运行期)。
        返回 (结论, [(条件, 展开, 值)], 支配它的 return 行号或 None)。"""
        fn = self.fns[caller]
        fr = frames(fn)
        res, shown = True, []
        for kind, cond, _ in fr[k]:
            if kind == "blk":
                res = None if res else res
                continue
            full, v = self.cond(fn, cond, env)
            shown.append((cond, full if full != cond else None, v))
            res = False if (v is False or res is False) else (res if v is True else None)
        dom = None
        for r in range(fn.body_at, k):
            if not fn.lines[r].strip().startswith("return"):
                continue
            sr, c = fr[r], 0
            while c < min(len(sr), len(fr[k])) and sr[c][2] == fr[k][c][2]:
                c += 1
            if all(kind != "blk" and self.cond(fn, cnd, env)[1] is True for kind, cnd, _ in sr[c:]):
                dom, res = fn.start + r, False
                break
        return res, shown, dom

    def live_reach(self, f, env):
        """从 f 出发、剔除静态死调用点后的可达集合。"""
        seen, todo = set(), [f]
        while todo:
            x = todo.pop()
            for c, _, k in self.calls.get(x, []):
                if c in seen or self.live(x, k, env) is False:
                    continue
                seen.add(c)
                todo.append(c)
        return seen

    def live(self, caller, k, env):
        key = (caller, k, id(env))
        if key not in self._live:
            self._live[key] = self.live_edge(caller, k, env)[0]
        return self._live[key]

    def sites(self, src, dst, env):
        """src 到 dst 的活调用路径条数(按调用点计, 不计循环次数)。"""
        memo = {}

        def go(x, depth=0):
            if x == dst:
                return 1
            if x not in memo:
                memo[x] = 0
                memo[x] = sum(go(c, depth + 1) for c, _, k in self.calls.get(x, []) if self.live(x, k, env) is not False)
            return memo[x]

        return go(src)

    def path(self, src, dst, env=None):
        prev, todo = {src: None}, [src]
        while todo:
            x = todo.pop(0)
            if x == dst:
                out = []
                while x:
                    out.append(x)
                    x = prev[x]
                return out[::-1]
            for c, _, k in self.calls.get(x, []):
                if c not in prev and not (env is not None and self.live(x, k, env) is False):
                    prev[c] = x
                    todo.append(c)
        return None


# ---------------------------------------------------------------- 冻结源码侧事实
def pipelines(frozen):
    src = (frozen / "graphics/src/apple/pipeline.rs").read_text()
    body = src[src.index("fn compile(d: &DeviceRef, rt: bool") :]
    body = body[: body.index("\n    }\n}")]
    out = {}
    for field, kind, vs, fs in re.findall(r"(\w+):\s*(?:rt\.then\(\|\|\s*)?(pipe|alpha)\(\"(\w+)\",\s*\"(\w*)\"\)", body):
        out[field] = (vs, fs)
    assert len(out) >= 30, len(out)
    return out


def period_look(frozen):
    """TimeOfDay -> (sun gain, period bits)。解析失败则抛错，不猜。"""
    src = (frozen / "graphics/src/period.rs").read_text()
    return src


def sha_ok(base):
    want = {}
    for l in (base.parent / "A1.sha256").read_text().splitlines():
        h, n = l.split()
        want[pathlib.Path(n).name] = h
    return {n: hashlib.sha256((base / n).read_bytes()).hexdigest() == h for n, h in want.items()}


def strip_ws(s):
    return re.sub(r"\s+", " ", s)


# ---------------------------------------------------------------- 报告
# (标签, 时段, 实际库, 选择依据)。依据见 frozen/graphics/src/apple/scene.rs use_daylight /
# use_clear_dusk / use_night_town 与 pipeline.rs Programs::*。
CONTEXTS = [
    ("白天", "Day", "daylight", "use_daylight: Day, 飞行, RT, quality=1"),
    ("黄昏·晴", "Dusk", "clear_dusk", "use_clear_dusk: climate.x=0 且 atmosphere.x=0"),
    ("黄昏·非晴", "Dusk", "daylight", "天气或能见度非默认时留在 daylight"),
    ("暮光", "Sunset", "hardware", "use_daylight 对 Sunset 返回 false, 走通用库"),
    ("夜间·移动档", "Night", "nocturnal", "use_night_town 且 mobile_profile (iOS 或 SKYARC_MOBILE_BUDGET)"),
    ("夜间·Mac默认", "Night", "hardware", "非 mobile_profile 时 nocturnal 未建, 走通用库"),
    ("白天·回退", "Day", "hardware", "专用库编译失败/地图/预览/quality≠1 时的通用库"),
    ("黄昏·回退", "Dusk", "hardware", "同上"),
]
OPS = ["sin", "cos", "sqrt", "smoothstep", "mix", "normalize", "fract", "floor", "dot", "clamp", "noise", "abs"]


def look_table(frozen):
    src = (frozen / "graphics/src/world/lighting/period.rs").read_text()
    rows = re.findall(r"\(TimeOfDay::(\w+), \w+, ([\d.]+), Bake::[\w()]+, [\d.]+, \[[^\]]*\], \([^)]*\), \([^)]*\), (\d+)\)", src)
    look = {n: (float(g), int(b)) for n, g, b in rows}
    assert list(look) == PERIODS, look
    return look


def ctx_env(lib, period, look):
    env = dict(lib.env)
    for k, v in runtime_env(period, look).items():
        env.setdefault(k, v)
    env[r"(?<![\w.])g\.sun\.w(?!\w)"] = repr(look[period][0])
    return env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=pathlib.Path, default=D / "baseline")
    ap.add_argument("--frozen", type=pathlib.Path, default=D / "frozen")
    ap.add_argument("--out", type=pathlib.Path, default=D / "jobs/MF/out")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    libs = {n: Lib(n, (a.base / f"{n}.metal").read_text()) for n in ALL_LIBS}
    look, pipes = look_table(a.frozen), pipelines(a.frozen)
    scene_rs = (a.frozen / "graphics/src/apple/scene.rs").read_text()
    checks, md, J = [], [], {}

    def ck(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    def table(head, rows):
        md.append("| " + " | ".join(head) + " |")
        md.append("|" + "---|" * len(head))
        md.extend("| " + " | ".join(str(c) for c in r) + " |" for r in rows)
        md.append("")

    # 1 输入完整性
    sha = sha_ok(a.base)
    ck("A1.sha256 与 baseline 六库一致", all(sha.get(f"{n}.metal") for n in ALL_LIBS), str(sha))
    md.append("# MF · P/Q 调用点、求交与时段折叠静态证明\n")
    md.append(f"输入 `{a.base}`，由 `callmap.py` 生成。纯文本分析，未编译、未出图。\n")
    md.append("## 1 库与谓词折叠\n")
    rows = []
    for n, L in libs.items():
        t, o = L.src.count("tracer.intersect("), L.src.count("opaque.intersect(")
        want = (5, 1) if n != "apple" else (0, 0)
        ck(f"{n}: tracer.intersect×{want[0]} opaque.intersect×{want[1]}", (t, o) == want, f"{t},{o}")
        rows.append([n, len(L.fns), t, o, L.folds["at_night"], L.folds["period_has"], L.folds["no_direct_sun"],
                     L.src.count("g.sun.w"), "✓" if sha.get(f"{n}.metal") else "✗"])
    table(["库", "函数数", "tracer.intersect", "opaque.intersect", "at_night", "period_has", "no_direct_sun", "g.sun.w 次数", "SHA"], rows)

    # 2 目标函数文本
    md.append("## 2 目标函数文本（一份补丁能否通用）\n")
    rows = []
    for t in TARGETS + ["surface_swell", "kovik_surface", "night_scene"]:
        hs = {n: L.fns[t].sha for n, L in libs.items()}
        norm = {n: hashlib.sha256(strip_ws(L.fns[t].text).encode()).hexdigest()[:16] for n, L in libs.items()}
        same = len({hs[n] for n in RT_LIBS}) == 1
        if t in TARGETS:
            ck(f"{t}: 五份 RT 库函数文本逐字节相同", same, str(hs))
            # apple(无 RT) 不在四库范围；naga 局部名后缀不同，只验证去后缀后同构。
            unsuf = lambda x: re.sub(r"\b([A-Za-z]\w*?)_\d+\b", r"\1", x)
            ck(f"{t}: apple 光栅库去局部名后缀后同文（精确文本锚不通用）",
               unsuf(libs["apple"].fns[t].text) == unsuf(libs["hardware"].fns[t].text), "")
        rows.append([t, libs["hardware"].fns[t].start, len(libs["hardware"].fns[t].lines),
                     "相同" if same else "不同", "相同" if hs["apple"] == hs["hardware"] else "不同", hs["hardware"],
                     " ".join(str(libs[n].fns[t].start) for n in RT_LIBS)])
        J.setdefault("functions", {})[t] = {"sha16": hs, "norm16": norm}
    table(["函数", "hardware 起始行", "行数", "RT 五库", "对 apple", "sha256[:16]", "各 RT 库起始行 " + "/".join(RT_LIBS)], rows)

    # 3 调用点与条件
    md.append("## 3 直接调用点与外层条件（hardware.metal 行号）\n")
    H = libs["hardware"]
    want = {"kovik_pane": ["kovik_rooms", "kovik_surface"], "kovik_rooms": ["night_scene"],
            "packet": ["landscape", "swell", "swell"], "swell": ["surface_swell"]}
    for t in TARGETS:
        for n, L in libs.items():
            got = sorted(c for c, _, _ in L.callers.get(t, []))
            ck(f"{n}: {t} 调用方 = {want[t]}", got == want[t], str(got))
    rows = []
    for t in TARGETS + ["surface_swell", "kovik_surface", "night_scene", "swell_depth", "ocean"]:
        for f, ln, k in H.callers.get(t, []):
            g = [c for kind, c, _ in frames(H.fns[f])[k] if kind != "blk"]
            loop = [c for kind, c, _ in frames(H.fns[f])[k] if kind == "blk"]
            rows.append([t, f, ln, "<br>".join(f"`{x[:110]}`" for x in g) or "无条件", "是" if loop else "否"])
    table(["被调", "调用方", "行", "外层 if 链（else 记为取反）", "在循环/块内"], rows)

    # 4 目标函数自身性质
    md.append("## 4 P/Q 函数自身：不含求交、导数；采样仅 kovik_rooms 的两次 noise\n")
    rows = []
    for t in TARGETS:
        fn = H.fns[t]
        body = "\n".join(fn.lines[fn.body_at:])
        r = H.reach(t)
        ops = {o: len(re.findall(r"(?<![\w])(?:metal::)?" + o + r"\(", body)) for o in OPS}
        deriv = len(re.findall(r"dfdx|dfdy|fwidth", body))
        samp = len(re.findall(r"\.sample\(|\.read\(|\.gather\(", body))
        ck(f"{t}: 不可达任何求交函数", not (r & set(H.isect)), str(r & set(H.isect)))
        ck(f"{t}: 无导数/直接采样", deriv == 0 and samp == 0, f"{deriv},{samp}")
        ck(f"{t}: noise 调用数", ops["noise"] == (2 if t == "kovik_rooms" else 0), str(ops["noise"]))
        rows.append([t, ", ".join(sorted(r)) or "叶子", len(re.findall(r"\bif \(", body)), body.count("?"),
                     " ".join(f"{o}×{c}" for o, c in ops.items() if c)])
        J["functions"][t]["ops"] = ops
    table(["函数", "下游调用", "if", "三目", "内建/调用计数（向量调用按一次计，仅排期线索）"], rows)

    # 5 折叠有效性 + 时段×库 可达矩阵
    md.append("## 5 时段 × 实际库：入口到 P/Q 与求交的活路径\n")
    md.append("活路径 = 剔除在该库该时段下条件恒假、或被恒真提前 return 支配的调用点之后仍可达。"
              "数字为活调用路径条数（按调用点计，不含循环次数与像素覆盖）。\n")
    eps = sorted({e for v in pipes.values() for e in v if e})
    J["contexts"] = {}
    dead_log = []
    for label, period, lib, why in CONTEXTS:
        L, (gain, bits) = libs[lib], look[period]
        rt = runtime_env(period, look)
        bad = [k for k, v in L.env.items() if rt.get(k) != v and not ("period_has" in k and bits == 0 and v == "false")]
        ck(f"{label}: {lib} 的折叠值与 {period} 运行期一致", not bad, str(bad))
        env = ctx_env(L, period, look)
        md.append(f"### {label} → `{lib}.metal`（{why}；g.sun.w={gain}，period 位={bits}）\n")
        rows, C = [], {}
        for field, (vs, fs) in pipes.items():
            for e in (vs, fs):
                if not e or e not in L.fns or e in C:
                    continue
                r = L.live_reach(e, env)
                C[e] = {"targets": {t: L.sites(e, t, env) for t in TARGETS}, "isect": sorted(i for i in L.isect if i in r)}
        for field, (vs, fs) in pipes.items():
            cells = []
            for e in (vs, fs):
                c = C.get(e)
                cells.append("—" if not c else " ".join(f"{t}×{n}" for t, n in c["targets"].items() if n) or "无")
            isect = ", ".join(C[fs]["isect"]) if fs in C else ""
            if any(x not in ("—", "无") for x in cells):
                used = len(re.findall(r"pipes\." + field + r"\b|\." + field + r"\b(?=[,)\s])", scene_rs))
                rows.append([field, vs, cells[0], fs or "(无)", cells[1], isect or "无", used])
        table(["管线", "顶点入口", "顶点可达", "片元入口", "片元可达", "片元活求交函数", "scene.rs 引用数"], rows)
        J["contexts"][label] = {"period": period, "lib": lib, "entries": C}
        for f in L.fns:
            for c, ln, k in L.calls[f]:
                res, shown, dom = L.live_edge(f, k, env)
                if res is False and (c in TARGETS or c in ("night_scene", "kovik_surface", "surface_swell") or c in L.isect):
                    why_dead = f"被第 {dom} 行恒真 return 支配" if dom else "条件恒假: " + "; ".join(
                        f"`{a_[:60]}`⇒`{(b_ or a_)[:80]}`" for a_, b_, v in shown if v is False)
                    dead_log.append([label, lib, f, c, ln, why_dead])
    md.append("### 判死的相关调用点（逐条可人工核对）\n")
    table(["情形", "库", "调用方", "被调", "行", "依据"], dead_log)
    J["dead"] = dead_log

    def n(label, entry, t):
        return J["contexts"][label]["entries"][entry]["targets"][t]

    city = ["land_fs", "facade_fs", "facade_clip_fs", "terrain_fs", "mirror_land_fs"]
    for label, period, lib, _ in CONTEXTS:
        night = period == "Night"
        for e in city:
            ck(f"{label}/{e}: kovik_rooms {'活' if night else '死'}", (n(label, e, "kovik_rooms") > 0) == night, "")
            ck(f"{label}/{e}: kovik_pane 恰一条活路径", n(label, e, "kovik_pane") == 1, str(n(label, e, "kovik_pane")))
            ck(f"{label}/{e}: 片元 packet/swell {'死' if night else '活'}", (n(label, e, "packet") > 0) != night, "")
        ck(f"{label}/ridge_fs: 仅夜间经 hills→night_scene 触及 P", (n(label, "ridge_fs", "kovik_pane") > 0) == night, "")
        for e in ["sea_vs", "sea_fs", "settlement_vs", "facade_vs", "crest_vs"]:
            ck(f"{label}/{e}: Q 四时段均活", n(label, e, "swell") > 0 and n(label, e, "packet") >= 2, "")
        # kovik_pane 的唯一活路径在夜间来自 kovik_rooms, 其余时段来自 kovik_surface
        L = libs[lib]
        env = ctx_env(L, period, look)
        via = "kovik_rooms" if L.sites("land_fs", "kovik_rooms", env) else "kovik_surface"
        ck(f"{label}: kovik_pane 经 {'kovik_rooms' if night else 'kovik_surface'}", via == ("kovik_rooms" if night else "kovik_surface"), via)
        sw = tri("period_has(PERIOD_STRONG_WAVES, g)", env)
        ck(f"{label}: surface_swell ×1.38 仅暮光", sw == (period == "Sunset"), str(sw))

    md.append("## 6 自检\n")
    table(["#", "断言", "结果", "细节"], [[i + 1, c[0], "通过" if c[1] else "**失败**", c[2][:120] if not c[1] else ""] for i, c in enumerate(checks)])
    fails = [c for c in checks if not c[1]]
    md.insert(2, f"自检 {len(checks) - len(fails)}/{len(checks)} 通过。\n")
    J["checks"] = [{"name": c[0], "ok": c[1], "detail": c[2]} for c in checks]
    (a.out / "proof.md").write_text("\n".join(md) + "\n")
    (a.out / "proof.json").write_text(json.dumps(J, ensure_ascii=False, indent=1))
    print(f"checks {len(checks) - len(fails)}/{len(checks)} -> {a.out}/proof.md")
    for c in fails:
        print("FAIL", c[0], c[2][:300])
    return 1 if (a.check and fails) else 0


if __name__ == "__main__":
    sys.exit(main())
