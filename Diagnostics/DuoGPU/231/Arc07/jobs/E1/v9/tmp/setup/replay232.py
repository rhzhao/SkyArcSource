"""Reproduce all offline checks in a NEW subdirectory. Python 3.9+, Pillow, NumPy."""
from pathlib import Path
import json
import os
import re
import sys
import sources232 as src

def replay(name):
    src.need(Path.cwd().resolve()==src.HERE and src.HERE==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v8'),
             'Run from the v8 directory only')
    src.need(sys.dont_write_bytecode and not sys.flags.optimize,'Use python3 -B, without -O')
    src.need(Path(os.environ.get('TMPDIR','')).resolve()==src.HERE/'tmp','Use TMPDIR=$PWD/tmp')
    src.need(bool(re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,47}',name)),'Use a new subdirectory name')
    src.need((src.HERE/'tmp').is_dir() and not (src.HERE/'tmp').is_symlink(),'Missing private tmp')
    root=(src.HERE if name=='samples' else src.HERE/'tmp')/name
    root.mkdir()
    pins=src.audit()
    import fixtures232 as f
    import collect232 as c
    import compare232 as compare
    import controls232 as controls
    import archive_controls as old
    f.write(root/'source-check.json',pins)
    checks={}
    for fn in (old.chronology_231,old.route_and_warmup,old.uniform_sources,old.historical_clocks):
        checks[fn.__name__]=fn()
    f.write(root/'archive-check.json',checks)
    gp=src.gp_inputs(1)
    folders=[f.packet(root,k,gp) for k in ('F','FN')]+[f.nocapture(root)]
    ledger=[f.debit(folder,j) for j,folder in enumerate(folders,1)]
    SHA=f.CLOCK['seal'](ledger)
    f.write(root/'synthetic-ledger.json',ledger)
    for j,folder in enumerate(folders,1):f.record(folder,ledger[:j])
    # Independent re-open after appending complete entries. Preexisting
    # receipts must not require edits or omit validation of the newer tail.
    pair=compare.compare(folders[:2],**f.options(ledger))
    src.need(pair['comparison']=='identical decoded RGBA only' and pair['synthetic'] is True and
             not pair['repeat_F_checked'] and not pair['identity_verified'] and not pair['grant_timing']
             and not pair['install_permitted'] and pair['assessment']=='indeterminate','Unexpected pair outcome')
    timing=c.extra(folders[2],**f.options(ledger))
    src.need(timing['mode']=='nora' and 'capture232' not in timing and not timing['manifest_in_launch']
             and not timing['grant_timing'],'Incorrect no-capture result')
    f.write(root/'pair.json',pair)
    negative=root/'negative'
    negative.mkdir()
    results=dict(ledger=controls.clocks(folders,ledger),fields=controls.fields(folders[0]),
                 receipt=controls.record_guards(folders[0]),sources=controls.source_guards(negative,folders[0],ledger))
    f.write(negative/'unit.json',results)
    results['end_to_end']=controls.packet_rejections(negative,folders,ledger)
    f.write(negative/'packets.json',results['end_to_end'])
    src.need(src.audit()==pins,'Frozen sources changed during replay')
    report=dict(contract='v8 offline structural tests only',source_build=230,synthetic_ledger_sha256=SHA,
                reviewed_files_v7=pins['v7_files'],historical_clock_rejections=len(checks['historical_clocks']['rejections']),
                ledger_rejections=len(results['ledger']['rejects']),receipt_rejections=len(results['receipt']),
                source_rejections=len(results['sources']),single_word_rejections=results['fields']['one_position_perturbations_rejected'],
                packet_rejections=len(results['end_to_end']['v8_rejected']),synthetic_dusk_frames_each=5,
                synthetic_timing_rows=timing['rows'],assessment='indeterminate',identity_verified=False,
                grant_timing=False,install_permitted=False,source_authenticated=False,device_repeat_authenticated=False)
    f.write(root/'summary.json',report)
    print(json.dumps(report,indent=2,sort_keys=True))

if __name__=='__main__':
    src.need(len(sys.argv)==2,'Supply one unused output subdirectory')
    replay(sys.argv[1])
