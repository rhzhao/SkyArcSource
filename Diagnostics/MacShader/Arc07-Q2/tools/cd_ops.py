"""Route only a reviewed arm. Inputs for X forward are independent of the X program."""
from pathlib import Path
import runpy,sys
J=Path(__file__).resolve().parents[1]/"jobs"
def config(tag,period,binary):
 assert tag.startswith(('C2','DR','DN','DB','DW','XI')),tag
 assert type(period) is int and period in (0,1) and binary in ('native03','native04')
 if tag[0]=='D':
  # The drivers do not hand over their read flag, so their own command line states it.
  a=runpy.run_path(str(J/'D/r3/tags.py'))['config'](tag,period,binary,read='--read' in sys.argv[1:])
 else:a=runpy.run_path(str(J/tag[0]/'r2/tags.py'))['config'](tag,period,binary)
 assert a['MAC_ENTRY']=='facade_fs' and a['SKYARC_CONTROL']=='ALT' and a['MAC_RULE']=='set'
 assert Path(a['MAC_SOURCE']).resolve().is_relative_to((J/tag[0]/'r2').resolve())
 return a
