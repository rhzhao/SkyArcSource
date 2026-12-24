exec(open('tmp/change.py').read().split("change('selection'")[0])
change('batch','DIR=D/"jobs/MSL/R8/M1"','DIR=HERE/"evidence/peer/r8"')
change('batch','    data={k:build_index.read(DIR/k,h) for k,h in items.items()}','''    local={"libtable2.py":HERE/"libtable2.py","grade.py":HERE/"grade.py",
           "evidence/libtable2.json":HERE/"evidence/peer/libtable2.json"}
    data={k:build_index.read(local.get(k,DIR/k),h) for k,h in items.items()}''')
change('batch','results.append(dict(build=b','results.append(dict(receipt=key+".json",build=b')
change('batch','def report():','''def link(rows,checks,source):
    indexed=unique(((x["build"],x["arm"],x["plane"]),x) for x in checks)
    counts=Counter()
    originals=unique((r["run"],r) for r in source["runs"])
    for row in rows["rows"]:
        peer=originals[row["run"]]
        field=peer["fields"]["M1 静审"]
        label=field["text"]
        if field["state"]!="已证":
            origin="NO_CHECK"
        elif row["arm"] in ("A","VS","VO","V"):
            check(label=="A 原文，无需检查","wrong baseline claim")
            origin="BASELINE_TEXT"
        else:
            record=indexed[(rows["build"],row["arm"],row["plane"])]
            check(label.startswith(str([record["receipt"]])+"：") and
                  ("最低为"+record["grade"]) in label,"wrong static receipt")
            row["check_sha256"]=record["check_sha256"]
            origin="CHECK_TEXT_ONLY"
        row["static_reference"]=origin
        counts[origin]+=1
    rows["static_references"]=counts


def report():''')
change('batch','        row.update(R5_sha256=', '        link(row,attempts["checked"]["records"],parse(new))\n        row.update(R5_sha256=')
change('batch','        parent=handoff.M1.parent/"M5"\n        r7=build_index.read(parent.parent.parent/"input.sha256",','        r7=build_index.read(handoff.M1.parent.parent/"input.sha256",')
change('prepare','    from launch import check_app\n    # Retain','''    check({p.name for p in d.iterdir() if p.name.lower().endswith(".png")}=={s+".png" for s in shots},
          "unexpected fixed PNG inventory")
    from launch import check_app
    # Retain''')
change('prepare','dict(files,**{"photos219.json":sidecar})','{**files,"photos219.json":sidecar}')
change('gi220','    trajectory=audit.ordered_tables','''    if not nora and app is not None:
        check(wire.summary(lab)==summaries[0] and lab["resources"]==x["resources"] and
              lab["post"]==wire.POST and lab["table"]=="on","photo lab/log conflict")
    trajectory=audit.ordered_tables''')
change('stratify','    for path in sorted(root.glob("*/*/run.json")):', '''    roots={p.parent for p in root.glob("*/*/run.json")}
    roots.update(p.parent for p in root.glob("*/*/complete.json"))
    roots.update(p.parent for p in root.glob("*/*/data") if p.is_dir())
    for folder in sorted(roots):
        path=folder/"run.json"''')
change('stratify','    computed={k:group(v) for k,v in groups.items()}','''    computed={}
    errors={}
    for k,items in groups.items():
        try:
            computed[k]=group(items)
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:
            errors[k]=str(exc)
            for item in ledger:
                if item.get("group")==k:
                    item.update(grade="INVALID",reason=str(exc))''')
change('stratify','inventory=ledger,groups=computed)','inventory=ledger,groups=computed,group_errors=errors,planned=len(roots))')
change('stratify','    for i,(f,r) in enumerate(zip(flight,route),1):','    for f,r in zip(flight,route):')
change('r8_controls','    state=read_json(d/"21.gp219.json")["inputs"]','''    orphan=root/"lost"/"data"
    orphan.mkdir(parents=True)
    ledger=stratify.collect(root.parent,wire.BUILDS[variant])
    check(ledger["planned"]==5 and ledger["totals"]["INVALID"]==2,"missing run not counted")
    print("BLOCK orphan retained, original invalid retained",ledger["totals"])
    state=read_json(d/"21.gp219.json")["inputs"]''')
change('r8_controls','    put(d,dict(good,lab=dict(good["lab"],extra="not on command")))','''    other=deepcopy(good)
    other["lab"]["resources"]="2"*16
    other["lab"]["seal"]=wire.seal(other["lab"])
    put(d,other)
    blocked("photo launch conflict","photo lab/log",direct)
    put(d,dict(good,lab=dict(good["lab"],extra="not on command")))''')
change('r8_controls','    print("OK",variant,"fixed four planes','''    check(not frame["headers"]["A-E"]["nora"],"photo mislabeled as Nora")
    print("OK",variant,"fixed four planes''')
change('r8_controls','    steps=data[batch.NEW','''    records=batch.checks(data)["checked"]["records"]
    first=json.loads(data[batch.NEW+"intake-220/intake.json"])
    f=next(r for r in first["runs"] if r["arm"]=="F")
    link=dict(build=220,rows=[dict(run=f["run"],arm="F",plane=None)])
    batch.link(link,records,first)
    f["fields"]["M1 静审"]["text"]=f["fields"]["M1 静审"]["text"].replace("adm220","adm221")
    blocked("cross-run check name","wrong static receipt",lambda:batch.link(link,records,first))
    steps=data[batch.NEW''')
