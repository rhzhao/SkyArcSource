"""07/P2 · R30 · stage solar219/upload.rs into an isolated private clone.

`apply(root, *, work=None, src=None, d=None)` — the R12 uniform owner call
(M2 passes all three by name). No absolute path is baked in:

* d    frozen D. Given: must carry a real `baseline/218.sha256`. Missing:
       the first ancestor of this script that carries one; none → refuse.
* src  root of this round's input (NOT an author directory); the payload is
       `src/P2/upload.rs`. Missing: this script's own sibling `upload.rs`.
       Either way it must lie inside d, be no link, match PAYLOAD_SHA and
       start with the R30 header.
* work d/work or a directory below it (default d/work), no link.
* root a private clone strictly below work; never d/work/app (the shared
       app tree), never d/packages or d/baseline, no link anywhere.

The host anchor (final city AS input in trace.rs) must occur exactly once;
it does in both frozen targets (218 trace.rs b372c98b…, dev221c a086da59…).
P2 writes only `graphics/src/apple/solar219/upload.rs`; host hooks belong
to M2. Accepts an absent destination, the verbatim R1–R29 files (replaced)
or this R30 file (idempotent); anything else is drift. Every check happens
before the first write. Same-round siblings (S6 dirty.rs, S3 index.rs, S1
upper.rs, S2 lower.rs, C02 light07.rs, P1 layout.rs) are installed by their
own patch.py, never here. No top-level side effects, no imports of peers.
"""
import os
from hashlib import sha256
from pathlib import Path

ROLE = "P2"
NAME = "upload.rs"
HEADER = b"//! 07 / P2 \xc2\xb7 R30 \xc2\xb7"
# SHA-256 of the upload.rs this script ships with (R30 final).
PAYLOAD_SHA = "458212df51f62af0ca28d5e7a42ff3340c3805bcf30ff9fe15e7059090b52962"
# Destination files this script may replace (earlier P2 rounds, verbatim).
KNOWN = {
    "cb35ce4b1247adc171a83efe00b4e155a28f03caafe6eab20fb909061cb99b82",  # R1
    "6c2acacb82c4e7ff40f8fa8990e2ecb1766aada8bc591c94ec2f690297ff41e2",  # R2.1
    "f1cdb5aa9bf59e1596a902dce52933dafd728b2b36251d942d87a5fca2ea6db1",  # R3
    "9f24a2e711dd491027d728346112d7f2dd9e6b5232be8c91633ba5903c2079a6",  # R4
    "88d34b97d6ffe5b7632e964921f4a66e64a8d93c1639bbb4c46f12eed933e443",  # R5
    "f31478bcc9aa4c9e34f4cd9a8324559344777d9c19a1cdd58b25420308a8c9f8",  # R6
    "6c81c4a084e778031fb437130ec2a86baa799f0672e494bccbd58a111527bf26",  # R7
    "0fc3e92645e60e4f9dd0b8e0b8d33159173211232283364a5f0776bd2ae69f22",  # R8
    "408338536fea75558babd97eb67d840c10f1ab0c5e1f09de72549ad99cb1581a",  # R9
    "87e5d41f00befc0b1db549bf6c5698c301cbb7454737b95898532348ae07f831",  # R10
    "544f6a437dcab2b547542d91f277c9b2d32450cc37cf1c1b8c8e82f9a4104d39",  # R11
    "59f731e0d41d4893b90287fc8977a60fcba0cdf36a027966f8d30eb04083417b",  # R12
    "d50bfe85f4f220af9e11536e0f661f2ebd6e17ca72a0cddbe40972ee7b57e7a4",  # R13
    "50ca389185575b7002d4f5b63eece1728ca553a4c4f8d40e2609bb970b9c68cd",  # R14
    "f94371560f415ecf7acb5c21aad9f7aee4e14fede26f728657a788f8d5ca4b7c",  # R15
    "10c21506c44656dcf8f0dac33c2c6a82249ad53dd7c5caa4f0f2506928d2be8e",  # R16
    "fdb1df5cb8a91ce192401051e6404a595324e95dbcc67552236fe050b04451f7",  # R17
    "b44722df72c8aca139be0c093d2e453f078f8ace134323df494a95dbb6998060",  # R18
    "df94b856c06d0076e790183518a16892717bad46b2798741428850c420a07439",  # R19
    "fc69ebf0d25dfe1a48e0c9b050b1c4493681055e7d58df1287f58910f32efd94",  # R20
    "58665aa18723444557e6d5f3a297f2ac628aec09838868370f1a5f81543955f9",  # R21
    "90aa0bf5cecbbf334a5b8ac303cc5da28198c3bfd56383c5a0042fd0b0760b68",  # R22
    "d700b470fa711255acfe811e6af54b139e8dd37ec91e73c391dcd3bac18f4837",  # R23
    "7e353aa65c7dcccd14057e69bdbbe8c0d3aea0dfd2916971588b070ccf05a9d5",  # R24
    "da47ab771f647b922f0233e6a1c00e1369d6dd88d2c0d0af87f26cc2f85614a0",  # R25
    "6b0d1ab1f15db7975c5c1256c427eb8df630b8a85352361e30d0fce4ec19da6c",  # R26
    "86991cd4449b9dd7fd8c3dcbe3d2235446981fad6d96890a5f1304abc6f9e8f0",  # R27
    "4b65d3100539a6ba7095ce6124df28fb3d8650248599f35584a8cc0165f66408",  # R28
    "8068e8113f1cdb7f0c47669ce52e66497d868afbe78f2fdfb050b0927fb1b8b0",  # R29
}
ANCHOR = "let rays = Rays::build_buffer(d, q, gate, points, total)?;"
MANIFEST = ("baseline", "218.sha256")


def _no_links(p, what) -> Path:
    """Absolute, existing, and no symlink on any component (a resolved path
    that differs from the textual absolute path means a link or a jump)."""
    a = Path(os.path.abspath(os.fspath(p)))
    r = a.resolve(strict=True)
    if a != r:
        raise ValueError(f"P2: {what} goes through a link or jump: {a}")
    return r


def _frozen(p: Path) -> bool:
    base = p / MANIFEST[0]
    m = base / MANIFEST[1]
    return (base.is_dir() and not base.is_symlink()
            and m.is_file() and not m.is_symlink())


def _find_d(d) -> Path:
    if d is not None:
        r = _no_links(d, "d")
        if not _frozen(r):
            raise ValueError("P2: d carries no frozen baseline/218.sha256")
        return r
    me = _no_links(__file__, "patch.py")
    for a in me.parents:
        if _frozen(a):
            return a
    raise ValueError("P2: no d given and no ancestor carries baseline/218.sha256")


def _payload(d: Path, src) -> bytes:
    if src is None:
        here = _no_links(__file__, "patch.py").parent
        if here.name != ROLE:
            raise ValueError("P2: patch.py must sit in a P2 directory")
        path = here / NAME
    else:
        path = _no_links(src, "src") / ROLE / NAME
    path = _no_links(path, "payload")
    if d not in path.parents:
        raise ValueError("P2: payload lies outside d")
    data = path.read_bytes()
    if sha256(data).hexdigest() != PAYLOAD_SHA:
        raise ValueError("P2: upload.rs payload hash mismatch")
    if not data.startswith(HEADER):
        raise ValueError("P2: upload.rs header is not P2 R30")
    return data


def _work(d: Path, work) -> Path:
    home = _no_links(d / "work", "d/work")
    w = home if work is None else _no_links(work, "work")
    if w != home and home not in w.parents:
        raise ValueError("P2: work must be d/work or below it")
    return w


def _root(d: Path, w: Path, root) -> Path:
    r = _no_links(root, "root")
    if w not in r.parents:
        raise ValueError("P2: root must be a private clone strictly below work")
    home = (d / "work").resolve(strict=True)
    if r.relative_to(home).parts[0] == "app":
        raise ValueError("P2: d/work/app is the shared app tree, never a target")
    for bad in ("packages", "baseline"):
        b = d / bad
        if r == b or b in r.parents:
            raise ValueError(f"P2: d/{bad} is never a target")
    return r


def apply(root, *, work=None, src=None, d=None) -> Path:
    """R12 uniform owner call; returns the written (or already equal) file."""
    d = _find_d(d)
    data = _payload(d, src)
    w = _work(d, work)
    root = _root(d, w, root)
    apple = _no_links(root / "graphics/src/apple", "graphics/src/apple")
    if not apple.is_dir():
        raise ValueError("P2: graphics/src/apple must be a real directory")
    trace = _no_links(apple / "trace.rs", "trace.rs")
    if trace.read_text().count(ANCHOR) != 1:
        raise ValueError("P2: final city AS input anchor drifted")
    solar = apple / "solar219"
    dst = solar / NAME
    # Every check happens before the first write (P1 R4 §6 rule).
    if solar.is_symlink() or (solar.exists() and not solar.is_dir()):
        raise ValueError("P2: solar219 is a symlink or not a directory")
    replace = False
    if solar.exists():
        if solar.resolve(strict=True).parent != apple:
            raise ValueError("P2: solar219 escapes graphics/src/apple")
        if dst.is_symlink():
            raise ValueError("P2: solar219/upload.rs is a symlink")
        if dst.exists():
            # R19: refuse a hard-linked destination before any read or write
            # (writing through it would change another tree's copy).
            if dst.stat().st_nlink != 1:
                raise ValueError("P2: solar219/upload.rs is a hard-linked copy")
            have = sha256(dst.read_bytes()).hexdigest()
            if have == PAYLOAD_SHA:
                return dst
            if have not in KNOWN:
                raise ValueError("P2: solar219/upload.rs is not R1–R30")
            replace = True
    solar.mkdir(exist_ok=True)
    if replace:
        dst.write_bytes(data)
        return dst
    with dst.open("xb") as f:
        f.write(data)
    return dst
