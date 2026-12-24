"""Conservative source callers of functions touched by each independent variant."""
import csv, re
from audit import HERE, NAMES, ORIG, split_functions

def graph(src):
    functions = split_functions(src)
    entries = {k for k,(sig,_) in functions.items() if sig.startswith(("vertex ","fragment ","kernel "))}
    assert len(entries)==53
    graph = {k:set() for k in functions}
    for fn, (sig,body) in functions.items():
        text = re.sub(r"/\*.*?\*/|//[^\n]*","",body,flags=re.S)
        for callee in re.findall(r"\b(\w+)\s*\(",text):
            if callee in graph:
                graph[callee].add(fn)
    return graph, entries

def search(g,starts,ends):
    seen = {s:(s,) for s in sorted(starts)}
    q = list(seen)
    for s in q:
        for caller in sorted(g[s]):
            if caller not in seen:
                seen[caller]=(caller,)+seen[s]
                q.append(caller)
    return {e:" / ".join(seen[e]) for e in sorted(ends.intersection(seen))}

graphs = {k:graph(src) for k,src in ORIG.items()}
with (HERE / "audit.csv").open() as inp, (HERE / "reach.csv").open("w") as out:
    writer = csv.writer(out)
    writer.writerow(("seat","request","program","entry","shortest_B_source_path"))
    for row in csv.DictReader(inp):
        assert row["status"]=="PASS"
        g, entries = graphs[row["program"]]
        touched = set(row["changed_functions"].split()).intersection(g)
        paths = search(g, touched, entries)
        assert paths
        for name,path in paths.items():
            writer.writerow((row["seat"],row["request"],row["program"],name,path))
        if row["program"]=="hardware" and row["request"]=="default":
            print(row["seat"],len(paths),", ".join(paths))
