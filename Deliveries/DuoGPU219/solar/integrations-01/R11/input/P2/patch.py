"""07/P2 · R11 · stage solar219/upload.rs into an isolated working clone.

Runs unchanged from jobs/07/R11/P2, from a frozen review copy
(reviews/R11/07/input/P2) or any released copy that keeps the `<...>/P2/`
layout. It reads only its own sibling `upload.rs` (never an earlier round),
refuses symlinks and path escapes, and checks the payload's SHA-256 and
header before writing. `apply(root, *, work=None)`: `work` defaults to
D/work. Accepts an absent destination, the verbatim R1–R10 files (replaced)
or this R11 file (idempotent); anything else is drift. R11 upload.rs needs
the same-round siblings `dirty.rs` (S6 R11, prepare_local / Local::finish_exact / discard_checked), `index.rs`
(S3, Exact::begin / *_exact(exact, local, …)), `upper.rs` (S1,
build_for_strips), `lower.rs` (S2, DuskScratch), `light07.rs` (C02) and
`layout.rs` (P1) in solar219 —
installed by their own patch.py, never here. Never touches the timing tree,
the 218 source, packages or earlier drafts. No top-level side effects.
"""
from hashlib import sha256
from pathlib import Path

WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
NAME = "upload.rs"
HEADER = b"//! 07 / P2 \xc2\xb7 R11 \xc2\xb7"
# SHA-256 of the sibling upload.rs this script ships with (R11 final).
PAYLOAD_SHA = "544f6a437dcab2b547542d91f277c9b2d32450cc37cf1c1b8c8e82f9a4104d39"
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
}


def _payload() -> bytes:
    me = Path(__file__)
    if me.is_symlink():
        raise ValueError("P2: patch.py is a symlink")
    here = me.resolve(strict=True).parent
    if here.name != "P2":
        raise ValueError("P2: patch.py must sit in a P2 directory")
    src = here / NAME
    if src.is_symlink() or src.resolve(strict=True).parent != here:
        raise ValueError("P2: upload.rs is a symlink or escapes its directory")
    data = src.read_bytes()
    if sha256(data).hexdigest() != PAYLOAD_SHA:
        raise ValueError("P2: upload.rs payload hash mismatch")
    if not data.startswith(HEADER):
        raise ValueError("P2: upload.rs header is not P2 R11")
    return data


def apply(root: Path, *, work: Path = None) -> Path:
    """R9–R11 uniform assembly signature: `work` is the working-copy parent
    (default D/work); `root` must be a clone strictly below it."""
    data = _payload()
    base = WORK if work is None else Path(work)
    if base.is_symlink():
        raise ValueError("P2: work directory is a symlink")
    work = base.resolve(strict=True)
    root = Path(root).resolve(strict=True)
    if work not in root.parents:
        raise ValueError("P2: root must be a clone below the work directory")
    apple = root / "graphics/src/apple"
    if apple.is_symlink() or apple.resolve(strict=True) != apple:
        raise ValueError("P2: graphics/src/apple must be a real directory")
    anchor = "let rays = Rays::build_buffer(d, q, gate, points, total)?;"
    if (apple / "trace.rs").read_text().count(anchor) != 1:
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
            have = sha256(dst.read_bytes()).hexdigest()
            if have == PAYLOAD_SHA:
                return dst
            if have not in KNOWN:
                raise ValueError("P2: solar219/upload.rs is not R1–R11")
            replace = True
    solar.mkdir(exist_ok=True)
    if replace:
        dst.write_bytes(data)
        return dst
    with dst.open("xb") as f:
        f.write(data)
    return dst
