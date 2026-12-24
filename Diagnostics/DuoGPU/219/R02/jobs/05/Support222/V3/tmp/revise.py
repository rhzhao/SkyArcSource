from pathlib import Path
p=Path('guard.py')
s=p.read_text().split('def receipt(')[0]
s=s.replace('"""F1 support only. No engine hooks, cache writes, live paths or capture commands."""','"""F1 / 222. Read only explicitly named, finished raw tags. No launch or output files."""')
s=s.replace('C = D / "jobs/CORE/R4dyn/C01"', '''C = D / "jobs/CORE/R4/C01/diagnostic"
EVIDENCE = D / "jobs/CORE/R4dyn/C01/dyn219_evidence.rs"
TAKE = "dbe8c1283fb5a0fe7755af22865f55947daa8d427682c311b833ec421e85b372"
FRAME = "94d1ed1b2eaddc2d8251db1664f8fb8ad500f0180f547c9aa30dda701ca55e11"''')
s=s.replace('ef87b3ac5a556c6252215797557dd31dd0fb52915a5888bf149b197ed6ab8084','881f1cf205fc3664645a0fd361554000cea706bfd47c461ecc67283371bbce7e')
s=s.replace('("base", "move", "undo", "redo", "reject", "remove", "rebuild", "paint")','("base", "remove", "move", "rebuild", "paint", "undo", "redo", "reject")')
s=s.replace('"stale callbacks outside archive", "live undo/redo", "exposed pixels"', '"stale callbacks outside selected tags", "live undo/redo", "exposed pixels",\n                                       "paint on reflection shells", "resident tile identities without PUB219 stream"')
s=s.replace('two immutable','immutable').replace('pinned(C/"dyn219_evidence.rs",', 'pinned(EVIDENCE,')
s=s.replace('    need(len(events)==12', '''    # The frozen R4dynB C03 calls Collector::shot but does not call Collector::stream.
    # Absent telemetry stays unknown. Never infer a resident set from upload counters.
    if [x["kind"] for x in events]==["shot"]*6:
        return [None]*6
    need(len(events)==12''')
s=s.replace('    frames, pictures = [], []', '    frames, pictures, uploads = [], [], []')
s=s.replace('    for i,(s,f,a) in enumerate(zip(shots,r["frames"],active(rows)),1):', '''    residency = active(rows)
    for i,(s,f,a) in enumerate(zip(shots,r["frames"],residency),1):
        uploads.append([f["uploads"],f["uploaded_bytes"]])''')
s=s.replace('and a["uploaded"]==[f["uploads"],f["uploaded_bytes"]]', 'and (a is None or a["uploaded"]==uploads[-1])')
s=s.replace('f["states"],a["all"],f["in_frustum"]','f["states"],a and a["all"],f["in_frustum"]')
s=s.replace('    return dict(run=r["run"],scene=scene,', '''    return dict(run=r["run"],scene=scene,publication=pub,raw_pub=rows[-1]["pub"],uploads=uploads,
                resources=lab["resources"],content=lab["content"],seal=lab["seal"],
                resident="UNOBSERVED" if residency[0] is None else "RECORDED",''')
s=s.replace('    need(x["frames"]==y["frames"]', '''    need(x["uploads"]==y["uploads"], "upload counters differ")
    need(x["frames"]==y["frames"]''')
p.write_text(s)
