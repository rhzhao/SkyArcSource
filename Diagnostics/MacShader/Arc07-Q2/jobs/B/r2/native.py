"""AIR census and offline M5 Pro translation of F, null and R2. CPU only: it
writes files and opens no device. Size and hash are not time or register counts.
Compile and Mach-O reading code is A/r1/native.py, pinned by hash and only read."""
import sys, re, csv, json, types, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
import build as B
H = Path(__file__).resolve().parent; T = H / "tmp/native"; T.mkdir(parents=True, exist_ok=True)
A = H.parents[1] / "A/r1/native.py"; b = A.read_bytes()
assert hashlib.sha256(b).hexdigest() == "1c90d99fe92027847f38e5dbbebe6a7268f110a043cf52fc678bf85a6fe52d84"
sys.modules["gen"] = types.SimpleNamespace(F=B.F)
m = types.ModuleType("a_native"); m.__file__ = str(H / "native.py")
exec(compile(b, "a_native", "exec"), m.__dict__)
m.TMP = T; m.sh.__globals__["TMP"] = T
ARMS = {f"{l}-{k}": (d / f"{l}.metal", "facade_fs") for l in B.PIN for k, d in (("F", B.F), ("null", H / "null"), ("R2", H))}
def functions(p):
    fn, cur = {}, None
    for x in p.read_text().splitlines():
        if x.startswith("define "): cur = re.search(r'@"?([^"(]+)"?\(', x)[1]; fn[cur] = []
        if cur: fn[cur].append(re.sub(r"(![\w.]+|#\d+)", "", x))
        if x == "}": cur = None
    return fn
def sites(fn):
    seen, todo, out = set(), ["facade_fs"], {}
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f)
        for c in re.findall(r'call [^@\n]*@"?([^"(]+)"?\(', "\n".join(fn[f])):
            out[c] = out.get(c, 0) + 1
            if c in fn: todo.append(c)
    return {k: sum(v for c, v in out.items() if k in c) for k in ("land_radiance", "ground_radiance", "3fog", "tonemap", "wall_finish", "facade_glass", "intersect", "sample_texture", "fwidth", "dfdx")}
if __name__ == "__main__":
    with ThreadPoolExecutor(6) as p: rows = {r["arm"]: r for r in p.map(m.arm, ARMS.items())}
    with open(H / "native.csv", "w", newline="") as f:
        w = csv.DictWriter(f, next(iter(rows.values()))); w.writeheader(); w.writerows(rows.values())
    rep = {}
    for l in B.PIN:
        fn = {k: functions(T / f"{l}-{k}.ll") for k in ("F", "null", "R2")}; r = {k: rows[f"{l}-{k}"] for k in fn}; s = {k: sites(v) for k, v in fn.items()}
        changed = sorted(k for k in set(fn["F"]) | set(fn["R2"]) if fn["F"].get(k) != fn["R2"].get(k))
        rep[l] = dict(sites=s, changed_functions=changed, native_bytes={k: v["native_fragment_bytes"] for k, v in r.items()},
                      native_same_as_F={k: v["native_fragment"] == r["F"]["native_fragment"] for k, v in r.items()})
        assert fn["null"] == fn["F"] and rep[l]["native_same_as_F"]["null"], "null control is not neutral"
        assert len({v["native_vertex"] for v in r.values()}) == 1, "facade_vs changed"
        assert changed and all("f1_forward" in k or "f1_landscape" in k for k in changed), changed
        assert all(s["F"][k] == s["R2"][k] for k in ("wall_finish", "facade_glass", "intersect", "fwidth", "dfdx")), s
        light, air = (s["R2"][k] - s["F"][k] for k in ("ground_radiance", "3fog"))
        rep[l]["verdict"] = ("compiler already gave the same machine code: stop R2" if rep[l]["native_same_as_F"]["R2"] else
                             f"machine code differs. AIR call sites: light {light:+d}, fog {air:+d} (expected -1, -1). Not a speed result")
    (H / "native.json").write_text(json.dumps(rep, indent=1) + "\n"); print(json.dumps(rep, indent=1)); print("PASS")
