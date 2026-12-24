"""Offline source attribution. A consistent declaration is never a draw or a PSO observation."""
from grade_pin import LIBS,A1_NIGHT
from frozen_inputs import parse,sha
import proof
from verify import check


def fallback(target,records,raw,first):
    # records are independently scoped and pinned by batch.checks, never the ticket's own key.
    keys=("build","package","manifest","purpose","arm","plane","directory","five_slots")
    matches=[row for row in records if all(row[k]==target[k] for k in keys)]
    check(len(matches)==1 and target["purpose"]=="adm" and target["plane"] is None
          and target["arm"] in ("F","FS","F2","G","GS"),"night scope mismatch")
    key=matches[0]
    check(key["check_sha256"]==sha(raw) and key["source_sha256"]==sha(first),"night receipt mismatch")
    row=parse(raw)
    check(set(target["five_slots"])==set(LIBS) and target["five_slots"]["night"]==A1_NIGHT
          and row["tool"]=="msl219 R5" and row["package"] is True and row["night_policy"]=="a1"
          and row["cand_dir"]==target["directory"] and proof.entry(row)=="check","night check required")
    view=proof.classify(row,target["five_slots"],True,target["arm"],first)
    check(view["static_grade"]==key["grade"]=="受限准入","night requires restricted grade")
    return "DECLARATION_ONLY"


def startup(text,slots,origin,resources):
    check("Duo219 stale" not in text,"stale launch")
    lines=[l for l in text.splitlines() if l.startswith("Duo219 requested=")]
    if not lines:
        return {}
    check(len(lines)==1,"duplicate launch line")
    pairs={}
    for tok in lines[0].split(" rt=[",1)[0].split():
        k,sep,v=tok.partition("=")
        if sep and k in (*LIBS,"requested","actual","res"):
            check(k not in pairs,"duplicate launch "+k)
            pairs[k]=v
    check(pairs.get("requested")==pairs.get("actual")==origin and pairs.get("res")==resources,
          "wrong launch identity")
    result={}
    for name in LIBS:
        if name not in pairs:
            continue
        val=pairs[name].split("/",1)[0]
        check(val==origin+":"+slots[name] or (name in ("nocturnal","night") and val=="-:-"),
              "wrong launch slot "+name)
        result[name]=val!="-:-"
    return result


def lab_loads(lab,slots,origin,resources):
    """Validate each source separately, before testing exclusivity or equality across sources."""
    if lab is None:
        return {}
    check(set(slots)==set(LIBS) and lab["resources"]==resources and
          lab["requested"]==lab["actual"]==origin and lab["partial"]=="","lab identity mismatch")
    result={}
    for i,name in enumerate(LIBS,1):
        if name not in lab["libs"]:
            continue
        item=lab["libs"][name]
        loaded=item.get("loaded")
        if loaded is None:
            continue
        check(type(loaded) is bool and type(item["id"]) is int and item["id"]==i,"lab slot type")
        if loaded:
            check(item["origin"]==origin and item["sha256"]==slots[name],"lab source mismatch "+name)
        else:
            check(name in ("nocturnal","night") and item["origin"]=="-" and item["sha256"]=="",
                  "invalid unloaded lab slot")
        result[name]=loaded
    return result


def constraints(main,town,town_hash,loads,slots,*,qualified,failure=None):
    """Only after independent q1 night qualification and same-scope source validation."""
    check(qualified is True and set(slots)==set(LIBS),"unqualified night scope")
    choices={"full":(True,False,4,4,slots["nocturnal"]),"mixed":(False,True,1,5,slots["night"])}
    seen={}
    missing=["draw","actual_PSO"]
    def add(name,value,i):
        if value is None:
            missing.append(name)
        else:
            seen[name]=(value,i)
    for src in ("startup","app","command"):
        row=loads.get(src,{})
        add(src+".nocturnal",row.get("nocturnal"),0)
        add(src+".night",row.get("night"),1)
    add("route.library",main,2)
    add("command.town",town,3)
    add("command.town_sha256",town_hash,4)
    allowed={k:[n for n,t in choices.items() if type(t[i]) is type(v) and t[i]==v]
             for k,(v,i) in seen.items()}
    def compatible(keys):
        return [n for n in choices if all(n in allowed[k] for k in keys)]
    candidates=compatible(seen)
    core=[] if candidates else list(seen)
    for key in core[:]:
        trial=[k for k in core if k!=key]
        if not compatible(trial):
            core=trial
    return dict(observed={k:v for k,(v,_) in seen.items()},missing=missing,allowed=allowed,
                conflict=core,possible=candidates,real_failure=failure,admit=False)


def review(meta,pkg,folder,records,data,route,launch,app,command,town,town_hash):
    """Q1 night text only. 'DECLARATION_ONLY' never means a town draw was submitted."""
    from run_contract import binding,header,role
    from selection import Missing
    check(type(meta["period"]) is int and meta["period"]==3 and type(meta["quality"]) is int
          and meta["quality"]==1,"not balanced night")
    arm=meta["arm"]
    check(role(arm,meta["plane"])=="adm","night requires formal check")
    main=route.get("library")
    check(main is None or (type(main) is int and main in (1,4)),"wrong night main")
    check(all(route.get(k)==arm for k in ("requested","actual","arm","library_origin")),
          "wrong route identity")
    slots=pkg["arms"][arm]
    res=meta["resources"]
    check(route["resources"]==res,"route resources conflict")
    loads=dict(startup=startup(launch,slots,arm,res),app=lab_loads(app,slots,arm,res),
               command=lab_loads(command,slots,arm,res))
    result=constraints(main,town,town_hash,loads,slots,qualified=True)
    check(not result["conflict"],"night source conflict "+str(result["conflict"]))
    if main is not None:
        result["missing"]+=header(meta,main,route.get("library_sha256"),slots)
    for source,table in loads.items():
        result["missing"]+=[source+"."+n for n in LIBS[:3] if n not in table]
    filename=f'adm{meta["build"]}-{arm}.json'
    prefix="evidence/"+folder+"/"
    if not any(r["receipt"]==filename for r in records) or any(
            prefix+name not in data for name in (filename,"read-"+filename)):
        raise Missing("missing night check or readback")
    ticket=binding(meta,pkg,folder,records,data)
    if main==1 and slots["night"]==A1_NIGHT:
        check(ticket["night_policy"]=="a1","undeclared A1 night")
        fallback(ticket,records,data[prefix+filename],data[prefix+"read-"+filename])
    result.update(ticket=ticket,level="MISSING" if set(result["missing"])-{"draw","actual_PSO"}
                  else "DECLARATION_ONLY",binding_verified=False)
    return result
