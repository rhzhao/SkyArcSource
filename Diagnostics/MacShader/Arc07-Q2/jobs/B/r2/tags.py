"""Host settings for tools/run.py. config() has the same call shape as its
fallback extra.config(tag, period, binary). No page id, place, camera or time.
W1  R2 on every facade page        W0  null control, same route
Wm  R2 where a wall was uploaded   Wn  null control, same route
Wb  R2 with the material set of Bm Wbn null control, same route
Wc  R2 chosen by route.rs          Wcn null control, same route (rebuilt host)"""
import hashlib
from pathlib import Path
H = Path(__file__).resolve().parent
bits = lambda ks: sum(1 << k for k in ks)
ALL, WALL = (1 << 128) - 1, bits([*range(38, 46), 64])
B_SET = bits([0, 32, 33, 37, 40, 43, 44, 47, 48])          # tools/run.py b1
ROUTE = {"W1": ("set", ALL, 0), "Wm": ("set", ALL, WALL), "Wb": ("set", B_SET, 1 << 37), "Wc": ("cleanfb", ALL, 0)}
NULL = {"W0": "W1", "Wn": "Wm", "Wbn": "Wb", "Wcn": "Wc"}
def config(tag, period, binary):
    rule, allow, some = ROUTE[NULL.get(tag, tag)]
    if rule == "cleanfb": assert binary not in ("native01", "native02"), "Wc needs a host built with this route.rs"
    p = (H / "null" if tag in NULL else H) / (["daylight", "clear_dusk"][period] + ".metal")
    return dict(SKYARC_LAB_GATE="P1B", SKYARC_CONTROL="ALT", MAC_SOURCE=str(p), MAC_DIGEST=hashlib.sha256(p.read_bytes()).hexdigest(),
                MAC_ENTRY="facade_fs", MAC_FUNC="none", MAC_RULE=rule, MAC_ALLOW=f"{allow:x}", MAC_ANY=f"{some:x}")
