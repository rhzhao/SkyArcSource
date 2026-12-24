"""Compare two generated MSL libraries function by function. Naga makes every
identifier globally unique with _N suffixes, so a new local name renumbers
unrelated functions. Strip those suffixes before comparing."""
import re, sys
HEAD = re.compile(r'^(?:__attribute__\(\(noinline\)\) )?(?:[\w:]+(?:<[^>]*>)?\s+)+(\w+)\($', re.M)
def split(t):
    t = re.sub(r'\b([A-Za-z]\w*?)_\d+_?\b', r'\1', t)
    heads = list(HEAD.finditer(t)); out = {}
    for k, m in enumerate(heads):
        end = heads[k+1].start() if k+1 < len(heads) else len(t)
        out[m.group(1)] = t[m.start():end]
    return out
for name in sys.argv[3:]:
    a = split(open(f"{sys.argv[1]}/{name}.metal").read()); b = split(open(f"{sys.argv[2]}/{name}.metal").read())
    changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    print(f"{name}: {len(a)} -> {len(b)} functions; changed after suffix normalisation: {', '.join(changed)}")
