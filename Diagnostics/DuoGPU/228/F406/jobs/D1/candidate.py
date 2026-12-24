"""Offline Rust submission planner only. No shader edit without its host gate."""
from hashlib import sha256

F = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}

def transform(src: str, lib: str) -> str:
    if lib in F and sha256(src.encode()).hexdigest() != F[lib]:
        raise ValueError("D1 requires frozen F")
    return src
