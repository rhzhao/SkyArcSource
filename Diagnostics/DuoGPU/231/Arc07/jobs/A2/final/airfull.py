#!/usr/bin/env python3
"""Full-text AIR (.ll) comparison. Replaces `same` and `all` of jobs/A2/fix/airgraph.py. Read only.

  airfull.py lib A.ll B.ll [added1,added2,...]          every A function kept in B, and B adds exactly these
  airfull.py chain A.ll ENTRY_A B.ll ENTRY_B [new=old,...]   the two reachable closures, copies mapped to originals

A function's canonical text holds everything its body refers to, not only the line text:
  #N          replaced by the attribute group's content
  !N          renumbered in order of first use, node contents appended, so sharing and distinctness are kept
  callee      each external declaration with its own expanded attributes
  %struct, @global  definitions appended
  entry       its record in !air.vertex / !air.fragment (argument kinds, binding slots, render targets)
Numbers may drift freely. Any change of content is reported. Module flags, options, target, layout and the
language version are compared once per pair. Paths, ModuleID, the compiler banner and
"; preds" comments are ignored.
"""
import re, sys

SYM = r'@(?:"[^"]+"|[\w.$]+)'
TYP = r'%(?:"struct[^"]*"|struct[\w.]*)'
MD = re.compile(r'(?<![\w"])!(\d+)\b')
bare = lambda s: s.strip('@%"')


def short(n):
    m = re.match(r"_ZL?(\d+)", n)
    return n[m.end():m.end() + int(m[1])] if m else n


class Module:
    def __init__(self, path=None, text=None):
        t = self.text = re.sub(r"[ \t]*; preds = [^\n]*", "", text if text is not None else open(path).read())
        self.attr = dict(re.findall(r"^attributes #(\d+) = (\{.*\})$", t, re.M))
        self.node = dict(re.findall(r"^!(\d+) = (.*)$", t, re.M))
        self.named = dict(re.findall(r"^!([A-Za-z][\w.]*) = !\{(.*)\}$", t, re.M))
        self.type = dict(re.findall(rf"^({TYP}) = type (.*)$", t, re.M))
        self.glob = {bare(a): b for a, b in re.findall(rf"^({SYM}) = (.*)$", t, re.M)}
        self.decl = {bare(re.search(SYM, l)[0]): l for l in re.findall(r"^declare .*$", t, re.M)}
        self.fn = {}
        for m in re.finditer(r"^define .*?^\}", t, re.M | re.S):
            n = bare(re.search(SYM, m[0])[0])
            if n in self.fn:
                raise ValueError(f"{n} defined twice")
            self.fn[n] = m[0]
        if len(self.fn) != len(re.findall(r"^define ", t, re.M)):
            raise ValueError("a definition was not parsed")
        self.entry = {}
        for kind in ("vertex", "fragment", "kernel"):
            for i in MD.findall(self.named.get("air." + kind, "")):
                name = [bare(x) for x in re.findall(SYM, self.node[i]) if bare(x) in self.fn]
                if len(name) != 1:
                    raise ValueError(f"entry record !{i} has no definition")
                self.entry[name[0]] = (kind, i)
        self.memo = {}

    def head(self):
        """Module facts that apply to every function."""
        keep = {k: v for k, v in self.named.items() if k not in ("air.vertex", "air.fragment", "air.kernel", "air.source_file_name", "llvm.ident")}
        return re.findall(r"^target .*$", self.text, re.M) + [k + self.close("!{" + v + "}", {}) for k, v in sorted(keep.items())]

    def close(self, s, names):
        """Canonical text of s with every reference resolved."""
        order, queue, extra, seen = {}, [], [], set()

        def ref(m):
            if m[1] not in order:
                order[m[1]] = len(order)
                queue.append(m[1])
            return f"!m{order[m[1]]}"

        def line(x):
            x = re.sub(r"(?<= )#(\d+)", lambda m: "#" + self.attr[m[1]], x)
            x = MD.sub(ref, x)
            for y in sorted(set(re.findall(TYP, x)) | set(re.findall(SYM, x))):
                if y in seen:
                    continue
                seen.add(y)
                n = bare(y)
                if y[0] == "%":
                    extra.append(y + " = type " + line(self.type[y]))
                elif n in self.decl:
                    extra.append(line(self.decl[n]))
                elif n in self.glob:
                    extra.append(y + " = " + line(self.glob[n]))
                elif n not in self.fn:
                    raise ValueError(f"unresolved symbol {y}")
            return x

        out = [line(s)]
        while queue:
            k = queue.pop(0)
            out.append(f"!m{order[k]} = " + line(self.node[k]))
        t = "\n".join(out + sorted(extra))
        for new, old in names.items():
            t = t.replace(f"_Z{len(new)}{new}", f"_Z{len(old)}{old}")
            t = re.sub(rf"(?<![\w.$]){re.escape(new)}(?![\w.$])", old, t)
        return t

    def canon(self, n, names=None):
        key = (n, tuple((names or {}).items()))
        if key not in self.memo:
            s = self.fn[n]
            if n in self.entry:
                kind, i = self.entry[n]
                s += f"\nentry {kind} !{i}"
            self.memo[key] = self.close(s, names or {})
        return self.memo[key]

    def calls(self, n):
        return {bare(x) for x in re.findall(SYM, self.fn[n]) if bare(x) in self.fn} - {n}

    def closure(self, root):
        if root not in self.fn:
            raise ValueError(f"entry {root} is not defined")
        seen, q = [], [root]
        while q:
            n = q.pop(0)
            if n not in seen:
                seen.append(n)
                q += sorted(self.calls(n))
        return seen


def lib(a, b, added=()):
    """Returns (changed, missing, added, unexpected additions, module facts differ, raw text differs)."""
    changed = sorted(n for n in a.fn if n in b.fn and a.canon(n) != b.canon(n))
    raw = sum(a.fn[n] != b.fn[n] for n in a.fn if n in b.fn)
    new = sorted(b.fn.keys() - a.fn.keys())
    wrong = sorted(set(map(short, new)) ^ set(added))
    return dict(changed=[short(n) for n in changed], missing=[short(n) for n in a.fn if n not in b.fn], added=[short(n) for n in new],
                added_not_as_expected=wrong, module_differs=a.head() != b.head(), raw_text_differs=raw, functions=len(a.fn))


def chain(a, ea, b, eb, names=None):
    names = names or {}
    A, B = a.closure(ea), b.closure(eb)
    back = lambda n: next((n.replace(f"_Z{len(k)}{k}", f"_Z{len(v)}{v}") if n.startswith("_Z") else v for k, v in names.items() if short(n) == k), n)
    mapped = {}
    for n in B:
        mapped.setdefault(back(n), []).append(n)
    # A private chain that calls an original of a copied function would vanish once names are mapped back.
    leak = sorted(short(n) for v in mapped.values() if len(v) > 1 for n in v) + sorted(short(n) for n in B if short(n) in names.values())
    unused = sorted(set(names) - {short(n) for n in B})
    changed = sorted(short(n) for n in A if n in mapped and any(a.canon(n) != b.canon(x, names) for x in mapped[n]))
    return dict(changed=changed, only_a=sorted(short(n) for n in set(A) - set(mapped)), only_b=sorted(short(n) for n in set(mapped) - set(A)),
                leak=sorted(set(leak)), names_not_reached=unused, module_differs=a.head() != b.head(), functions=[len(A), len(B)])


def clean(r):
    return not any(r[k] for k in ("changed", "missing", "added_not_as_expected", "only_a", "only_b", "leak", "names_not_reached", "module_differs") if k in r)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["lib"] and len(a) in (3, 4):
        r = lib(Module(a[1]), Module(a[2]), a[3].split(",") if len(a) > 3 else ())
    elif a[:1] == ["chain"] and len(a) in (5, 6):
        r = chain(Module(a[1]), a[2], Module(a[3]), a[4], dict(p.split("=") for p in a[5].split(",")) if len(a) > 5 else {})
    else:
        raise SystemExit(__doc__)
    print(r)
    sys.exit(not clean(r))
