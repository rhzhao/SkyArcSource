"""Only execute the final frozen M1 bytes, never a cached or search-path grade module."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType

FINAL = "1168d5df74fb7b4b1ecd28d2d138b591966a2de5e89c16950fc872ce0fb58146"
LOCAL = Path(__file__).resolve().with_name("grade.py")


def verified(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or linked grade.py")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != FINAL:
        raise ValueError("grade.py is not the frozen M1 final")
    return raw


def load(path):
    module = ModuleType("frozen_m1_grade")
    exec(verified(path), module.__dict__)
    return module


_shared = load(LOCAL)
LIBS = _shared.LIBS
A1_NIGHT = _shared.A1_NIGHT
A1_HARDWARE = _shared.A1_HARDWARE


def receipt_grade(record):
    verified(LOCAL)
    level,reasons=_shared.receipt_grade(record)
    if level=="准入":
        return "受限准入",["M5 lacks external registration and command binding"]
    return level,reasons


def lowest(grades):
    verified(LOCAL)
    level,reasons=_shared.lowest(grades)
    return ("受限准入",["external evidence absent"]) if level=="准入" else (level,reasons)
