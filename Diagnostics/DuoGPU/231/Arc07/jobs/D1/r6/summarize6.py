"""Bind the machine-readable scope, per-repetition discrepancies and within-image controls."""
from compare6 import *
from audit6 import LOCK
def check():
    guard()
    # Machine, geometry, snapshot and raw inputs.
    assert sha(M/'normal6-result-lock.sha256')==LOCK
    for arm in RUNS:
        text=(M/arm/'platform.txt').read_text().splitlines()
        assert text[1]=='Arc07'
    for line in (HERE/'predata.sha256').read_text().splitlines():
        h,name=line.split('  ')
        assert sha(HERE/name)==h
    registration=rows('registration.csv')
    assert all(ints(r,'draws fine residents uploads charged same_R5_globals same_R5_fine')==(20,23,75,0,0,1,1)for r in registration)
    rr=rows('readbacks.csv');tags=INPUTS+DEPTH+['planar','main']+list(AUX)
    byarm={}
    for r in rr:byarm[r['run'],int(r['rep'])]=r
    patterns=[]
    for arm in RUNS:
        for k in tags:
            v=[byarm[arm,t][k]for t in FOUR]
            patterns.append((arm,k,len(set(v)),*(v.index(h)+1 for h in v)))
            if k in INPUTS+DEPTH+['planar']:assert len(set(v))==1
    for t in FOUR:
        assert all(len({byarm[a,t][k]for a in RUNS})==1 for k in INPUTS+DEPTH+['planar'])
    put('fingerprint_groups.csv','run tag unique rep1 rep2 rep3 rep4',patterns)
    all_control=rows('spatial_control.csv')
    flags=rows('samples.csv')
    all_angles=rows('consistency.csv')
    control={(r['run'],int(r['rep']),xy(r)):r for r in all_control}
    measured={(r['run'],int(r['rep']),xy(r)):r for r in all_angles}
    assert len(all_angles)==len(control)==len(measured)==2064
    assert all(r['group_match']=='1'and r['identity_match']=='1'and r['material']=='32'for r in flags)
    assert all(r['derivative']==('1'if r['run']in ARMS else'')for r in flags)
    nominal=Counter()
    for r in rows('cells.csv'):
        assert r['fixture_mask']==r['measured_mask']and r['corners_matching']=='4'and r['predicted_group']==r['group']
    for r in rows('counts.csv'):
        assert all(r[k]==(''if r['comparison'].find('n63-C')>=0 and k in ['derivative',*SLICES] else '0')for k in FIELDS)
    d={};cands=[]
    for arm in ARMS:
        for t in FOUR:
            for k in ['all',*GROUPS,'238392','238440','i02','W8','W37']:
                v=[r for r in flags if r['run']==arm and int(r['rep'])==t and (k=='all'or k==r['group']or k==r['first_a']or r.get(k)=='1')]
                q=[(arm,t,xy(r))for r in v];assert q
                crosses=[key for key in q if any(control[key][f].startswith('cross_')for f in ('horizontal','vertical'))]
                misses=[key for key in q if any(control[key][f].endswith('_different')for f in ('horizontal','vertical'))]
                alt=[float(control[key]['angle_visible_deg'])for key in q if control[key]['angle_visible_deg']]
                fpa=[float(control[key]['footprint_visible_abs'])for key in q if control[key]['footprint_visible_abs']]
                ends=[max(float(measured[key][f])for key in q)for f in ('normal_angle_deg','normal_max_abs','footprint_abs','paint32_abs','normal_vs_geometry_deg','local_vs_model','unit_error')]
                assert all(float(control[key]['angle_recorded_deg'])>=0 for key in q)
                cands.append((arm,t,k,len(q),len(crosses),len(misses),len(alt),max(alt)if alt else'',max(fpa)if fpa else'',*ends))
    put('control_summary.csv','run rep scope points crosses_x_or_y different_x_or_y both_axes_available max_angle_visible_deg max_fp_visible_abs max_angle_recorded_deg max_normal_component_abs max_fp_recorded_abs max_paint_delta32 max_normal_geometry_deg max_local_model_abs max_unit_error',cands)
    summary=[]
    for arm in RUNS:
        for t in FOUR:
            own=[r for r in flags if r['run']==arm and int(r['rep'])==t]
            residue=Counter(int(r['z_minus_cpu_ulp'])for r in own)
            assert set(residue)=={-2,-1,0,1}
            summary.append((arm,t,len(own),*[residue[i]for i in (-2,-1,0,1)],sum(r['derivative']=='1'for r in own)if arm in ARMS else''))
    put('own_depth.csv','run rep points minus2 minus1 equal plus1 derivative',summary)
    print('verified machine, inputs, fixture, masks and per-epoch coverage')
    for f in sorted(Path('.').glob('*.csv')):
        with f.open()as h:
            src=csv.reader(h);head=next(src);assert len(head)==len(set(head)),f.name
            for i,r in enumerate(src):assert len(head)==len(r),(f.name,i)
if __name__=='__main__':check()
