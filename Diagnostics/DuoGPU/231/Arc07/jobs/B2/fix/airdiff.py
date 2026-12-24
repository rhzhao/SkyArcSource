"""Classify AIR text differences by data flow, not by line text. Read only.

A function is reduced to its observable roots: every block's side effects,
calls and terminator, each hashed through its full operand graph. SSA numbers,
block labels, metadata, attributes and instruction placement inside a block are
not part of the hash. Four hashes are compared, from strict to loose:

  graph    operand order kept
  commute  operands of fadd/fmul/add/mul/and/or/xor sorted (bit identical)
  assoc    fast fadd/fsub/fneg and fast fmul trees flattened (order may change bits)
If control flow differs, the value sets are compared without it (flow_shape).
'unresolved' means this tool cannot reduce the pair. It is not proof of different maths.
"""
import hashlib, re
from collections import Counter

ROUNDS = 24
COMM = {"fadd", "fmul", "add", "mul", "and", "or", "xor"}
ATTR = re.compile(r"\b(?:noundef|nocapture|readonly|readnone|writeonly|nonnull|noalias|returned|inbounds|zeroext|signext|inreg)\b |\balign \d+ (?=[%@(\[{<])|dereferenceable(?:_or_null)?\(\d+\) ?|\"[\w-]+\"(?:=\"[^\"]*\")? ?")
TOK = re.compile(r'%[\w.$]+|%"[^"]+"')


def functions(ll):
    out = {}
    for m in re.finditer(r"(?ms)^define .*?^}", ll):
        out[re.search(r'@"?([\w.$]+)"?\(', m[0])[1]] = m[0]
    return out


def h(*x): return hashlib.blake2b(repr(x).encode(), digest_size=10).hexdigest()


def clean(l):
    l = re.sub(r", !\w+(?:\.\w+)* !\d+", "", l); l = re.sub(r" #\d+", "", l.split(" ; ")[0])
    l = re.sub(r"\b(?:tail|notail|musttail) call", "call", l)
    while True:
        n = ATTR.sub("", l)
        if n == l: return n.strip()
        l = n


def split(s):
    out, d, cur = [], 0, ""
    for c in s:
        if c in "<([{": d += 1
        if c in ">)]}": d -= 1
        if c == "," and d == 0: out.append(cur.strip()); cur = ""
        else: cur += c
    return out + [cur.strip()]


class Fn:
    """keep: value of N01_KEEP31 to fold (None leaves the load visible)."""
    def __init__(self, text, keep=None):
        lines = text.split("\n"); head = lines[0]
        sig = head[head.index("("):head.rindex(")") + 1]
        self.args = [TOK.findall(clean(a))[-1] for a in split(sig[1:-1]) if TOK.findall(a)]
        self.args = [a for a in self.args if not a.startswith("%struct")]
        self.blocks, cur = [], None
        n = len(self.args); first = str(n)
        cur = [first, []]; self.blocks.append(cur)
        body = "\n".join(lines[1:-1]); body = re.sub(r"\n    (?=i\d+ |\])", " ", body)      # switch tables
        body = re.sub(r"\n  +\]", " ]", body)
        for l in body.split("\n"):
            if not l.strip() or l.lstrip().startswith(";"): continue
            m = re.match(r'^([\w.$]+):', l)
            if m: cur = [m[1], []]; self.blocks.append(cur); continue
            c = clean(l); m = re.match(r"(%[\w.$]+) = (.*)", c)
            cur[1].append((m[1], m[2]) if m else (None, c))
        self.keep = keep; self.text = text
        # the entry block has no label, it owns the next number after the arguments
        self.known = set(self.args) | {r for b in self.blocks for r, _ in b[1] if r} | {"%" + b[0] for b in self.blocks}
        lost = {t for b in self.blocks for _, s in b[1] for t in TOK.findall(s) if not t.startswith(("%struct", '%"struct'))} - self.known
        if lost: raise ValueError(f"unparsed operands {sorted(lost)[:5]}")

    def hash(self, mode, flow=True):
        """flow=False drops control flow: phi keeps only its incoming values, and the
        result is the set of values used by anything but fast sums and products."""
        ty = ATTR
        val = {a: h("arg", i) for i, a in enumerate(self.args)}
        blk = {b[0]: h("block") for b in self.blocks}
        const = {}
        get = lambda t: val.get(t) or h("fwd", 0)
        ops_f = {}
        for rnd in range(ROUNDS):
            new = {}; prod, summ, flip = {}, {}, {}; seen = set()
            for name, ins in self.blocks:
                bag, seq, epoch = [], [], 0; term = None
                for r, s in ins:
                    op = s.split(" ", 1)[0]
                    if op == "phi":
                        t = s[4:s.index(" [")]
                        inc = [split(x) for x in re.findall(r"\[ (.*?) \](?:,|$)", s)]
                        same = {get(v) if v[0] == "%" else v for v, b in inc}
                        c = next(iter(same)) if len(same) == 1 and rnd else h("phi", t, sorted((get(v) if v[0] == "%" else v, blk[b[1:]]) for v, b in inc) if flow else sorted(same))
                    elif op == "br" and s.startswith("br i1 %"):        # logical inverse of the test = swapped targets
                        m = re.match(r"br i1 (%[\w.]+), label %([\w.$]+), label %([\w.$]+)", s); a, b = blk[m[2]], blk[m[3]]
                        q = const.get(m[1])
                        term = h("jump", a if q else b) if q is not None else h("br", flip[m[1]], b, a) if m[1] in flip else h("br", get(m[1]), a, b)
                    elif op in ("br", "switch", "ret", "unreachable", "indirectbr"):
                        c = h(re.sub(r"label %([\w.$]+)", lambda m: "L" + blk[m[1]], s) if not TOK.search(re.sub(r"label %[\w.$]+", "", s)) else
                              TOK.sub(lambda m: get(m[0]) if not m[0].startswith("%struct") else m[0], re.sub(r"label %([\w.$]+)", lambda m: "L" + blk[m[1]], s)))
                        term = c
                    elif op in COMM or op in ("fsub", "fneg"):
                        m = re.match(r"(\w+)((?: (?:fast|nnan|ninf|nsz|arcp|contract|afn|reassoc|nuw|nsw))*) (<\d+ x [\w.]+>|[\w.]+) (.*)", s)
                        flags, t = m[2], m[3]; raw = split(m[4]); v = [get(x) if x[0] == "%" else "C" + x for x in raw]
                        if self.keep is not None and op == "and" and t == "i1":
                            k = [x for x in raw if const.get(x) is not None]
                            if k:
                                o = next(i for i, x in enumerate(raw) if x == k[0]) ^ 1
                                if const[k[0]]: val[r] = v[o]; continue
                        fast = " fast" in flags
                        if mode == "assoc" and fast and op == "fmul":
                            f = []
                            for x, y in zip(raw, v): f += prod.get(x, [y])
                            prod[r] = sorted(f); c = h("prod", t, prod[r])
                        elif mode == "assoc" and fast and op in ("fadd", "fsub", "fneg"):
                            f = []
                            for i, (x, y) in enumerate(zip(raw, v)):
                                neg = (op == "fsub" and i == 1) or op == "fneg"
                                f += [(k, -g if neg else g) for k, g in summ.get(x, [(y, 1)])]
                            summ[r] = sorted(f); c = h("sum", t, summ[r])
                        else:
                            c = h(op, flags, t, sorted(v) if mode != "graph" and op in COMM else v)
                    else:
                        if self.keep is not None:
                            if op == "load" and "N01_KEEP31" in s: const[r] = self.keep; val[r] = h("keep"); continue
                            m = re.match(r"(?:icmp (eq|ne) i8 (%[\w.]+), 0|trunc i8 (%[\w.]+) to i1)$", s)
                            if m and const.get(m[2] or m[3]) is not None:
                                x = const[m[2] or m[3]]; const[r] = (not x) if m[1] == "eq" else x; val[r] = h("k", const[r]); continue
                            m = re.match(r"select i1 (%[\w.]+), i1 true, i1 (%[\w.]+)$", s)
                            if m and const.get(m[2]) is False:
                                val[r] = get(m[1])
                                if m[1] in flip: flip[r] = flip[m[1]]
                                continue
                            m = re.match(r"select i1 (%[\w.]+), i1 (.*), i1 false$", s)
                            if m and const.get(m[2]) is True: val[r] = get(m[1]); continue
                        m = re.match(r"([fi]cmp)((?: fast)?) (\w+) (.*)", s)
                        if m and m[3] in INV:
                            flip[r] = h(TOK.sub(lambda t: t[0] if t[0].startswith("%struct") else get(t[0]), f"{m[1]}{m[2]} {INV[m[3]]} {m[4]}"))
                        body = TOK.sub(lambda m: m[0] if m[0].startswith(("%struct", "%\"struct")) else get(m[0]), s)
                        if op == "load" and "addrspace(2)*" not in s: body += f" e{epoch}"
                        c = h(body)
                        if op == "alloca": c = h("alloca", s, sum(1 for q, z in ins[:ins.index((r, s))] if z == s))
                        if op == "store" or (op == "call" and (r is None or re.search(r"intersect|query", s))): epoch += 1; seq.append(c)
                        elif op == "call" and not PURE.search(s): bag.append(c)
                    if r: val[r] = c
                    if op not in COMM and op not in ('fsub', 'fneg', 'br', 'switch', 'alloca', 'xor') and c: seen.add(flip.get(r, c))
                new[name] = h(sorted(bag), seq, term)
            blk = new
        return Counter(blk.values()) if flow else seen


OPS = lambda t: Counter(re.sub(r"^(?:tail |notail )?", "", l.split(" = ", 1)[-1].strip()).split(" ")[0] for l in t.split("\n")[1:-1] if l.startswith("  "))
CALLS = lambda t: Counter(re.findall(r'call [^\n]*?@"?([\w.$]+)"?\(', t))
# value-only math: reaches the roots through its users, a repeated call is not a new effect
PURE = re.compile(r"@(?:air\.(?:fast_\w+|dot|mix|fmin|fmax|clamp|floor|rint|abs|fabs|sqrt|pow|convert|dfdx|dfdy|fwidth|unpack|pack|sign|step|smoothstep)|llvm\.)[\w.]*\(")
INV = {"une": "oeq", "ult": "oge", "ule": "ogt", "ugt": "ole", "uge": "olt", "ne": "eq", "sge": "slt", "sle": "sgt"}
FM = ("fadd", "fsub", "fmul", "fdiv", "fneg")


def verdict(a, b, keep=None):
    """a, b function texts. Returns the first level at which they agree."""
    if a == b: return "identical"
    x, y = Fn(a), Fn(b, keep)
    for mode, name in (("graph", "symbol_or_placement"), ("commute", "operand_swap"), ("assoc", "association_only")):
        if x.hash(mode) == y.hash(mode):
            return name if mode != "graph" or OPS(a) == OPS(b) else "same_graph_repeated_values"
    for mode, name in (("commute", "flow_shape"), ("assoc", "flow_shape_and_association")):
        if x.hash(mode, False) == y.hash(mode, False): return name
    return "unresolved"
