"""Reference seal v2 from meta_json (stdin lines starting with {"schema":1,"requested")."""
import json, sys
def fnv(h, s):
    for b in s.encode() + b"\xff":
        h ^= b; h = (h * 0x100000001b3) & 0xffffffffffffffff
    return h
for line in sys.stdin:
    if not line.startswith('{"schema":1,"requested"'): continue
    m = json.loads(line); h = 0xcbf29ce484222325
    h = fnv(h, m["requested"]); h = fnv(h, m["actual"])
    for name in ["apple","hardware","daylight","clear_dusk","nocturnal","night"]:
        L = m["libs"][name]; h = fnv(h, L["origin"]); h = fnv(h, L["sha256"]); h = fnv(h, L["note"])
    h = fnv(h, m["resources"])
    if m["content"]: h = fnv(h, m["content"])
    assert m["seal_version"] == 2 and f"{h:016x}" == m["seal"], (f"{h:016x}", m["seal"])
    print("  seal v2 reference ok", m["seal"], "content" if m["content"] else "no-content")
