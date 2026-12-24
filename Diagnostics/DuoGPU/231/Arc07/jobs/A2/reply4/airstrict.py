#!/usr/bin/env python3
"""Strict AIR (.ll) comparison. Supersedes jobs/A2/final/airfull.py. Read only.

  airstrict.py lib A.ll B.ll [added=f,g] [entries=f] [declares=d]
  airstrict.py chain A.ll ENTRY_A B.ll ENTRY_B [new=old,...]

Fail closed. Reading raises Unrecognised for: a top-level line of an unknown form, unknown named
metadata, any second definition of a function, type, global, declaration, attribute group, metadata node or
named list, an entry record that does not name exactly one defined function, two entry records for one
function, and any %, @, # or ! reference that does not resolve. An alias, ifunc, comdat, module asm or
use-list line is an unknown form. A comparison is `clean` only if every result field except the INFO ones is
empty, so a field nobody thought of fails by default.
Ignored on purpose: numbering, comments, file paths, order of entry records.
"""
import re, sys


class Unrecognised(ValueError):
    pass


NAME = r'(?:"[^"]*"|[-\w.$]+)'
# strings come first so that nothing inside one is taken for a reference
TOK = re.compile(rf'!?"(?:[^"\\]|\\.)*"|[%@]{NAME}|(?<![\w"])![0-9]+\b|(?<= )#[0-9]+\b')
IGNORED_LISTS = {"air.source_file_name"}
ENTRY_LISTS = {"air.vertex": "vertex", "air.fragment": "fragment", "air.kernel": "kernel"}
LISTS = IGNORED_LISTS | set(ENTRY_LISTS) | {"llvm.module.flags", "llvm.ident", "air.compile_options", "air.version", "air.language_version", "air.function_constants"}
INFO = {"functions", "raw_text_differs", "added"}
bare = lambda s: s[1:].strip('"')


def short(n):
    m = re.match(r"_ZL?(\d+)", n)
    return n[m.end():m.end() + int(m[1])] if m else n


def rename(name, names):
    """Mapped-back symbol. Handles plain, _Z and _ZL names; anything else is left alone and will show as different."""
    for new, old in names.items():
        if name == new:
            return old
        m = re.match(rf"(_ZL?){len(new)}{re.escape(new)}", name)
        if m:
            return f"{m[1]}{len(old)}{old}" + name[m.end():]
    return name


def uncomment(l):
    if ";" not in l:
        return l
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|;', l):
        if m[0] == ";":
            return l[:m.start()].rstrip()
    return l


class Module:
    def __init__(self, path=None, text=None):
        t = text if text is not None else open(path).read()
        self.attr, self.node, self.named, self.type, self.glob, self.decl, self.fn, self.target = {}, {}, {}, {}, {}, {}, {}, {}
        self.source, body, name = t, None, None

        def put(d, k, v, what):
            if k in d:
                raise Unrecognised(f"{what} {k} defined twice")
            d[k] = v

        for no, l in enumerate(t.split("\n"), 1):
            l = uncomment(l)
            if body is not None:
                body.append(l)
                if l == "}":
                    put(self.fn, name, "\n".join(body), "function")
                    body = None
                elif re.match(r"(define|declare|attributes|target)\b|![\w.]+ =|[%@]\S+ = type", l):
                    raise Unrecognised(f"line {no}: function {name} is not closed")
                continue
            if not l.strip() or re.match(r"0x[0-9a-f]+ -- [^\n]*:$|/.*:\s+file format LLVM IR$|source_filename = \"[^\"]*\"$", l):
                continue
            m = re.match(rf"define [^@]*(@{NAME})\(.*\{{$", l)
            if m:
                name, body = bare(m[1]), [l]
            elif m := re.match(r"attributes #(\d+) = (\{.*\})$", l):
                put(self.attr, m[1], m[2], "attribute group")
            elif m := re.match(r"!(\d+) = ((?:distinct )?!\{.*\})$", l):
                put(self.node, m[1], m[2], "metadata node")
            elif m := re.match(r"!([A-Za-z][\w.]*) = !\{(.*)\}$", l):
                if m[1] not in LISTS:
                    raise Unrecognised(f"line {no}: named metadata !{m[1]}")
                put(self.named, m[1], m[2], "named metadata")
            elif m := re.match(rf"(%{NAME}) = type (\S.*)$", l):
                if re.fullmatch(r"%\d+", m[1]):
                    raise Unrecognised(f"line {no}: numbered type")
                put(self.type, bare(m[1]), m[2], "type")
            elif (m := re.match(rf"(@{NAME}) = (.*)$", l)) and re.search(r"\b(global|constant)\b", m[2]) and not re.search(r"\b(alias|ifunc|comdat)\b", TOK.sub("", m[2])):
                put(self.glob, bare(m[1]), m[2], "global")
            elif m := re.match(rf"declare [^@]*(@{NAME})\(.*$", l):
                put(self.decl, bare(m[1]), l, "declaration")
            elif m := re.match(r'target (datalayout|triple) = "([^"]*)"$', l):
                put(self.target, m[1], m[2], "target")
            else:
                raise Unrecognised(f"line {no}: {l[:90]!r}")
        if body is not None:
            raise Unrecognised(f"function {name} is not closed")
        if set(self.target) != {"datalayout", "triple"} or not self.fn:
            raise Unrecognised("target or functions missing")
        both = (self.fn.keys() & self.decl.keys()) | (self.fn.keys() & self.glob.keys()) | (self.decl.keys() & self.glob.keys())
        if both:
            raise Unrecognised(f"symbol of two kinds {sorted(both)}")
        self.entry = {}
        for key, kind in ENTRY_LISTS.items():
            items = [x.strip() for x in self.named.get(key, "").split(",") if x.strip()]
            for x in items:
                if not re.fullmatch(r"!\d+", x) or x[1:] not in self.node:
                    raise Unrecognised(f"{key}: {x}")
                who = [bare(k) for k in TOK.findall(self.node[x[1:]]) if k[0] == "@"]
                if len(who) != 1 or who[0] not in self.fn:
                    raise Unrecognised(f"{key}: record {x} names {who}")
                put(self.entry, who[0], (kind, x[1:]), "entry record for")
        self.memo, self.used = {}, set()
        for n in self.fn:                           # resolve everything now, not only what a chain reaches
            self.canon(n)
        self.facts()
        idle = [f"#{k}" for k in self.attr.keys() - {u[1:] for u in self.used if u[0] == "#"}] + [f"!{k}" for k in self.node.keys() - {u[1:] for u in self.used if u[0] == "!"}]
        if idle:
            raise Unrecognised(f"never referenced: {sorted(idle)[:5]}")

    def close(self, s, names, local=frozenset()):
        order, queue, extra, seen = {}, [], [], set()

        def one(m):
            x = m[0]
            if x[0] == '"' or x[:2] == '!"':
                return x
            if x[0] == "#":
                if x[1:] not in self.attr:
                    raise Unrecognised(f"attribute group {x}")
                self.used.add(x)
                return "#" + TOK.sub(one, self.attr[x[1:]])
            if x[0] == "!":
                if x[1:] not in self.node:
                    raise Unrecognised(f"metadata {x}")
                self.used.add(x)
                if x not in order:
                    order[x] = len(order)
                    queue.append(x)
                return f"!m{order[x]}"
            n = bare(x)
            if x[0] == "%":
                if n in self.type:
                    if n in local:
                        raise Unrecognised(f"{x} is a type and a value")
                    if x not in seen:
                        seen.add(x)
                        extra.append(f"{x} = type " + TOK.sub(one, self.type[n]))
                elif n not in local:
                    raise Unrecognised(f"{x} is neither a type nor a value of the function")
                return x
            if n not in self.fn and n not in self.decl and n not in self.glob:
                raise Unrecognised(f"symbol {x}")
            if x not in seen:
                seen.add(x)
                if n in self.decl:
                    extra.append(TOK.sub(one, self.decl[n]))
                elif n in self.glob:
                    extra.append(f"@{rename(n, names)} = " + TOK.sub(one, self.glob[n]))
            return "@" + rename(n, names)

        out = [TOK.sub(one, s)]
        while queue:
            k = queue.pop(0)
            out.append(f"!m{order[k]} = " + TOK.sub(one, self.node[k[1:]]))
        t = "\n".join(out + sorted(extra))
        for new, old in names.items():              # alias-scope strings carry entry names
            t = re.sub(rf'(?<=")air-alias-scopes\({re.escape(new)}\)(?=")', f"air-alias-scopes({old})", t)
        return t

    def values(self, n):
        """Names a function defines: arguments, results, labels and the unnamed entry block."""
        lines = self.fn[n].split("\n")
        head = lines[0][lines[0].index("@"):]
        sig = head[:head.rindex(")")]
        arg = {bare(x) for x in TOK.findall(sig) if x[0] == "%" and bare(x) not in self.type}
        out = arg | {bare(m[1]) for l in lines[1:] if (m := re.match(rf"\s+(%{NAME}) = ", l))} | {m[1].strip('"') for l in lines[1:] if (m := re.match(rf"({NAME}):", l))}
        if not re.match(rf"{NAME}:", next(l for l in lines[1:] if l.strip())):
            out.add(str(sum(x.isdigit() for x in arg)))
        return out

    def canon(self, n, names=None):
        key = (n, tuple((names or {}).items()))
        if key not in self.memo:
            s = self.fn[n]
            if n in self.entry:
                s += "\nentry {} !{}".format(*self.entry[n])
            self.memo[key] = self.close(s, names or {}, self.values(n))
        return self.memo[key]

    def facts(self):
        """Everything of the module that is not a function body, whether referenced or not."""
        f = {"target " + k: v for k, v in self.target.items()}
        f.update({"list " + k: self.close(v, {}) for k, v in self.named.items() if k not in ENTRY_LISTS})
        for k in IGNORED_LISTS:
            f.pop("list " + k, None)
        f.update({"type " + k: self.close(v, {}) for k, v in self.type.items()})
        f.update({"global " + k: self.close(v, {}) for k, v in self.glob.items()})
        f.update({"declare " + k: self.close(v, {}) for k, v in self.decl.items()})
        return f

    def closure(self, root):
        if root not in self.fn:
            raise Unrecognised(f"entry {root} is not defined")
        seen, q = [], [root]
        while q:
            n = q.pop(0)
            if n not in seen:
                seen.append(n)
                q += sorted({bare(x) for x in TOK.findall(self.fn[n]) if x[0] == "@" and bare(x) in self.fn})
        return seen


def facts_diff(a, b, declares=()):
    x, y = a.facts(), b.facts()
    d = {k for k in x.keys() | y.keys() if x.get(k) != y.get(k)}
    want = {"declare " + n for n in declares}
    return sorted((d - want) | {k + " (expected, absent)" for k in want if k in x or k not in y})


def lib(a, b, added=(), entries=(), declares=()):
    new = sorted(b.fn.keys() - a.fn.keys())
    ent = {short(n) for n in b.entry.keys() - a.entry.keys()}
    return dict(functions=len(a.fn), raw_text_differs=sum(a.fn[n] != b.fn[n] for n in a.fn.keys() & b.fn.keys()), added=[short(n) for n in new],
                changed=sorted(short(n) for n in a.fn.keys() & b.fn.keys() if a.canon(n) != b.canon(n)), missing=sorted(short(n) for n in a.fn.keys() - b.fn.keys()),
                added_not_as_expected=sorted(set(map(short, new)) ^ set(added)) + ([] if len(new) == len(added) else ["count"]),
                entries_not_as_expected=sorted(ent ^ set(entries)), module_differs=facts_diff(a, b, declares))


def chain(a, ea, b, eb, names=None, declares=()):
    names = names or {}
    A, B, mapped = a.closure(ea), b.closure(eb), {}
    for n in B:
        mapped.setdefault(rename(n, names), []).append(n)
    leak = {short(n) for v in mapped.values() if len(v) > 1 for n in v} | {short(n) for n in B if names and short(n) in names.values()}
    return dict(functions=[len(A), len(B)], changed=sorted(short(n) for n in A if n in mapped and any(a.canon(n) != b.canon(x, names) for x in mapped[n])),
                only_a=sorted(short(n) for n in set(A) - set(mapped)), only_b=sorted(short(n) for n in set(mapped) - set(A)), leak=sorted(leak),
                names_not_reached=sorted(set(names) - {short(n) for n in B}), module_differs=facts_diff(a, b, declares))


def problems(r):
    return {k: v for k, v in r.items() if k not in INFO and v}


clean = lambda r: not problems(r)


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["lib"] and len(a) >= 3:
            kw = {k: v.split(",") for k, v in (x.split("=", 1) for x in a[3:])}
            r = lib(Module(a[1]), Module(a[2]), **kw)
        elif a[:1] == ["chain"] and len(a) in (5, 6):
            r = chain(Module(a[1]), a[2], Module(a[3]), a[4], dict(p.split("=") for p in a[5].split(",")) if len(a) > 5 else {})
        else:
            raise SystemExit(__doc__)
    except Unrecognised as e:
        print("UNRECOGNISED", e)
        sys.exit(2)
    print("SAME" if clean(r) else "DIFFERENT", r)
    sys.exit(not clean(r))
