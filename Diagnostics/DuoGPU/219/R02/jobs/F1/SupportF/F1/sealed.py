"""Read exactly two completed rollups. Never dereference raw, frames or run paths."""
import json
import sys
from assemble import D, ROOT, B221, ME, sha, table, save, rows

S = D/'rolls/screen1'
E = D/'rolls/entry1'


def main(emit):
    manifests = []
    for folder,field,filenames in ((S,'results',('runs.csv','thresholds.csv','experience.csv','worst.csv')),
                                   (E,'outputs',('medians.csv','windows.csv'))):
        source = (folder/'verify.json').read_bytes()
        pinned = json.loads(source)[field]
        manifests.append(sha(source)+'  '+str(folder/'verify.json')+'\n')
        for filename in filenames:
            assert pinned[filename] == sha((folder/filename).read_bytes())
            manifests.append(pinned[filename]+'  '+str(folder/filename)+'\n')
    save('evidence/rolls.sha256',''.join(manifests),emit)
    locks = {(r['arm'],r['library']):r['sha256'] for r in rows(ME/'assist-221.csv')}
    keys = {(r['key'],r['library']):r['sha256'] for r in rows(ROOT/'selection.csv')}
    run_fields = 'block build p q order slot arm origin run lock library lib_sha resources dimensions heat_run power_run drift valid_flight missing_callbacks city_vs_45 slow_vs_30 receipt'
    log = []
    for r in rows(S/'runs.csv'):
        if r['build']!='221' or r['block'] not in ('fD','fB'):
            continue
        num,lib,order = {'1':('3','clear_dusk','ABBA'),'0':('2','daylight','BAAB')}[r['p']]
        arm = {'A':'A','B':'F'}[order[int(r['slot'])-1]]
        assert r['order']==order and r['library']==num and r['origin']==arm==r['arm']
        assert r['lock']==B221 and r['lib_sha']==locks[arm,lib]==keys[arm,lib]
        assert r['resources']=='b7223c8befd5f07a' and r['q']=='1' and r['dimensions']=='1536|1081|2853|2007'
        log.append([r[k] for k in run_fields.split()]+[lib,'matched_source_only'])
    assert len(log)==len({(r[0],r[5]) for r in log})==8
    save('evidence/screen1-identity.csv',table(run_fields+' resolved_library result',log),emit)
    for file,fields in [('thresholds','block p order drift block_sha window mean_A delta_ms controls N T net over_T missing_bins'),
                         ('experience','block p order drift block_sha field values gain N beyond_aa')]:
        records = [[r[k] for k in fields.split()] for r in rows(S/(file+'.csv'))
                   if r['build']=='221' and r['block'] in ('fD','fB') and
                   (r.get('window')=='dome' or r.get('field') in ('all_fps','all_worst','all_p95_ms','all_p99_ms','all_longest_ms'))]
        assert len(records)==(2 if file=='thresholds' else 10)
        save('evidence/screen1-'+file+'.csv',table(fields,records),emit)
    cols = 'period window runs n upload_frames charged idle_n three planar med_display_ms med_drawable med_encode'
    records = [[r[k] for k in cols.split()] for r in rows(E/'medians.csv')
               if r['window'] in ('entry','settle','opening','worst','dome','east')]
    assert len(records)==12
    save('evidence/entry1.csv',table(cols,records),emit)
    print('Two sealed summaries, six table hashes, eight selected 221 slot identities match A/F.')
    print('No FS real-time slot here. No new observations.')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main('--emit' in sys.argv)

