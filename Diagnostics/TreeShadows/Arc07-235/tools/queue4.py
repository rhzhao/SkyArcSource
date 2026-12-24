from queue2 import test,build,sub,os,sys,D
from quiescent import preclear
src=sys.argv[1]
num=sys.argv[2]
tag='app'+num
ab='ab'+num
label='verify' if num=='3' else 'verify'+num
def cmd(*a):sub.run(a,check=True)
if not (D/tag).exists():
 cmd(sys.executable,'tools/qa.py',tag,'native',src)
 cmd(sys.executable,'tools/panels.py',tag)
build(tag,src)
if not (D/'shots'/f'{tag}-panels').exists():cmd('bash','tools/ui-check',tag)
cmd(sys.executable,"tools/resize-test.py",tag)
preclear(6)
os.environ['SKYARC_PARK_WITNESSES']='/Volumes/SkyArcStorage/SideChat/2026-12-22-AQ1/公园投影.csv'
with (D/'logs'/(tag+'-lib.log')).open('w') as log:
 rc=sub.call([str(D/'packages'/tag),'--test-threads=2',*[a for w in 'arc49 roster selected_airframe quad sdk runtime_selector tail_slots'.split() for a in ('--skip',w)]],cwd=D/tag,stdout=log,stderr=sub.STDOUT)
if rc:
 print((D/'logs'/(tag+'-lib.log')).read_text()[-1750:]);sys.exit(rc)
print((D/'logs'/(tag+'-lib.log')).read_text()[-130:])
os.environ['MOTION']='51'
for p in ['day','dusk']:test(tag,'A1236',p,label,True)
del os.environ['MOTION']
for p in ['day','dusk']:test(tag,'raster236',p,label,True)
if not (D/ab).exists():
 cmd(sys.executable,'tools/ablate.py',ab,src)
 cmd(sys.executable,'tools/ablate-extras.py',ab)
build(ab,src)
for stage in ['repeated','noBoat','noHorizon','oldRange']:
 for p in ['day','dusk']:test(ab,stage,p,'ctrl'+num)
cmd(sys.executable,'tools/witness.py','ctrl'+num)
