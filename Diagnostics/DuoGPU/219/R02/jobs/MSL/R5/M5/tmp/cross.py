from edit import *
sub('crossread.py','def read_both(peer,archive,new):','def read_both(peer,archive,new,peer_receipts):')
sub('crossread.py','    check(digest(peer)==digest(local),"shared grade changed")','''    for prefix in ("adm","diag","plane"):
        paths=sorted(peer_receipts.glob(prefix+"*.json"))
        check(len(paths)=={"adm":10,"diag":2,"plane":8}[prefix],"incomplete R5 peer "+prefix)
        for file in paths:
            name,arm=file.stem[len(prefix):].split("-",1)
            raw=read_json(file)
            observed=module.receipt_grade(read_json(file))
            frozen=peer_receipts/(("read-" if prefix=="plane" else "read")+file.stem.replace(prefix,"" if prefix!="plane" else "plane")+".json")
            check(digest(frozen)==raw["frozen_from"]["sha256"],"changed peer freeze")
            if prefix=="plane":
                slots=proof.named(family(variant={"220":"GI","221":"GC3"}[name])[0][arm])
            else:
                slots=read_json(archive/"M1/evidence"/("pkg"+name+"-"+arm+".json"))["cand_sha256"]
            result=proof.receipt(file,slots,prefix=="adm",arm)
            local_grade=grade.receipt_grade(raw)
            check(observed==local_grade and observed[0]==result["static_grade"]==
                  ("受限准入" if prefix=="adm" else "诊断"),"peer scope drift")
            results.append(dict(path=str(file),sha256=digest(file),old=False,m1=observed,m5=local_grade,
                                archive_slot_match=True))
    check(digest(peer)==digest(local),"shared grade changed")''')
sub('crossread.py','("grade","archive","new","out")','("grade","archive","new","peer_receipts","out")')
sub('crossread.py','read_both(args.grade,args.archive,args.new)','read_both(args.grade,args.archive,args.new,args.peer_receipts)')
