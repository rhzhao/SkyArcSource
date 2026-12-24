"""M1 flight table. A route expectation alone cannot establish a comparable recording."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType

PIN="b3627508d70486357cf721e62d70124dfa0284bc837cf12a5fe64a9d657e1fe0"


def load(path):
    raw=path.read_bytes()
    if path.is_symlink() or sha256(raw).hexdigest()!=PIN:
        raise ValueError("M1 selection table mismatch")
    module=ModuleType("m1_libtable")
    exec(raw,module.__dict__)
    return module


table=load(Path(__file__).resolve().with_name("libtable.py"))


def loaded(lab):
    libs=lab.get("libs") if type(lab) is dict else None
    row=libs.get("nocturnal") if type(libs) is dict else None
    value=row.get("loaded") if type(row) is dict else None
    if value is not None and type(value) is not bool:
        raise ValueError("invalid nocturnal loaded flag")
    return value


def expected(period,quality,weather,nocturnal_loaded):
    if nocturnal_loaded is not None and type(nocturnal_loaded) is not bool:
        return set(), "invalid nocturnal loaded flag"
    if type(weather) is not int or weather not in (0,1,2):
        return set(), "missing or invalid weather"
    return table.expected(period,quality,weather,nocturnal_loaded)


def library_for(period,quality,weather,nocturnal_loaded=None,*,route=None):
    choices,why=expected(period,quality,weather,nocturnal_loaded)
    if len(choices)!=1:
        raise ValueError("missing selection evidence: "+why)
    if route is not None:
        if (type(route) is not dict or route.get("mixed_night") is not False
                or route.get("map") is not False or route.get("preview") is not False
                or route.get("eligible",True) is not True):
            raise ValueError("unsupported mixed, preview or ineligible route")
    return next(iter(choices))
