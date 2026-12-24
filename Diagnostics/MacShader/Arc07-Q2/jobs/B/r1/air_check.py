"""Static AIR census of facade_fs. Needs tmp/air/*.ll from compile.sh. Call sites
are not per-pixel executions, and AIR is not the final GPU instruction stream."""
import re, json, hashlib
from pathlib import Path
H = Path(__file__).resolve().parent; out = {}
def load(p):
    fn = {}; cur = None
    for x in p.read_text().splitlines():
        if x.startswith("define "): cur = re.search(r'@"?([^"(]+)"?\(', x).group(1); fn[cur] = [x]
        elif cur: fn[cur].append(x)
        if x == "}": cur = None
    return fn
def norm(b): return re.sub(r"(![\w.]+|#\d+)", "", "\n".join(b))
for lib in ("daylight", "clear_dusk"):
    fs = {k: load(H / f"tmp/air/{lib}-{k}.ll") for k in ("F", "FB", "null")}
    r = {}
    for k, fn in fs.items():
        seen, todo, calls = set(), ["facade_fs"], {}
        while todo:
            f = todo.pop()
            if f in seen: continue
            seen.add(f)
            for x in fn[f]:
                for c in re.findall(r'call [^@\n]*@"?([^"(]+)"?\(', x):
                    calls[c] = calls.get(c, 0) + 1
                    if c in fn: todo.append(c)
        own = lambda t: sum(v for c, v in calls.items() if t in c)
        r[k] = dict(functions=len(seen), instructions=sum(1 for f in seen for x in fn[f] if x.startswith("  ")),
                    entry_and_forward={f[:60]: sum(x.startswith("  ") for x in fn[f]) for f in seen if f == "facade_fs" or "f1_" in f},
                    sites={t: own(t) for t in ("facade_glass", "kovik_surface", "land_radiance", "ground_radiance", "3fog", "tonemap", "intersect", "sample_texture", "fwidth", "dfdx")})
    r["vertex_same"] = norm(fs["F"]["facade_vs"]) == norm(fs["FB"]["facade_vs"])
    r["clip_same"] = norm(fs["F"]["facade_clip_fs"]) == norm(fs["FB"]["facade_clip_fs"])
    r["null_all_same"] = {k: norm(v) for k, v in fs["F"].items()} == {k: norm(v) for k, v in fs["null"].items()}
    r["changed_functions"] = sorted(k for k in set(fs["F"]) | set(fs["FB"]) if norm(fs["F"].get(k, [])) != norm(fs["FB"].get(k, [])))
    out[lib] = r
(H / "air_check.json").write_text(json.dumps(out, indent=1) + "\n"); print(json.dumps(out, indent=1))
