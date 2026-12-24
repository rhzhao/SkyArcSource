"""Probe sheet binding in a private copy. None of these edits target the submitted inputs."""
import csv,json,tempfile,shutil,sys,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
D=R.parents[1]
dest=Path(tempfile.mkdtemp(prefix='a3-bind-',dir=R/'tmp'))
A=R/'frozen/A3'
sys.path.insert(0,str(A))
import material_semantics_checker as verifier
import wall_counterexamples as wall
a3_manifest={Path(x.split('  ',1)[1]) for x in (A/'inputs.sha256').read_text().splitlines()}
for p in [*a3_manifest,*((D/'jobs/C1/tmp').glob('*.metal')),D/'jobs/A1/routes.csv',D/'jobs/B2/ability/routes.csv']:
    if not p.is_relative_to(D/'jobs'): continue
    q=dest/p.relative_to(D/'jobs')
    q.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(p,q)
verifier.JOBS_DIR=wall.JOBS_DIR=dest
ref=wall.build_27_cases(wall.build_fixed_noise_tex()[0])
orig=verifier.analyze_d1_and_lock_a1_b2(dest)
orig_csv=(dest/'page_capabilities.csv').read_bytes()
orig_wall=wall.audit_downstream_first_drafts(ref)
results={'scratch':str(dest.relative_to(R))}
for job in ['A1','B2/ability']:
    p=dest/job/'routes.csv'
    assert (D/'jobs'/job/'routes.csv') not in a3_manifest
    rows=p.read_text().splitlines(keepends=True)
    i=next(i for i,r in enumerate(rows) if r.startswith('L0,1,') and r.split(',')[3]=='19' and int(r.split(',')[4])<=1488906 and int(r.split(',')[5])>=1490634)
    assert rows[i].split(',')[7]=='F'
    old=rows[i]
    change=old.split(','); change[7]='N01'; rows[i]=','.join(change)
    p.write_text(''.join(rows))
    r=verifier.analyze_d1_and_lock_a1_b2(dest)
    w=wall.audit_downstream_first_drafts(ref)
    results[job]={'original':old.strip(),'altered':rows[i].strip(),'in_inputs_sha':False,'same_all_downstream_checks':(r==orig and w==orig_wall and orig_csv==(dest/'page_capabilities.csv').read_bytes())}
    rows[i]=old
    p.write_text(''.join(rows))
# These mutations are caught by fixed external hashes. Semantic receipt alone does not detect them.
p=dest/'A1/p1_table.csv'
before=p.read_bytes()
ls=p.read_text().splitlines(keepends=True)
ls[2]=ls[1]
p.write_text(''.join(ls))
r=wall.audit_downstream_first_drafts(ref)
results['A1_duplicate_page_when_reissued']={k:r['A1_first_draft'][k] for k in ('rows_checked','effective_all_F_zero_removed_caps','shader_pins_match_frozen_F')}
p.write_bytes(before)
p=dest/'B2/ability/n01-daylight.diff'
before=p.read_bytes()
# Insert an extra valid hunk into unified diff. Only the scale changes and it contains no wall-related name.
a=p.read_text()
b=a.replace('@@ -5053,7 +5055,7 @@','@@ -3177 +3179 @@\n-    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n+    float _e290 = noise(q_18 * 12.0, noise_tex, repeat_samp);\n@@ -5053,7 +5055,7 @@')
assert b!=a
p.write_text(b)
result=wall.audit_downstream_first_drafts(ref)['B2_ability_n01_first_draft']['diffs']['daylight']
results['B2_extra_hunk_when_reissued']={k:result[k] for k in ('touches_wall_finish_or_entry','only_n01_dual_predicates_2909_5056')}
p.write_bytes(before)
p=dest/'A1/summary31.csv'
p.write_text(p.read_text().splitlines()[0]+'\n')
result=verifier.analyze_d1_and_lock_a1_b2(dest)
results['empty_summary_when_reissued']=result['planned_123_readback_mat31_audit']['a1_summary31_unoccluded_all_nora']
print(json.dumps(results,indent=2))
