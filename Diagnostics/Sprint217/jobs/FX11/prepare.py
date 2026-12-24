"""Generate Rust CPU test sources from the exact private patch and stock fixtures."""
import csv
import difflib
import json
from pathlib import Path
from hashlib import sha256
import patch

HERE = Path(__file__).resolve().parent
STOCK = patch.D / "stock"
SRC = STOCK / "lab"
COPY = HERE / "copy"
hashes = {}

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def checked(name, fingerprint):
    p = SRC / name
    assert digest(p) == fingerprint, name
    hashes[name] = fingerprint
    return p.read_text()

def generate(filename, text):
    p = HERE / filename
    p.write_text(text)
    hashes[filename] = digest(p)

def read(fname):
    p = STOCK / fname
    hashes[fname] = digest(p)
    with p.open() as f:
        return list(csv.DictReader(f))

def check_sources():
    original = {}
    for name, fingerprint in patch.BASE.items():
        original[name] = checked(name, fingerprint)
        p = COPY / name
        p.parent.mkdir(parents=True, exist_ok=True)
        assert not p.is_symlink() and p.resolve() == p and (not p.exists() or p.stat().st_nlink == 1)
        p.write_text(original[name])
    hashes["changed"] = {**patch.apply(COPY), **patch.apply_harness(COPY)}
    rejected = []
    for root, apply in [(SRC,patch.apply), (COPY,patch.apply), (COPY,patch.apply_harness)]:
        try:
            apply(root)
        except ValueError as e:
            rejected.append(str(e))
        else:
            raise AssertionError(root)
    print("rejected protected and duplicate patches", rejected)
    changes = ""
    for name, before in original.items():
        after = (COPY/name).read_text()
        changes += "".join(difflib.unified_diff(
            before.splitlines(True),after.splitlines(True),fromfile="lab/"+name,tofile="copy/"+name))
        if name == patch.SCENE:
            anchor = "pub(super) mod sea_proof {"
            for filename, data in [("before.rs",before),("after.rs",after)]:
                assert data.count(anchor) == 1
                generate(filename,data[data.index(anchor):])
            for anchor in ["        fn cell(&self,", "        fn proved(&self,"]:
                assert before[before.index(anchor):] == after[after.index(anchor):]
            head = "        pub(crate) fn hidden(&self,"
            assert before[before.index("pub(super) mod sea_proof"):before.index(head)] == after[
                after.index("pub(super) mod sea_proof"):after.index(head)]
            assert after.count("self.relief.hidden_mode(self.fx11, v.vp, eye, absolute, cutoff)") == 1
            assert after.count("self.nora_dark { self.sea_hidden = true; }") == 1
        else:
            assert after.count("scene.fx11=fx11[usize::from(arm=='B')];") == 1
            line = next(x for x in after.splitlines() if 'writeln!(raw,"{id:' in x)
            assert line.split('"')[1].count(",") == 18
    generate("candidate.diff",changes)
    route = checked("graphics/src/apple/route.rs","f2113093268d3284f35eac6fdb260ff97ca33cd7120797907987bd63936527a3")
    nora = checked("graphics/src/apple/route/nora.rs","4d89f16a4a1a1ba93cc52c95e61ebf5ff981c0d90458a77728bbc0f2d0bb601e")
    checked("bench/render025/nora.rs","4962fc9c7d7c061075ea9600da300dd00e008e85563c383bf5bdad0a3dffda44")
    # Preserve the actual projection, flight path and pitch, without compiling a Session or UI.
    generate("route.rs",patch.once(route.split("/// Shared by the physical device")[0],
        '#[cfg(feature = "apple-native")]\n#[path = "route/nora.rs"]', '#[path = "nora.rs"]'))
    generate("nora.rs",patch.once(nora.split("pub fn fly(")[0], "use crate::session::Session;\n",""))

def check_inputs():
    keys = "frame id t x y z cx cy cz quality period proof skip planar".split()
    def positions(run):
        rows = read(f"nora/B-1-1-stages-flight{run}/raw.csv")
        assert len(rows) == 690
        for idx, r in enumerate(rows):
            assert int(r["serial"]) == idx + 1 and int(r["frame"]) == idx - 60
            assert (r["quality"],r["period"],r["proof"]) == ("1","1","1")
            assert int(r["skip"]) + int(r["planar"]) == 1
        return [[r[k] for k in keys] for r in rows]
    first = positions(1)
    assert first == positions(2) == positions(3)
    generate("input_nora.csv",",".join(keys)+"\n"+"".join(",".join(r)+"\n" for r in first))
    print("Nora q1 dusk triple agreement",len(first),"skips",sum(int(r[-2]) for r in first))
    rows = read("run/SEA-time-2-split/raw.csv")
    fixed = {}
    for r in rows:
        if r["sea"] != "1":
            continue
        assert (r["quality"],r["vis"],r["weather"],r["lib"]) == ("2","0","0","hardware")
        key = (int(r["id"]),int(r["ms"]))
        fixed.setdefault(key,[]).append(int(r["skip"]))
    assert set(i for i,_ in fixed)=={9,10,20,21,23,24,27,28}
    assert all(len(r)==64 and len(set(r))==1 for r in fixed.values())
    print("SEA-only q2",[(k,v[0]) for k,v in sorted(fixed.items())])
    generate("input_fixed.csv","id,ms,skip\n"+"".join(
        f"{i},{ms},{r[0]}\n" for (i,ms),r in sorted(fixed.items())))

if __name__ == "__main__":
    check_sources()
    check_inputs()
    for path in ("patch.py","prepare.py","bench.rs","build.sh"):
        if (HERE/path).is_file():
            hashes[path]=digest(HERE/path)
    (HERE/"hashes.json").write_text(json.dumps(hashes,sort_keys=True,indent=2)+"\n")
