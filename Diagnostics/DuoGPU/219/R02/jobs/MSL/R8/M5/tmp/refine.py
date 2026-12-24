exec(open('tmp/change.py').read().split("change('selection'")[0])
change('batch','    rows=[]\n    for name,rec in a.items():','''    rows=[]
    failures={}
    for group in prior["groups"].values():
        for shot,item in group["shots"].items():
            for c in item["comparisons"]:
                if c["status"]=="ROLLBACK_A":
                    failures.setdefault(c["run"],[]).append(dict(shot=shot,**c["delta"]))
    for name,rec in a.items():''')
change('batch','        rule=right["fields"]','        rollback=failures.pop(rec["label"],[])\n        rule=right["fields"]')
change('batch','missing=missing,retained_failure=failed,','missing=missing,retained_failure=failed or bool(rollback),color_failures=rollback,')
change('batch','M5="RETAIN_FAILURE" if failed else "INCOMPLETE"))','''M5="ROLLBACK_A" if rollback else "RETAIN_FAILURE" if failed else "INCOMPLETE"))
    check(not failures,"unaccounted archived color failure")
    colors=[c for row in rows for c in row["color_failures"]]
    check(len(colors)==(7 if b==221 else 0),"changed color failure count")''')
change('batch','return dict(build=b,planned=len(a),retained=len(rows),status=', '''return dict(build=b,planned=len(a),retained=len(rows),color_rollbacks=len(colors),
                affected_pixels=sum(c["pixels"] for c in colors),peak=max((c["peak"] for c in colors),default=0),
                status=''')
change('batch','        raw=build_index.read(HERE/name,sha((parent/name).read_bytes()))','''        r7=build_index.read(parent.parent.parent/"input.sha256",
                            "61e0b56a012762a3f0c53407fa66684b1e9dd36dfe4cf96504124edf31710ae0")
        pins7=unique((n,h) for h,n in (s.split("  ",1) for s in r7.decode().splitlines()))
        raw=build_index.read(HERE/name,pins7["M5/"+name])''')
change('batch','        parent=handoff.M1.parent/"M5"','        parent=handoff.M1.parent/"M5"')
change('commute','    same=projected==other','''    sample=None
    if mismatch is not None and mismatch<min(len(a),len(b)):
        for side,kind in enumerate(("removed","added")):
            left,right=a[mismatch][side],b[mismatch][side]
            if left==right:
                continue
            i=next(i for i in range(max(len(left),len(right))) if left[i:i+1]!=right[i:i+1])
            sample=dict(kind=kind,offset=i,
                        hardware=b"".join(left[i:i+1]).decode(),
                        slot=b"".join(right[i:i+1]).decode())
            break
    same=projected==other''')
change('commute','slot_delta=delta_hash(b),first_different_block=mismatch,','slot_delta=delta_hash(b),first_different_block=mismatch,first_change=sample,')
change('stratify','        item.update(grade="GP_SEPARATE",scope="GI" if build==220 else "GC3")','''        variant="GI" if build==220 else "GC3"
        item.update(grade="GP_SEPARATE",scope=variant)
        if m["mode"]=="photos":
            import gi220
            from gi_protocol import family
            check(m["plane"] in gi220.PLANES,"unknown GP plane")
            if not (d/"photos219.json").is_file():
                item.update(grade="INCOMPLETE",missing=["photos219.json","app_crc","app_end_state"])
            run=gi220.run(d,m["plane"],m["ids"],False,set(),variant)
            table=family(variant=variant)[0]
            for shot in m["ids"]:
                gi220.read_frame(run,shot,table)''')
change('stratify','ledger[-1].update(grade="INCOMPLETE",missing=[str(exc)])','ledger[-1].update(grade="INCOMPLETE",missing=ledger[-1].get("missing",[])+[str(exc)])')
change('stratify','    flight,route=[rows(d/k,len(shots)) for k in ("flight.csv","route218.csv")]','''    flight,route=[rows(d/k,len(shots)) for k in ("flight.csv","route218.csv")]
    from selection import visibility
    vis=visibility(meta)
    for i,(f,r) in enumerate(zip(flight,route),1):
        check(type(meta.get("weather")) is int and meta["weather"] in range(3)
              and f["weather"]==str(meta["weather"]),"historical weather conflict")
        actual=visibility(f,r,csv=True)
        check(actual is None or vis is None or actual==vis,"historical visibility conflict")''')
change('r8_controls','    # Historical discovery must retain an invalid-only batch even when no Nora group survived.','    # Retain the failed run when no Nora group survived.')
change('r8_controls','len(data["inventory"])>=4 and data["status"]=="INCOMPLETE" and not data["groups"]','''len(data["inventory"])==4 and data["status"]=="INVALID" and not data["groups"]
          and data["totals"]=={"INVALID":1,"GP_SEPARATE":3}''')
change('gi220','    for f in result["timeline"]:\n        for r in runs:', '''    for f in result["timeline"]:
        if not all(r["app_receipt"] for r in runs):
            f["evidence_grade"]="INCOMPLETE"
            if f.get("shot"):
                result["frames"][f["shot"]]["evidence_grade"]="INCOMPLETE"
        for r in runs:''')
change('selection','def load(path,pin=PIN):','def load(path):')
change('selection','    if path.is_symlink() or sha256(raw).hexdigest()!=pin:', '''    pins={"libtable.py":LEGACY_PIN,"libtable2.py":PIN}
    if path.is_symlink() or sha256(raw).hexdigest()!=pins.get(path.name):''')
change('handoff','legacy=selection.load(M1/"libtable.py",selection.LEGACY_PIN)','legacy=selection.load(M1/"libtable.py")')
change('r8_controls','import commute','import batch\nimport commute')
change('r8_controls','def main():','''def attempts():
    data=batch.snapshot()
    steps=data[batch.NEW+"status.txt"].splitlines()
    receipts={x.decode().split()[1][3:] for x in steps if b"-" in x and x.decode().split()[1].startswith("回读-")}
    check(batch.task_steps(b"\\n".join(steps),receipts)==44,"bad step fixture")
    blocked("missing child","step inventory",lambda:batch.task_steps(b"\\n".join(steps[:-1]),receipts))
    blocked("child failed","task status",lambda:batch.task_steps(
        b"\\n".join(steps).replace(b"rc=0",b"rc=1",1),receipts))
    blocked("duplicate child","duplicate",lambda:batch.task_steps(b"\\n".join(steps+[steps[0]]),receipts))
    key=batch.NEW+"adm221-FS.json"
    blocked("same FS from another build","context",lambda:batch.checks(
        dict(data,**{key:data[batch.NEW+"adm220-FS.json"]})))
    blocked("first pass as receipt","context",lambda:batch.checks(
        dict(data,**{key:data[batch.NEW+"read-adm221-FS.json"]})))
    changed=json.loads(data[key])
    changed["cand_sha256"]["night"]="e"*64
    blocked("inactive slot drift","M1 grade",lambda:batch.checks(dict(data,**{key:json.dumps(changed).encode()})))


def main():''')
change('r8_controls','    static()\n','    static()\n    attempts()\n')
