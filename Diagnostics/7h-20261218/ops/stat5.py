from pathlib import Path
root=Path('bench/render020')
def edits(name,changes):
    p=root/name
    text=p.read_text()
    for a,b in changes:
        assert text.count(a)==1,(name,a)
        text=text.replace(a,b)
    p.write_text(text)
edits('measure.py',[
("side (also mirror fragment for stages).","side (GPU duration, main and mirror fragments for stages)."),
("primary = 'main_f_ms' if stage else 'fps'","primary = 'gpu_ms' if stage else 'interval_ms'"),
("[primary, 'mirror_f_ms'] if stage else [primary]","[primary, 'main_f_ms', 'mirror_f_ms'] if stage else [primary, 'fps']"),
("label = side+('_mirror_drift' if mirror else '_drift')","label = side + {'mirror_f_ms':'_mirror_drift', 'main_f_ms':'_main_drift', 'fps':'_fps_drift'}.get(key, '_drift')"),
("if len(orders) < 2:","if len({r['reverse'] for r in rows}) < 2 or len({r['reverse'] for r in controls}) < 2:"),
("if mode != 'stages' and rows and controls:\n            for k in ('gain_p95', 'gain_worst'):","if rows and controls:\n            for k in (['gain_mirror_f_ms'] if mode=='stages' else ['gain_p95', 'gain_worst']):")
])
edits('gate.py',[
("if not stage and m in ('p95','worst') and result['aa_'+m] is not None:","if ((stage and m == 'mirror_f_ms') or (not stage and m in ('p95','worst'))) and result['aa_'+m] is not None:")
])
edits('phone/window.py',[
("Steady begins at 1s.", "The legacy 'steady' label means post-1s, NOT fully streamed. 'settled' is separate."),
("SCORES = ('fps worst_1s", "SCORES = ('fps origin_fps worst_1s"),
("for label in ('screen_full','full','steady','steady_clean','route_zero','route_steady'):", """# Gaps between warmup presentations alone exclude any initial synchronous
    # freeze. Preserve both that statistic and the actual boundary-crossing gap.
    entry['prep_interior_gap_ms'] = entry['prep_max_gap_ms']
    entry['prep_max_gap_ms'] = max((v for v in (entry['prep_interior_gap_ms'],entry['park_target_gap_ms'])
                                    if v is not None), default=None) if pre or roll else None
    for label in ('screen_full','full','steady','steady_clean','route_zero','route_steady'):"""),
("('fps','worst_1s')","('fps','origin_fps','worst_1s')"),
("prep_peak_cpu_ms park_target_gap_ms prep_upload_bytes prep_build_us prep_upload_us prep_skips","prep_peak_cpu_ms park_target_gap_ms prep_upload_bytes prep_build_us prep_upload_us prep_skips park_todo"),
])
edits('phone/entry_table.py',[
("('common_steady','full'", "('common','common_steady','full'"),
("fields = {'full','steady','common_steady'", "fields = {'common','full','steady','common_steady'"),
("prep_upload_us prep_max_gap_ms prep_frames", "prep_upload_us prep_interior_gap_ms prep_max_gap_ms prep_frames"),
("('fps p95_ms", "('fps origin_fps p95_ms"),
("for cohort in triplets(entries, read(root,'pairs')):", """pairs=read(root,'pairs')
    # The shared track interval differs for A/B and A/C. Keep those two
    # A baselines distinct rather than copying one into the other triplet.
    paired_windows=index(pairs,'build','arm','id','A_batch','A_seq','X_batch','X_seq','window')
    shared = []
    for cohort in triplets(entries, pairs):"""),
("for kind in ('B','C'):\n            # Calculate", """for kind,mate in zip(('B','C'),cohort[1:]):
            for label in ('common','common_steady','settled'):
                row=paired_windows[cohort[0]+mate[3:]+(label,)]
                shared.append(row)
            # Calculate"""),
("save(root,'triplet-deltas',paired)","save(root,'triplet-windows',shared)\n    save(root,'triplet-deltas',paired)")
])
