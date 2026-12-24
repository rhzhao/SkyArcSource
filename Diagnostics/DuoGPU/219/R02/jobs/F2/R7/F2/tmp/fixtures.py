from pathlib import Path
import json,csv,os
p=Path("dynamic_fixture.json")
d=json.loads(p.read_text())
d["schema"]="F2-R7-fixture-1"
d["run_requirements"]=["独立帧前登记摘要及完整趟次", "帧号连续且场景代不减，撤销重做分配更新的发布代", "成功子集也不能回填登记"]
p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n")
for file in ("impact.csv","frame_gate.csv"):
    p=Path(file)
    with p.open() as f: rows=list(csv.DictReader(f))
    if file=="impact.csv":
        for row in rows:
            row["change_id"]=row["change_id"].replace("R6","R7")
        for v in d["builds"]["variants"]:
            x={k:"待采" for k in rows[0]}
            x.update(change_id="F2-R7-%03d"%(len(rows)+1),variant=v,receiver="整趟逐帧登记",region="全区，主图、阴影、镜像和光追",event="旧代回写、跳帧、删失败帧、改登记",effect="无效帧混入样本，跨代残影漏检",action="独立锁趟次、提交和完整清单，发布代不减，失败整趟拒绝，真实 A 首帧回读",static_evidence="registration_cases.py + verify.group_tests",owner="F2+C03+C05",status="待验")
            rows.append(x)
    else:
        for row in rows:
            row.update(registration_sha256="待采",registered_count="待采",previous_scene_epoch="待采")
    with p.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
p=Path('verify.py')
p.write_text(p.read_text().replace('assert {"material-3","59 kovik_surface"', 'assert {"整趟逐帧登记","material-3","59 kovik_surface"'))
p=Path("receipts.py")
s=p.read_text().replace('M1 R5','M1 R6').replace('    import grade   # use the R5 M1 directory on PYTHONPATH', '    import gradelock, receipt_guard\n    grade = gradelock.load()')
s=s.replace('                level,reasons=grade.receipt_grade(r)', '''                assert r["tool_build"]=="R6"
                grade_info=receipt_guard.classify(r, JOB/"evidence"/(name+".json"),grade=grade)
                assert grade_info["class"]=="同版资料", grade_info
                assert not any("复读未通过" in item for item in grade_info["why"]),grade_info
                level,reasons=grade.receipt_grade(r)''').replace('print(name+suffix,policy,grade.receipt_grade(r)[0]', 'print(name+suffix,policy,grade_info["class"],level')
p.write_text(s)
