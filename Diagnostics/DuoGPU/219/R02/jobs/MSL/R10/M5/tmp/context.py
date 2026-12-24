import interop,batch,run_contract as c,attempts
from frozen_inputs import parse
from verify import unique
prior=c.roster()
for v,data,folder in [(9,interop.snapshot(),'regrade-100011'),(8,batch.snapshot(),batch.BATCH)]:
 pk=c.packages()
 rec,names=batch.records(data,folder,"R8",pk)
 inv={b:unique((r["run"],r) for r in c.frozen(f"M5/evidence/R5/strata/{b}.json")["inventory"]) for b in pk}
 expected=c.enroll(inv,prior,pk,folder,rec,data)
 status=attempts.ledger(data,names,expected,verify=v==9)
 print(v,status["child_outcomes"])
 for b in pk:
  doc=parse(data[f'evidence/{folder}/intake-{b}/intake.json'])
  attempts.intake(data[f'evidence/{folder}/intake-{b}/intake.json'],b,expected[b])
