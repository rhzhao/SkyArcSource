"""Materialize independent, pure selectors. No work-tree or device access."""
import difflib
import hashlib
import importlib.util
import inspect
from pathlib import Path
import sys
import edits

ROOT = Path(__file__).resolve().parent
D = ROOT.parents[3]
LITERAL = ROOT / "literal"
BASE = D / "baseline/A1"
R2 = D / "jobs/F1/R2/F1"
KEYS = ("bed","wall","paving","contact","corner")
LIBS = ("hardware","daylight","clear_dusk","nocturnal","night")


def selector(key):
    src = (LITERAL / "patch.py").read_text()
    head = src[:src.index("def _project(")].replace("facade-only projection", "JF1-R2-02 " + key)
    tail = src[src.index("def transform("):]
    tail = tail.replace("project its only reachable geometry arm", "apply the isolated " + key + " edit")
    tail = tail.replace('    if mode == "on":\n        common = _project(common)\n    functions = _RESULT + forward',
                        '    helper = ""\n    if mode == "on":\n'
                        '        helper, forward, common = _'+key+'(src, forward, common)\n'
                        '        helper += "\\n\\n"\n    functions = _RESULT + helper + forward')
    tail = tail.replace('"R3 part "', '"R3 JF1-02 '+key+' "')
    assert "_project(" not in tail and key in tail
    functions = [edits._guard] if key in ("wall","paving") else []
    functions.append(getattr(edits,"_"+key))
    return head + "".join(inspect.getsource(f)+"\n\n" for f in functions) + tail


def module(path):
    spec = importlib.util.spec_from_file_location("standalone", path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def packages():
    yield "F", module(LITERAL/"patch.py"), LITERAL
    yield "control", module(LITERAL/"control/patch.py"), LITERAL/"control"
    yield "page", module(LITERAL/"page_patch.py"), LITERAL/"page"
    for key in KEYS:
        target = LITERAL/"jf1"/key
        yield key, module(target/"patch.py"), target


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data.encode(), str(path)
    else:
        with path.open("x") as f:
            f.write(data)


def diff(before, after, folder, mode, name):
    return "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                    "a/"+folder+"/"+name, "b/"+mode+"/"+name, n=3))


def main():
    for key in KEYS:
        write(LITERAL/"jf1"/key/"patch.py", selector(key))
    write(LITERAL/"jf1_patch.py",selector("bed"))
    manifest = []
    for label, mod, root in packages():
        changes = []
        for lib in LIBS:
            name = lib + ".metal"
            src = (BASE/name).read_text()
            data = {}
            for mode in ("off","split","on"):
                value = mod.transform(src,mode)
                data[mode] = value
                if mode == "off":
                    assert value == src
                if label == "control" or (mode=="split" and label!="page"):
                    assert value == (R2/mode/name).read_text()
                if mode=="on":
                    assert value == mod.transform(src) != data["split"]
                dest = root/mode/name
                write(dest,value)
                manifest.append(hashlib.sha256(value.encode()).hexdigest()+"  "+str(dest.relative_to(LITERAL)))
            changes.append(diff(data["split"],data["on"],"split","on",name))
        write(root/"delta.diff","".join(changes))
        for lib in reversed(LIBS):
            name = lib + ".metal"
            src = (BASE/name).read_text()
            for mode in ("on","split","off"):
                assert mod.transform(src,mode) == (root/mode/name).read_text()
        print(label,"PASS five off/split/on and reverse replay")
    write(LITERAL/"sources.sha256","\n".join(manifest)+"\n")


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:]:
        raise SystemExit("python3 -B assemble.py")
    main()
