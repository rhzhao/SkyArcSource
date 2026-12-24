import json, sys
case, path = sys.argv[1], sys.argv[2]
lines = open(path).read().splitlines()
pref = {"DYN219 ": 0, "PUB219 ": 0}; bad = []
for l in lines:
    for p in pref:
        if l.startswith(p):
            pref[p] += 1
            try: json.loads(l[len(p):])
            except Exception as e: bad.append((l[:80], str(e)))
other = [l for l in lines if not any(l.startswith(p) for p in pref) and l not in ("RUN DONE", "OFF")]
kinds = sorted({json.loads(l[7:]).get("kind") or json.loads(l[7:]).get("event") for l in lines if l[:7] in pref})
print(f"{case:55s} DYN219={pref['DYN219 ']:3d} PUB219={pref['PUB219 ']:3d} badjson={len(bad)} stray={len(other)} {'RUN' if 'RUN DONE' in lines else 'OFF' if 'OFF' in lines else '??'} {kinds[:14]}")
if bad or other: print("   ", bad[:2], other[:3]); sys.exit(1)

# C01 comparator contract on the PUB219 stream
import importlib.util, pathlib
pub = [l for l in lines if l.startswith("PUB219 ")]
if pub:
    rows = [json.loads(l[7:]) for l in pub]
    assert [r["seq"] for r in rows] == list(range(len(rows))), "seq not contiguous"
    assert rows[-1]["kind"] == "end" and sum(r["kind"] == "end" for r in rows) == 1, "end not single/last"
    spec = importlib.util.spec_from_file_location("cmp", sys.argv[3]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.load("\n".join(lines), case)
    print("    compare219.load accepted the log")
