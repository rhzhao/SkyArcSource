from pathlib import Path
from hashlib import sha256
def change(file,old,new):
 p=Path(file+'.py')
 s=p.read_text()
 assert old in s,(file,old)
 p.write_text(s.replace(old,new))
def section(file,start,end,new):
 p=Path(file+'.py')
 s=p.read_text()
 p.write_text(s[:s.index(start)]+new+s[s.index(end,s.index(start)):])
change('selection','PIN="b3627','LEGACY_PIN="b3627')
change('selection','def load(path):','PIN="'+sha256(Path('libtable2.py').read_bytes()).hexdigest()+'"\n\ndef load(path,pin=PIN):')
change('selection','hexdigest()!=PIN','hexdigest()!=pin')
change('selection','with_name("libtable.py")','with_name("libtable2.py")')
section('selection','def expected(', '    if route is not None:', '''class Missing(ValueError):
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
''')
with open('selection.py','a') as f:f.write('''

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
''')
change('handoff','M1=D/"jobs/MSL/R7/M1"','M1=D/"reviews/R7/MSL/input/M1"')
change('handoff','selection.PIN','selection.LEGACY_PIN')
change('handoff','selection.load(M1/"libtable.py")','legacy=selection.load(M1/"libtable.py",selection.LEGACY_PIN)')
change('handoff','selection.table.rows()','legacy.rows()')
change('handoff','selection.expected(*','legacy.expected(*')
change('field_review','mixed=not matches("hardware")','mixed=True  # No whole-chain admission with a per-slot override, even on unchanged hardware.')
change('grade_pin','    return _shared.receipt_grade(record)','''    level,reasons=_shared.receipt_grade(record)
    if level=="准入" and record["night_policy"]!="chain":
        return "受限准入",[*reasons,"M5 requires chain for full admission"]
    return level,reasons''')
change('audit','weather,stage=False):','weather,stage=False,*,visibility=None,full=None):\n    import selection')
change('audit','        check(r["hidden_sea"]','''        if selection.visibility(f,r,csv=True) not in (None,visibility):
            raise ValueError(why+" visibility conflict")
        if "weather" in r:
            check(r["weather"]==str(weather),why+" route weather conflict")
        selection.observe(r["library"],p,q,weather,full,visibility,why)
        check(r["hidden_sea"]''')
change('audit','"weather","flight.status"','"weather","visibility","flight.status"')
change('audit','if runs[0]["app"] else []','if runs[0]["nora"] else []')
change('launch','    dev=read_json(d.parent/"before.json")','''    from selection import climate
    dev=read_json(d.parent/"before.json")''')
change('launch','    check_rt(app["lab"]["rt"],app["gpu"])','''    check_rt(app["lab"]["rt"],app["gpu"])
    if meta["mode"]=="photos":
        check("rows" not in app or (type(app["rows"]) is int and app["rows"]==len(meta["ids"])),
              "wrong app row count")
        for k in ("ids","arm","plane","plane_sha","library_sha256","resources","lock","args"):
            check(k not in app or app[k]==meta.get(k),"app mismatch "+k)''')
change('launch','    check(set(files)==expected','    check(type(files) is dict and set(files)==expected')
change('launch','"wrong app CRC "+k)','"wrong app CRC "+k)\n    return climate(meta,app)')
change('launch','        if tag.exists() or int(meta["build"])>=221:', '''        if not tag.is_file():
            from selection import Missing
            raise Missing("missing sealed photos219.json")
        if tag.is_file():''')
change('launch','            lab=app["lab"]','''            check(lab is None or lab==app["lab"],"changed photo lab")
            lab=app["lab"]''')
change('prepare','    if int(meta["build"])>=220:\n        check((d/"photos219.json").is_file(),"missing sealed photos219.json, archive only")','''    from selection import Missing,climate
    if not (d/"photos219.json").is_file():
        raise Missing("missing sealed photos219.json, archive only")''')
change('prepare','    app = read_json(d/"photos219.json") if (d/"photos219.json").is_file() else {}','''    app = read_json(d/"photos219.json")
    from launch import check_app
    vis=check_app(d,meta,app)''')
change('prepare','lib = library_for(period,q,meta["weather"],full)','lib = library_for(period,q,meta["weather"],full,vis)')
change('prepare','    device=carrier(d,files,meta,route[0])\n','')
change('prepare','route[0]["resources"],shots,meta["weather"])','route[0]["resources"],shots,meta["weather"],visibility=vis,full=full)\n    device=carrier(d,files,meta,route[0],app["lab"])')
change('prepare','scene="fixed",weather=', 'scene="fixed",visibility=vis,weather=')
change('prepare','from selection import library_for, loaded','from selection import library_for, loaded, climate\n    vis=climate(meta,app)')
change('prepare','lib = library_for(p,q,meta["weather"],loaded(lab))','lib = library_for(p,q,meta["weather"],loaded(lab),vis)')
change('prepare','lab["resources"],NORA,meta["weather"])','lab["resources"],NORA,meta["weather"],visibility=vis,full=loaded(lab))')
change('prepare','scene="Nora", weather=', 'scene="Nora", visibility=vis, weather=')
change('stratify','from selection import loaded','from selection import loaded, climate, Missing')
change('stratify','    check_app(d,meta,app)','    vis=check_app(d,meta,app)')
change('stratify','    carrier(d,files,meta,first,app["lab"])\n','')
change('stratify','    lib=library_for(p,q,meta["weather"],loaded(app["lab"]))','    full=loaded(app["lab"])\n    lib=library_for(p,q,meta["weather"],full,vis)')
change('stratify','stage=True)','stage=True,visibility=vis,full=full)\n    carrier(d,files,meta,first,app["lab"])')
change('stratify','grade="STAGE_TELEMETRY_ONLY",weather=', 'grade="STAGE_TELEMETRY_ONLY",visibility=vis,weather=')
section('stratify','    app=read_json(d/"photos219.json")','\n\ndef inspect(','''    if (d/"photos219.json").exists():
        rec=fixed_record(d,{s+".png":digest(d/(s+".png")) for s in shots})
        return dict(grade="FIXED_RECORD_ONLY",shots=shots,visibility=rec["common"]["visibility"],
                    proved=["device","route","pose_rows","sealed_png_inventory","launch_rt","app_crc"],
                    missing=["publication","hits","same_state_color","independent_attestation"])
    check_logged_rt(root/"launch.log")
    missing=["photos219.json","app_end_state","app_gpu","app_crc","app_weather","app_visibility",
             "publication","hits","same_state_color","selection"]
    if (p,q)==(3,1):
        missing.append("lab.libs.nocturnal.loaded")
    return dict(grade="INCOMPLETE",shots=shots,proved=["device","sealed_png_inventory","launch_rt"],
                missing=missing)
''')
change('stratify','        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:', '''        except Missing as exc:
            ledger[-1].update(grade="INCOMPLETE",missing=[str(exc)])
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:''')
change('stratify','    check(ledger and groups,"no usable Nora groups")','    check(ledger,"empty inventory")')
change('stratify','"INVALID" if any(r["grade"]=="INVALID" for r in ledger) else "REVIEW_REQUIRED")','"INVALID" if any(r["grade"]=="INVALID" for r in ledger) else\n        "INCOMPLETE" if not groups or any(r["grade"]=="INCOMPLETE" for r in ledger) else "REVIEW_REQUIRED")')
for name,var in [('gp','c'),('verify','common')]:
 change(name,var+'.get("nocturnal_loaded"),route=',var+'.get("nocturnal_loaded"),'+var+'.get("visibility"),route=')
change('verify','    signature = dict(common)','    check(type(common.get("visibility")) is int and common["visibility"] in range(4),"missing or invalid visibility")\n    signature = dict(common)')
change('verify','"quality","weather","camera","serial"','"quality","weather","visibility","camera","serial"')
change('gp','    expected = library_for','    require(type(c.get("visibility")) is int and c["visibility"] in range(4), p, "missing or invalid visibility")\n    expected = library_for')
change('period_lock','    main=library_for(p,q,stamp["weather"],stamp.get("nocturnal_loaded"))','''    check(type(stamp.get("visibility")) is int and stamp["visibility"] in range(4),"missing visibility")
    main=library_for(p,q,stamp["weather"],stamp.get("nocturnal_loaded"),stamp["visibility"])''')
change('period_lock','"quality","weather","mixed"','"quality","weather","visibility","mixed"')
