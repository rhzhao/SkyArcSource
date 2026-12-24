# Standalone fixture writer, sorted keys by construction, no dependence on group_gate or its encoder.
from pathlib import Path
for label,frames in (('sealed',[(7,41),(8,42),(9,42)]),('rollback',[(7,41),(8,42),(9,41)]),('gap',[(7,41),(9,42)])):
    rows=['{"commands":[{"command_id":"c%d","passes":["main","shadow","mirror"]}],"frame_index":%d,"run_id":"pilot","scene_epoch":%d,"submission_id":"s%d"}'%(i,i,s,i) for i,s in frames]
    Path('tmp/'+label+'.json').write_bytes(('['+','.join(rows)+']').encode('ascii'))
