"""Offline second-PSO sources only. Never substitute for C03 full libraries."""
from hashlib import sha256
import csv
import io
import re
from assemble import ROOT, write, LIBS
import sys
sys.path.insert(0,str(ROOT/'evidence/tools'))
import msl219 as m
from guard import reachable as closure
from guard import guard


def slim(src):
    a = m.Analysis(src)
    keep = closure(a,"facade_vs") | closure(a,"facade_fs")
    drop = set(a.unit.fns) - keep
    pieces = []
    for item in a.unit.items:
        if item.kind == "fn" and item.name in drop:
            pieces.append(src[item.lead:item.start])  # keep comments and macros
        else:
            pieces.append(item.full)
    s = "".join(pieces) + a.unit.tail
    b = m.Analysis(s)
    assert b.unit.directives() == a.unit.directives() and b.unit.decls() == a.unit.decls()
    assert set(b.unit.entries()) == {"facade_vs","facade_fs"}
    assert set(b.unit.fns) == keep
    assert all(a.unit.fns[n].text == b.unit.fns[n].text for n in keep)
    # Independent lexical scan catches skipped calls in control expressions.
    assert not re.search(r"\b(?:"+"|".join(sorted(drop))+r")\s*\(", m.strip_comments(s))
    for n in ("facade_fs","facade_vs"):
        assert a.profile(n) == b.profile(n)
    return s,len(a.unit.entries()),len(keep)


def main(folder=ROOT):
    table = io.StringIO()
    w = csv.writer(table,lineterminator="\n")
    w.writerow("library mode full_sha companion_sha full_bytes companion_bytes full_entries companion_entries kept_functions".split())
    for lib in LIBS[:3]:
        base = m.Analysis((folder/"off"/(lib+".metal")).read_text())
        for mode in ("split","on"):
            name = lib+".metal"
            full = (folder/"page"/mode/name).read_text()
            text, n, funcs = slim(full)
            guard(base,m.Analysis(text))
            write(folder/"page/companion"/mode/name,text)
            w.writerow([lib,mode,*[sha256(x.encode()).hexdigest() for x in (full,text)],
                        len(full.encode()),len(text.encode()),n,2,funcs])
            print(lib,mode,n,"-> 2 entries",funcs,"functions; exact bytes of both closures")
    write(folder/"page/pairs.csv",table.getvalue())


if __name__ == "__main__":
    main()
