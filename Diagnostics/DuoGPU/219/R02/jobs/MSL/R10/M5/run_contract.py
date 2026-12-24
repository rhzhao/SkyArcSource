"""R10. Reconstruct roles and document classifications from independently enrolled inputs."""
from pathlib import Path
import re
from frozen_inputs import D,parse,sha
import grade_pin
import proof
from verify import check

FIELDS=frozenset(("选臂","单一库","跨表序号","选库规则","库来源","库源文","M1 静审",
                  "诊断平面","启动日志","飞行状态","结束状态","文件指纹","帧文件"))
BASE=frozenset(("A","VS","VO","V"))
FORMAL=frozenset(("F","FS","F2","G","GS"))
PLANES=frozenset(("A-E","A-C","G-E","G-C"))
PAIR_PREFIX="M5 归档 m5east 对该批四平面配对自报失败："


def role(arm,plane):
    if arm=="GP":
        check(plane in PLANES,"unregistered GP plane")
        return "plane"
    check(plane is None and arm in BASE|FORMAL,"non-GP plane or unknown arm")
    return "baseline" if arm in BASE else "adm"


def mode(arm):
    return "split" if arm in ("FS","GS") else "on"


def binding(meta,pkg,folder,records,data):
    """Resolve a check by the run's original role and package, never by its slot hash."""
    b,arm,plane=meta["build"],meta["arm"],meta["plane"]
    purpose=role(arm,plane)
    check(b==pkg["build"] and (meta.get("lock",pkg["manifest"])==pkg["manifest"]),
          "build or package conflict")
    if purpose=="baseline":
        return None
    name=plane if purpose=="plane" else arm
    filename=f"{purpose}{b}-{name}.json"
    slots=pkg["planes" if plane else "arms"][name]
    directory=(Path("tmp")/folder/f"planes{b}"/plane if plane else
               D/"packages"/pkg["package"]/"proof/src/graphics/src/apple/bench219"/arm)
    candidates=[x for x in records if x["receipt"]==filename]
    check(len(candidates)==1,"missing or duplicate check")
    row=candidates[0]
    expected=dict(build=b,package=pkg["package"],manifest=pkg["manifest"],arm=arm,plane=plane,
                  purpose=purpose,directory=str(directory),five_slots=slots)
    check(all(row[k]==v for k,v in expected.items()),"check role or package mismatch")
    prefix="evidence/"+folder+"/"
    raw=data[prefix+filename]
    first=data[prefix+"read-"+filename]
    check(sha(raw)==row["check_sha256"] and sha(first)==row["source_sha256"],"check or readback digest")
    item=parse(raw)
    check(item["tool"]=="msl219 R5" and item["mode"]==mode(arm) and
          item["package"] is (purpose=="adm") and item["cand_dir"]==str(directory),"wrong receipt mode or purpose")
    view=proof.classify(item,slots,purpose=="adm",arm,first)
    check(view["source_check"]=="first_pass_bytes" and
          view["static_grade"]==row["grade"]==("诊断" if plane else "受限准入")
          and view["night_policy"]==row.get("night_policy",view["night_policy"]),"invalid static role")
    return dict(expected,receipt=filename,mode=item["mode"],grade=view["static_grade"],
                reasons=view["reasons"],night_policy=item["night_policy"],
                check_sha256=sha(raw),source_sha256=sha(first))


def header(meta,library,digest,slots):
    """Return missing observations separately. An explicit disagreement is an error."""
    role(meta["arm"],meta.get("plane"))
    check(type(library) is int and library in range(5),"illegal main library")
    if meta["arm"]!="GP":
        check(meta.get("plane_sha") is None,"formal plane hash")
    missing=[]
    if digest is None:
        missing.append("route.library_sha256")
    else:
        check(re.fullmatch("[0-9a-f]{64}",digest) and
              (library==0 or slots[grade_pin.LIBS[library-1]]==digest),"route slot mismatch")
    for name in ("library_sha256","plane_sha"):
        if name=="plane_sha" and meta["arm"]!="GP":
            continue
        if meta.get(name) is None:
            missing.append("run."+name)
        else:
            check(re.fullmatch("[0-9a-f]{64}",meta[name]) and
                  (digest is None or meta[name]==digest) and
                  (library==0 or meta[name]==slots[grade_pin.LIBS[library-1]]),"run header conflict")
    return missing


def check_fields(fields):
    check(type(fields) is dict and fields.keys()==FIELDS,"expected exact 13 fields")
    for v in fields.values():
        check(type(v) is dict and v.keys()=={"state","text"} and
              v["state"] in ("已证","缺证","违例") and type(v["text"]) is str and v["text"].strip(),
              "invalid field state or text")
    states={v["state"] for v in fields.values()}
    return "有违例" if "违例" in states else "字段不全" if "缺证" in states else "所列字段已证"


def verify_row(row,expected):
    """A missing field is malformed output. A field reporting missing evidence is valid."""
    arm=row["arm"]
    purpose=role(arm,row["plane"])
    check(arm==expected["arm"] and row["plane"]==expected.get("plane"),"run role conflict")
    status=check_fields(row["fields"])
    check(type(row["limits"]) is list and all(type(x) is str and x.strip() for x in row["limits"])
          and len(set(row["limits"]))==len(row["limits"]),"invalid limits")
    limits=row["limits"]
    failed=expected.get("pair_failed",False)
    check(type(failed) is bool and (not failed or purpose=="plane"),"invalid pair role")
    field=row["fields"]["M1 静审"]
    ticket=expected.get("ticket")
    if field["state"]=="已证":
        if purpose=="baseline":
            check(ticket is None and field["text"]=="A 原文，无需检查","wrong baseline check")
        else:
            check(ticket is not None and ticket["purpose"]==purpose and ticket["arm"]==arm
                  and ticket["plane"]==row["plane"] and ticket["build"]==row["build"]
                  and ticket["mode"]==mode(arm) and
                  ticket["grade"]==("诊断" if purpose=="plane" else "受限准入"),"ticket role")
            desc=str([ticket["receipt"]])+"：1 份收据最低为"+ticket["grade"]+"（"+"；".join(ticket["reasons"])+"）。只是静态结论"
            check(field["text"]==desc,"wrong cited check")
            if purpose=="adm":
                check(set(ticket["reasons"])<=set(limits),"dropped restriction")
    if "expected_limits" in expected:
        check(sorted(limits)==sorted(expected["expected_limits"]),"limits differ from enrolled record")
    pair_marks=[x for x in limits if x.startswith(PAIR_PREFIX)]
    check((not pair_marks or purpose=="plane") and len(pair_marks)<=1 and
          (not failed or pair_marks) and (status!="所列字段已证" or len(pair_marks)==int(failed)),
          "pair failure mismatch")
    if status=="有违例":
        grade="拒收"
    elif status=="字段不全":
        grade="缺证"
    elif purpose=="baseline":
        check(not limits,"unresolved baseline restriction")
        grade="A 基线记录"
    elif purpose=="plane":
        check(limits==pair_marks,"unknown GP restriction")
        grade="诊断取证·M5 配对失败" if failed else "诊断取证"
    else:
        grade="静态与记录齐备·受限"
    category=("不可达" if grade in ("拒收","缺证") else
              "诊断观测" if purpose=="plane" else "同版资料")
    check((row["status"],row["grade"],row["class"])==(status,grade,category),"status, grade or class conflict")
    files=[v["file"] for v in row["frames"]]
    check(all(type(v) is str and v for v in files) and len(files)==len(set(files)),"invalid frame names")
    check(row["fields"]["帧文件"]["state"]!="已证" or files,"empty frame proof")
    if "frame_names" in expected:
        check(files==expected["frame_names"],"lost or reordered frames")
    return dict(status=status,grade=grade,category=category,role=purpose,pair_failed=failed,
                claimed_check=field["state"]=="已证" and ticket is not None,admit=False)


def enroll(inventory,locked,packages,folder,records,data):
    """Make an expectation for each run using the frozen run index and the separate check inventory."""
    check(set(inventory)==set(locked),"wrong enrolled builds")
    out={}
    for b,runs in inventory.items():
        check(runs and runs.keys()==locked[b].keys(),"missing independent run roster")
        out[b]={}
        for k,source in runs.items():
            prior=locked[b][k]
            check(all(source[n]==prior[n] for n in ("arm","mode","period","quality","run","run_sha256"))
                  and prior["build"]==b,"different run identity")
            plane=prior["plane"]
            if source["arm"]=="GP":
                tag=source["label"].split("/")[0]
                check(plane in PLANES and tag in {p+plane.replace("-","") for p in ("ep","pp","cp")},
                      "wrong historical GP plane")
            ticket=binding(prior,packages[b],folder,records,data)
            out[b][k]=dict(source,plane=plane,ticket=ticket,weather=prior["weather"],
                           pair_failed=prior["locked_status"]=="RETAIN_FAILURE" and source["arm"]=="GP")
    return out


def frozen(name):
    """Only text already in the R9 review. No package or capture reads."""
    from build_index import read
    from verify import unique
    root=D/"reviews/R9/MSL"
    raw=read(root/"input.sha256","2e39e8ffa595f802fa12de5cacfec89ac7d3967fd94cc7313cc3657dc3907365")
    pins=unique((k,h) for h,k in (s.split("  ",1) for s in raw.decode().splitlines()))
    return parse(read(root/"input"/name,pins[name]))


def roster():
    from verify import unique
    rows=frozen("M5/evidence/interop.json")["rows"]
    return {b:unique((r["run"],r) for r in rows if r["build"]==b) for b in (220,221)}


def packages():
    return {int(b):row for b,row in frozen("M5/evidence/builds.json")["builds"].items() if int(b) in (220,221)}
