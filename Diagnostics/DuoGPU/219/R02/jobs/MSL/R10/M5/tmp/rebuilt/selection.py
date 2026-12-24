"""M1 flight table. A route expectation alone cannot establish a comparable recording."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType

LEGACY_PIN="b3627508d70486357cf721e62d70124dfa0284bc837cf12a5fe64a9d657e1fe0"


PIN="054090a79303d2eff92932a2e35f4e89eba6ed40f8a037fec3011df46f7b8142"
R8_PIN="7f514bbebf0b6d6c10f184c4241a44d7f8aa07a0dbd497da45d723d32c93e802"

def load(path):
    raw=path.read_bytes()
    pins={"libtable.py":LEGACY_PIN,"libtable2.py":R8_PIN,"libtable3.py":PIN}
    if path.is_symlink() or sha256(raw).hexdigest()!=pins.get(path.name):
        raise ValueError("M1 selection table mismatch")
    module=ModuleType("m1_libtable")
    exec(raw,module.__dict__)
    return module


table=load(Path(__file__).resolve().with_name("libtable3.py"))


def loaded(lab):
    libs=lab.get("libs") if type(lab) is dict else None
    row=libs.get("nocturnal") if type(libs) is dict else None
    value=row.get("loaded") if type(row) is dict else None
    if value is not None and type(value) is not bool:
        raise ValueError("invalid nocturnal loaded flag")
    return value


class Missing(ValueError):
    """Insufficient observation. Never fill it in from a default or a library ID."""


METRES=(0,16000,8000,3500)


def visibility(*records,csv=False):
    seen=set()
    for record in records:
        if record is None:
            continue
        for name,domain in (("visibility",range(4)),("visibility_m",METRES)):
            if name not in record:
                continue
            v=record[name]
            if csv and type(v) is str and v in tuple(map(str,domain)):
                v=int(v)
            if type(v) is not int or v not in domain:
                raise ValueError("invalid "+name)
            seen.add(domain.index(v))
    if len(seen)>1:
        raise ValueError("visibility conflict")
    return next(iter(seen),None)


def climate(meta,app):
    w=meta.get("weather")
    if type(w) is not int or w not in range(3):
        raise ValueError("invalid weather")
    if app is not None:
        if type(app) is not dict:
            raise ValueError("invalid app")
        if "weather" in app and (type(app["weather"]) is not int or app["weather"]!=w):
            raise ValueError("app weather conflict")
    vis=visibility(meta,app)
    if meta["mode"]=="photos" and app is not None:
        if "weather" not in app:
            raise Missing("missing app weather")
        if visibility(app) is None:
            raise Missing("missing app visibility")
    if vis is None:
        raise Missing("missing visibility")
    return vis


def expected(period,quality,weather,nocturnal_loaded,visibility=None):
    if nocturnal_loaded is not None and type(nocturnal_loaded) is not bool:
        return set(), "invalid nocturnal loaded flag"
    if visibility is not None and (type(visibility) is not int or visibility not in range(4)):
        return set(), "invalid visibility"
    return table.expected(period,quality,weather,nocturnal_loaded,visibility)


def library_for(period,quality,weather,nocturnal_loaded=None,visibility=None,*,route=None):
    choices,why=expected(period,quality,weather,nocturnal_loaded,visibility)
    if len(choices)!=1:
        raise Missing("missing selection evidence: "+why)
    if route is not None:
        if (type(route) is not dict or route.get("mixed_night") is not False
                or route.get("map") is not False or route.get("preview") is not False
                or route.get("eligible",True) is not True):
            raise ValueError("unsupported mixed, preview or ineligible route")
    return next(iter(choices))


def observe(value,period,quality,weather,full,vis,where):
    if type(value) is not str or value not in ("0","1","2","3","4"):
        raise ValueError(where+" invalid route.library")
    if vis is None:
        raise Missing(where+" missing visibility")
    want=library_for(period,quality,weather,full,vis)
    status,why=table.judge(int(value),period,quality,weather,full,vis)
    if status!="一致" or int(value)!=want:
        raise ValueError(f"{where} route drift: {status} observed={value} expected={want} {why}")
    return int(value)


def visibility_sources(meta,app,flight,route,trace=None):
    """One value across all available sources. A missing column is not a zero value."""
    trace=trace or []
    if len(flight)!=len(route) or trace and len(trace)!=len(route):
        raise Missing("partial climate tables")
    seen=set()
    direct=visibility(meta,app)
    if direct is not None:
        seen.add(direct)
    for rows in (flight,route,trace):
        columns={k for r in rows for k in ("visibility","visibility_m") if k in r}
        for r in rows:
            if not columns.issubset(r):
                raise Missing("partial visibility column")
            value=visibility(r,csv=True)
            if value is not None:
                seen.add(value)
    if len(seen)>1:
        raise ValueError("visibility conflict between sources or rows")
    return next(iter(seen),None)
