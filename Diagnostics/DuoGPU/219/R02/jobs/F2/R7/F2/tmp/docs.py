from pathlib import Path
p=Path('api.md')
s=p.read_text().replace('R6 F2','R7 F2').replace('## R6 变更','## R7 变更').replace('M1 R5 已原生支持','本次使用 M1 R6 的')
s=s.replace("离线 group_gate.decide 改为整趟原子裁定，新增 registration，单帧旧格式拒绝。","离线 group_gate.decide 保留整趟原子裁定，新增必需的外部 registration_sha256。")
s=s.replace('def review(folder, registration, observed, plan, platform, epoch, seal,','def review(folder, registration, observed, plan, platform, epoch, seal, *, registration_sha256,')
s=s.replace('registration=registration, source_failures=', 'registration=registration, registration_sha256=registration_sha256,\n        source_failures=')
s=s.replace('帧号从非负整数严格递增','首帧号为非负整数，随后每帧恰加一').replace('场景代为正整数，允许跨帧相同或按登记变化。','场景发布代为正整数，只能持平或前进。撤销、重做及回载旧内容也应以新的发布代进入，禁止旧代回写。')
s=s.replace('- observed 恰含', '''- 帧前由独立登记方 C03 固定完整 registration、帧数、run_id 和所有外部期望值，按下列规范生成并独立保管 registration_sha256。只对有序票据列表编码，对象键递归按字典序，数组顺序不变，ASCII，无空格、BOM 或末尾换行。标识仅允许上述 ASCII 子集，帧和代用十进制整数，不接受布尔值或浮点数。JSON 采集端必须拒绝重复键。
- 汇总时从该趟预封记录取摘要和计划，禁止从采集包或重建列表反填。缺失、非 64 位小写十六进制、不一致均整趟作废，旧调用漏传参数按缺失处理。observed 内自报摘要也拒绝。evidence/sealed.json 和 evidence/registrar.sha256 给出独立样本，另两个负样本即使摘要相符也须拒绝。

```python
# 仅用于帧前预登记，严禁在回执收集阶段重算预期值。
import hashlib, json
wire = json.dumps(registration, sort_keys=True, ensure_ascii=True,
                  allow_nan=False, separators=(",", ":")).encode("ascii")
registration_sha256 = hashlib.sha256(wire).hexdigest()
```

- observed 恰含''')
p.write_text(s)
p=Path('replay.sh')
s=p.read_text().replace('complete R6','complete R7').replace('MSL/R5/M1','MSL/R6/M1')
s=s.replace('unset PYTHONOPTIMIZE','''unset PYTHONOPTIMIZE
# Check the pinned baseline and tool files before importing any module.
inputs="$PWD/evidence/inputs.sha256"
(cd "$D" && shasum -a 256 -c "$inputs")
(cd "$D/baseline/A1" && shasum -a 256 -c ../A1.sha256)
shasum -a 256 -c evidence/registrar.sha256''')
s=s.replace('python3 -B receipts.py','python3 -B registration_cases.py | cmp - evidence/registration.csv\npython3 -B receipts.py').replace('PASS manifest, evidence','PASS dependencies, manifest, registration, evidence')
p.write_text(s)
p=Path('registration_cases.py')
s=p.read_text().replace('import csv','import csv\nimport json\nfrom pathlib import Path')
s=s.replace('    exercise(group_gate.decide)','''    for (label, reg, pin, _), name in zip(vectors(), ("sealed","rollback","gap")):
        independent=json.loads((Path(__file__).parent/"evidence"/(name+".json")).read_bytes())
        assert group_gate.same(independent,reg) and group_gate._sealed(reg,pin),label
    exercise(group_gate.decide)''')
p.write_text(s)
