"""Scope a shared M1 static grade to independently pinned slots. Never sign releases."""
from grade import LIBS, receipt_grade
from verify import check, read_json, digest


def named(row):
    return {name:row[str(i)] for i,name in enumerate(LIBS,1)}


def classify(r,expected,formal=False,arm=None):
    level,why=receipt_grade(r)
    check(level!="无效","M1 grade: "+str(why))
    check(expected is not None and expected==r["cand_sha256"],"M1 five-slot SHA mismatch")
    check((r["mode"]=="split")== (arm in ("GS","FS")),"arm and split mode mismatch")
    if formal:
        check(level in ("准入","受限准入"),"diagnostic cannot supply production source")
    # A source grade and a deployable set of owners are deliberately separate.
    fallback=r["night_policy"]=="a1"
    if fallback:
        from gi_protocol import family
        check(expected["night"]==family()[2]["A"]["5"],"night fallback is not A1")
    scope="FORMAL_STATIC_ONLY" if formal else "DIAGNOSTIC_ONLY"
    return dict(static_grade=level,reasons=why,scope="PER_SLOT_FALLBACK" if fallback else scope,
                night_policy=r["night_policy"],night_manual_review="UNVERIFIED",
                fallback_slots=["night"] if fallback else [],
                frozen_from=r["frozen_from"],independent_freeze_verified=False,
                warnings=sum(v["level"]=="WARN" for v in r["findings"]),
                ray_allow=r["allow_ray_kernel"],release_approved=False,package_approved=False)


def receipt(path,expected,formal=False,arm=None):
    check(path.is_file() and not path.is_symlink(),"missing independent M1 receipt")
    h=digest(path)
    result=classify(read_json(path),expected,formal,arm)
    check(digest(path)==h,"M1 changed while reading")
    return dict(result,sha256=h,slots=expected)


def planes(folder,variant,table):
    return {key:receipt(folder/(variant+"-"+key+".json"),named(row)) for key,row in table.items()}
