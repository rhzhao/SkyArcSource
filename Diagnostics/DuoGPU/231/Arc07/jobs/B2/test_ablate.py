"""CPU-only source checks. Writes diffs and hashes.json next to this file."""
import difflib, hashlib, json, pathlib, re
import ablate as A
F = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F")
HERE = pathlib.Path(__file__).parent
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
FN = re.compile(r"(?m)^(?:[A-Za-z_][\w:<>, ]*?[ &*])(\w+)\(\n")

def functions(s):
    out = {}
    for m in FN.finditer(s):
        end = s.index("\n}\n", m.start()) + 3
        out.setdefault(m[1], []).append(s[m.start():end])
    return out

def callers(fs, name):
    return sorted((k, len(re.findall(rf"\b{name}\(", b.split("{", 1)[1])))
        for k, v in fs.items() for b in v if re.search(rf"\b{name}\(", b.split("{", 1)[1]))

def reach(fs, root):
    seen, todo = set(), [root]
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f)
        for b in fs[f]:
            todo += [w for w in re.findall(r"\b(\w+)\(", b.split("{", 1)[1]) if w in fs]
    return seen

def rejects(*a):
    try: A.transform(*a)
    except ValueError: return True
    return False

result = {}
src = {p.stem: p.read_bytes().decode() for p in F.glob("*.metal")}
for lib in ("daylight", "clear_dusk"):
    s = src[lib]; fs = functions(s)
    # Private chain: only facade_fs reaches the edited wall call.
    assert callers(fs, "f1_landscape") == [("facade_fs", 1)]
    assert callers(fs, "f1_forward") == [("f1_landscape", 1)]
    assert callers(fs, "wall_finish") == [("f1_forward", 1), ("landscape", 1)]
    old = reach(fs, "facade_fs")
    assert "landscape" not in old
    # No discard or depth output on the original path, so coverage is raster only.
    assert not [f for f in old for b in fs[f] if "discard_fragment" in b]
    out = re.search(r"struct facade_fsOutput \{.*?\};", s, re.S)[0]
    assert out.count("[[") == 1 and "[[color(0)]]" in out
    for arm, owner in (("FK", "facade_fs"), ("FTW", "f1_forward")):
        t = A.transform(s, lib, arm); gs = functions(t)
        assert t == A.transform(s, lib, arm) and rejects(t, lib, arm)
        x, y = s.splitlines(True), t.splitlines(True)
        d = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
        assert len(x) == len(y) and len(d) == 1
        y[d[0]] = x[d[0]]; assert "".join(y) == s                 # replay
        assert fs.keys() == gs.keys() and [k for k in fs if fs[k] != gs[k]] == [owner]
        new = reach(gs, "facade_fs")
        assert new == {"facade_fs"} if arm == "FK" else old - new == {"wall_finish"}, old - new
        assert s.split("facade_fs(\n")[1].split(") {")[0] == t.split("facade_fs(\n")[1].split(") {")[0]
        diff = "".join(difflib.unified_diff(x, t.splitlines(True), f"F/{lib}.metal", f"{arm}/{lib}.metal"))
        (HERE / f"{arm}-{lib}.diff").write_text(diff)
        result[f"{arm}/{lib}"] = dict(line=d[0] + 1, input=sha(s), output=sha(t), diff=sha(diff))
    for bad in ((s, lib, "XX"), (s + " ", lib, "FK"), (src["nocturnal"], lib, "FTW")):
        assert rejects(*bad)
for lib in ("nocturnal", "hardware", "night"):
    for arm in A.ARMS: assert A.transform(src[lib], lib, arm) == src[lib]
for arm in A.ARMS:   # specialised dusk is the same edit as daylight
    t = A.transform(src["daylight"], "daylight", arm)
    for a, b in (("g.sun.w", "0.24f"), ("g.climate.x", "0.0f"), ("g.atmosphere.x", "0.0f")): t = t.replace(a, b)
    assert t == A.transform(src["clear_dusk"], "clear_dusk", arm)
(HERE / "hashes.json").write_text(json.dumps(result, indent=1) + "\n")
print("PASS", json.dumps(result, indent=1))
