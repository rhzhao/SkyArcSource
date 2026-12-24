"""B/r3: the only intended entry for Wc and Wcn. Both are sealed.

config(tag, period, binary)  same call shape as extra.config, for before a run
replay(exe_sha, log)         for the review of a finished run; returns route.csv

A host is judged by its bytes. Its name only locates the file, and a source tree
beside it proves nothing. Every failure raises Refused. Standard library only;
nothing is written. B/r2 and every existing tool stay unchanged, so this protects
only callers that use it. See extra.patch, inspect3.patch and host.patch.
"""
from pathlib import Path
import hashlib, re

M = Path(__file__).resolve().parents[3]
B = M / 'jobs/B'
R1 = 'e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00'  # withdrawn selector
R2 = '95dcbb330282d99a22b4ebd5bd7fdfd39414ba5518388ef1796ad502019cc36b'
TABLE = '4a568de31e906ae0149d5b4a4ebf2b93c18f55e17832b30103b66f0d97fcad9d'  # r2/route.csv
LIBRARY = {
    ('Wc', 0): ('daylight.metal', '211a44dd4a86badbc56ce8f3e0c7c68faaa950ad944e8505bd99fad50706796d'),
    ('Wc', 1): ('clear_dusk.metal', 'd5c004702f1dd40a090e0d0391f7f1ad3fb7044d2bcb5f94a83f4025d8d4706e'),
    ('Wcn', 0): ('null/daylight.metal', '3f2005fa8e85fecaecd2b1b9577764458c8162b852639dc99c33cedb2ee13c0b'),
    ('Wcn', 1): ('null/clear_dusk.metal', 'd409d7e03be4e24f8217a0c51e2535d4688b03dc6cf1f322f5d91d6e4ea99324'),
}
# Hosts known to hold no R2 selector. Refused even if someone lists them below.
WITHDRAWN = {
    'f782f654aff07a0ebde3122e897875c99bb7c02ab9c566447ccbb0e6795e5a48': 'native01, no R2 selector',
    '2e54142500a8d6f41b58e5fcf3888a7ba741d6a71ecfda6753b73e609fb1b61d': 'native03, R1 selector',
}
# SHA-256 of reviewed executables. Empty means sealed. Adding one is a review decision.
ACCEPTED = frozenset()

# The material bytes that r2/route.rs understands. A new material is unknown until reviewed.
KEYS = (1 << 68) - 1
WALL = sum(1 << k for k in [*range(38, 46), 64])


class Refused(Exception): pass


def digest(data): return hashlib.sha256(data).hexdigest()


def pinned(path, want):
    data = path.read_bytes()
    if digest(data) != want: raise Refused(f'{path}: content changed, expected {want}')
    return data


def takes(mask, allow, some=0):
    """The mask test of route_mac in the host. Unknown keys mean F."""
    return mask > 0 and mask & ~allow == 0 and (some == 0 or mask & some != 0)


def known(sha, accepted):
    if not accepted: raise Refused('Wc and Wcn are sealed: no host is accepted')
    if sha in WITHDRAWN: raise Refused(f'withdrawn host: {WITHDRAWN[sha]}')
    if sha not in accepted: raise Refused(f'host {sha} is not accepted')


def admit(exe, accepted):
    """Before a run: this exact file is accepted and embeds the R2 selector text only."""
    if not accepted: raise Refused('Wc and Wcn are sealed: no host is accepted')
    if not exe.is_file(): raise Refused(f'{exe}: no such host')
    data = exe.read_bytes()
    known(digest(data), accepted)
    old, new = (pinned(B / r / 'route.rs', h) in data for r, h in (('r1', R1), ('r2', R2)))
    if old: raise Refused('the host embeds the withdrawn R1 selector')
    if not new: raise Refused('the host does not prove which selector it holds (see host.patch)')


def settings(tag, period):
    if type(period) is not int or period not in (0, 1): raise Refused(f'unknown period {period!r}')
    if tag not in ('Wc', 'Wcn'): raise Refused(f'unknown tag {tag!r}: only Wc and Wcn enter here')
    name, want = LIBRARY[tag, period]
    pinned(B / 'r2' / name, want)
    return dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(B / 'r2' / name), MAC_DIGEST=want,
                MAC_ENTRY='facade_fs', MAC_FUNC='none', MAC_RULE='cleanfb', MAC_ALLOW=f'{KEYS:x}', MAC_ANY='0',
                MAC_SELECTOR=R2)


def config(tag, period, binary):
    out = settings(tag, period)
    if not isinstance(binary, str) or not re.fullmatch('[A-Za-z0-9_-]+', binary): raise Refused(f'bad host {binary!r}')
    admit(M / 'archive' / binary, ACCEPTED)
    return out


def logged(log):
    """The selector the process itself reported. Repeats must agree."""
    seen = set(re.findall(r'MAC_SELECTOR,(\S*)', log))
    if seen != {R2}: raise Refused(f'selector in the log is {sorted(seen) or "missing"}, expected {R2}')


def replay(exe_sha, log, accepted=None):
    """After a run: accepted executable, R2 selector in its own log, unchanged page table."""
    known(exe_sha, ACCEPTED if accepted is None else accepted)
    logged(log)
    pinned(B / 'r2/route.csv', TABLE)
    return B / 'r2/route.csv'
