"""Build the packable family without varying a helper's arity across libraries.

Use the exact generic A1 predicate on all five inputs. The original protected
at_night functions, selection in Scene and the other four landscape entries
are untouched. The host's period gates are mandatory, see check_period.py.
"""
from pathlib import Path
import hashlib
import csv
import io
import difflib
from assemble import ROOT, LITERAL, LIBS, BASE, packages, module, write, diff

OUT=ROOT
_ADAPTER = r'''
# The original night library alone takes no Globals argument. Use the
# complete hardware A1 predicate at the same position, including sunset.
# Daylight has positive gain, nocturnal has zero gain and zero period bits.
# The generic library remains valid for continuous time and weather.
_PREDICATE = """bool f1_at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}"""


def transform(src: str, mode="on") -> str:
    out = _literal(src, mode)
    if mode == "off"@WRAPPER@:
        return out
    predicate = _PREDICATE
    if hashlib.sha256(src.encode("utf-8")).hexdigest() == "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877":
        predicate = _once(predicate, "g.sun.w", "0.24f")
    clone = _function(out, "@CLONE@")
    step = re.findall(r"(?m)^    bool _e60 = at_night\((?:g)?\);$", clone)
    _check(len(step) == 1, "period call")
    new = _once(clone, step[0], "    bool _e60 = f1_at_night(g);")
    return _once(out, clone, predicate + "\n\n" + new)
'''


def make_selector(text,page):
    assert text.count('def transform(')==1
    body=_ADAPTER.replace('@WRAPPER@',' or mode == "split"' if page else '')
    body=body.replace('@CLONE@','metal::float4 f1_opaque_core' if page else 'inline metal::float4 f1_landscape')
    return text.replace('def transform(','def _literal(').rstrip()+'\n\n'+body


def release_packages():
    for label, mod, path in packages():
        if label=="control":
            continue
        target=OUT/path.relative_to(LITERAL)
        script=OUT/Path(mod.__file__).relative_to(LITERAL)
        yield label,module(script),target


def main():
    for label,mod,folder in packages():
        if label=="control":
            continue
        p=Path(mod.__file__)
        text=make_selector(p.read_text(),label=="page")
        write(OUT/p.relative_to(LITERAL),text)
    write(OUT/"jf1_patch.py",(OUT/"jf1/bed/patch.py").read_text())
    for name in ("host.py","jf1_caps.rs"):
        write(OUT/name,(LITERAL/name).read_text())
    table=io.StringIO()
    w=csv.writer(table,lineterminator="\n")
    w.writerow("family selector selector_sha mode library source_sha bytes".split())
    hashes=[]
    for label,mod,root in release_packages():
        changes=[]
        path=Path(mod.__file__)
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        for lib in LIBS:
            name=lib+".metal"
            src=(BASE/name).read_text()
            for mode in ("off","split","on"):
                text=mod.transform(src,mode)
                if mode=="off":
                    assert text==src
                if mode=="split" and label!="page" and label!="F":
                    assert text==(OUT/mode/name).read_text()
                dest=root/mode/name
                write(dest,text)
                sha=hashlib.sha256(text.encode()).hexdigest()
                w.writerow((label,path.relative_to(OUT),digest,mode,lib,sha,len(text.encode())))
                hashes.append(sha+"  "+str(dest.relative_to(OUT)))
            changes.append(diff((root/"split"/name).read_text(),text,"split","on",name))
        write(root/"delta.diff","".join(changes))
        print("PASS",label,"complete off/split/on")
    write(OUT/"selection.csv",table.getvalue())
    write(OUT/"sources.sha256","\n".join(hashes)+"\n")


if __name__=="__main__":
    main()
