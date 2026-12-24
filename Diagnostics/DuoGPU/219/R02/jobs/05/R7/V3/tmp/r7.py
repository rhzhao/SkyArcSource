from pathlib import Path
import os,hashlib
p=Path('host_hooks.py')
s=p.read_text().split('def _embedded_receipt(')[0]
s=s.replace('import inspect\n','').replace('reviews/R5','reviews/R6').replace('expected I2 R5','expected I2 R6')
for n in ('ledger_guard.py','ledger_patch.py'):
 h=hashlib.sha256((Path(os.environ['H'])/'I2'/n).read_bytes()).hexdigest()
 start=s.index("'"+n+"':'")+len(n)+4
 s=s[:start]+h+s[start+64:]
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace('merge=False, c03=None):','merge=False, c03):\n    HOST["revision"](c03)')
s=s.replace("    require(lab['requested']", """    require(type(lab.get('seal_version')) is int and lab['seal_version']==2,'wrong seal_version')
    require(lab['requested']""")
s=s.replace('choices=(5,6),help=', 'choices=(5,6),required=True,help=').replace('frozen R5 duo','frozen R6 duo')
s=s.replace('deadline_proven_by_archived_log=False,artifact_binding_proven=False','deadline_proven_by_archived_log=False,exit_proven_by_archived_log=False,artifact_binding_proven=False')
p.write_text(s)
p=Path('static_check.py')
s=p.read_text().replace('reviews/R5/05','reviews/R6/05').replace('OPS=D/"reviews/R5/01/input"','''OPS=D/"reviews/R6/01/input"
C03_5=D/'reviews/R5/01/input/C03'
G1=D/'reviews/R5/02/input/G1' ''').replace("peers=J,c03_path=OPS/'C03',gp=True","peers=PEER,c03_path=C03_5,gp=True,ops=OPS")
s=s.replace("module(OPS/'I2')","module(ops/'I2')").replace("module(OPS/'I1')","module(ops/'I1')").replace("module(D/'jobs/02/R3/G1')","module(G1)").replace("J/'V2'","peers/'V2'").replace("J/'V2/interface","peers/'V2/interface")
p.write_text(s)
p=Path('test_mirror.py')
p.write_text(p.read_text().replace("peer=sc.J/'V1/mirror'","peer=sc.PEER/'V1/mirror'"))
p=Path('test_joint.py')
s=p.read_text().replace("NEXT=sc.D/'jobs/01/R6/C03'", "NEXT=sc.D/'jobs/01/R7/C03'").replace("sc.module(sc.J/'V1')","sc.module(sc.PEER/'V1')").replace("arm=arm,proof=proof)[0]","arm=arm,proof=proof,c03=5 if name=='R5' else 6)[0]")
p.write_text(s)
p=Path('package_patch.py')
p.write_text(p.read_text().replace('frozen R5 I2/I1/C03, G1 GC3','frozen R6 I2/I1, R5 C03/G1 GC3').replace('from-r5.patch','from-r6.patch'))
p=Path('test_patch.py')
p.write_text(p.read_text().replace('from-r5.patch','from-r6.patch').replace('R5 source delta','R6 source delta'))
p=Path('patch.py')
p.write_text(p.read_text().replace('R6 override','R7 override').replace('Immutable I2 R5 finalizer','Immutable I2 R6 finalizer'))
